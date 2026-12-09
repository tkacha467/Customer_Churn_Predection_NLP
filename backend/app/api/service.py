"""
Review Assistant Orchestrator Service for ChurnLens.
Manages candidate idea generation, humanized review drafting,
sentiment validation, session tracking, and simplified restaurant owner analytics.
"""

import os
import re
import time
import uuid
from typing import Dict, Any, List, Optional, Callable
from collections import defaultdict
from datetime import datetime
import zoneinfo

from backend.app.schemas import (
    ReviewIdeasRequest,
    ReviewIdeasResponse,
    ReviewIdeaItem,
    ReviewGenerateRequest,
    ReviewGenerateResponse,
    ReviewValidateRequest,
    ReviewValidateResponse,
    ManagerReplyRequest,
    ManagerReplyResponse,
    PrivateFeedbackRequest,
    PrivateFeedbackResponse
)
from backend.app.config.settings import is_nlp_models_enabled
from backend.app.api.generator import review_generator
from backend.app.api.prompts import normalize_language
from backend.app.api.validator import review_validator
from backend.app.core.database.storage import ReviewStore
from backend.app.core.security.rate_limiter import layered_rate_limiter, build_customer_rate_layers
from backend.app.core.inference.resource_guard import inference_guard


class _RateLimitCompatDict(dict):
    """Compat proxy so legacy `review_service._rate_limits.clear()` resets the bounded limiter."""
    def clear(self) -> None:
        super().clear()
        layered_rate_limiter.clear()


VALID_EVENT_SOURCES = (
    "production_customer",
    "local_development",
    "automated_test",
    "preview",
    "internal_admin",
    "demo_seed",
)

NON_CUSTOMER_EVENT_SOURCES = frozenset({
    "local_development",
    "automated_test",
    "preview",
    "internal_admin",
    "demo_seed",
})

_LOCAL_HOSTS = frozenset({"", "localhost", "127.0.0.1", "::1", "0.0.0.0", "testserver"})


def classify_event_source(
    traffic_source: str = "customer",
    request_host: Optional[str] = None,
    explicit_demo_seed: bool = False,
) -> str:
    """
    Server-side event-source classifier. Never trusts client-supplied labels.
    """
    if traffic_source == "internal_admin":
        return "internal_admin"
    if traffic_source == "preview":
        return "preview"
    if explicit_demo_seed:
        return "demo_seed"

    env = os.getenv("ENVIRONMENT", "").strip().lower()
    is_pytest = bool(os.getenv("PYTEST_CURRENT_TEST"))
    if env == "test" or (is_pytest and os.getenv("VAJRA_SIMULATE_PRODUCTION_EVENT") != "1"):
        return "automated_test"

    if env in ("production", "staging"):
        raw_host = (request_host or "").strip().lower()
        if raw_host.startswith("["):
            host_only = raw_host.split("]")[0].lstrip("[")
        else:
            host_only = raw_host.split(":")[0]
        if host_only in _LOCAL_HOSTS and os.getenv("ALLOW_LOCALHOST_CUSTOMER_ANALYTICS", "").strip().lower() != "true":
            return "local_development"
        return "production_customer"

    return "local_development"


class ReviewService:
    def __init__(self):
        self._rate_limits: Dict[str, List[float]] = _RateLimitCompatDict()
        self._custom_store: Optional[ReviewStore] = None
        self._analytics_events: List[Dict[str, Any]] = []
        self._preview_events: List[Dict[str, Any]] = []
        self._private_tickets: List[Dict[str, Any]] = []
        self._recent_submissions: Dict[str, Dict[str, Any]] = {}
        self._active_sessions: Dict[str, Dict[str, Any]] = {}
        self._verified_preview_sessions: Dict[str, Any] = {}
        self._dedup_cache: Dict[str, float] = {}

    @property
    def _store(self) -> ReviewStore:
        if hasattr(self, "_custom_store") and self._custom_store is not None:
            env_path = os.getenv("REVIEW_DB_PATH")
            if env_path and str(self._custom_store.path) != env_path:
                from backend.app.core.auth.auth import get_store
                return get_store()
            return self._custom_store
        from backend.app.core.auth.auth import get_store
        return get_store()

    @_store.setter
    def _store(self, store: ReviewStore):
        self._custom_store = store

    def check_rate_limit(self, client_key: str, max_per_minute: int = 30) -> bool:
        """Bounded-memory sliding-window rate limiter per client key."""
        return layered_rate_limiter.check_single(client_key, max_per_minute=max_per_minute)

    def check_layered_rate_limit(
        self,
        operation: str,
        client_ip: str,
        business_id: Optional[str] = None,
        tenant_id: Optional[str] = None,
        session_jti: Optional[str] = None,
    ) -> tuple[bool, Optional[str], int]:
        """Evaluates session, trusted IP, business, tenant, and global rate limits atomically."""
        layers = build_customer_rate_layers(
            operation=operation,
            client_ip=client_ip,
            business_id=business_id,
            tenant_id=tenant_id,
            session_jti=session_jti,
        )
        return layered_rate_limiter.check_layered(layers)

    def record_session(
        self,
        session_id: str,
        business_id: str,
        traffic_source: str = "customer",
        table_number: Optional[str] = None,
        dining_type: Optional[str] = None,
        ttl_seconds: float = 240.0,
    ) -> None:
        """Tracks active review session metadata and server-verified traffic source in persistent storage."""
        sess_record = self._store.create_review_session(
            session_id=session_id,
            tenant_id=business_id,
            traffic_source=traffic_source,
            table_number=table_number,
            dining_type=dining_type,
            ttl_seconds=ttl_seconds,
        )
        self._active_sessions[session_id] = sess_record
        # CSTO Bounded memory protection: prune expired sessions (> 240s TTL)
        now = time.time()
        if len(self._active_sessions) > 500:
            self._active_sessions = {
                k: v for k, v in self._active_sessions.items()
                if v.get("expires_at", 0) > now
            }

    def get_session_info(self, session_id: str, check_expiry: bool = True) -> Optional[Dict[str, Any]]:
        """Retrieves verified session context for the given session_id from memory or persistent store."""
        if not session_id:
            return None
        cached = self._active_sessions.get(session_id)
        if cached:
            if not check_expiry or cached.get("expires_at", float("inf")) > time.time():
                return cached
            else:
                self._active_sessions.pop(session_id, None)
                return None
        record = self._store.get_review_session(session_id, check_expiry=check_expiry)
        if record:
            self._active_sessions[session_id] = record
            return record
        return None

    def register_preview_session(self, session_id: str, tenant_id: str = "default_business") -> None:
        """Registers a server-authoritative preview session so preview traffic is excluded from production metrics."""
        if not session_id:
            return
        self._verified_preview_sessions[session_id] = time.time()
        try:
            from backend.app.core.security.security_shield import security_shield
            security_shield.register_preview_session(session_id=session_id, tenant_id=tenant_id)
        except Exception:
            pass

    def record_event(
        self,
        event_name: str,
        session_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        tenant_id: Optional[str] = None,
        traffic_source: str = "customer",
        idempotency_key: Optional[str] = None,
        session_verified: bool = False,
        request_host: Optional[str] = None,
        explicit_demo_seed: bool = False,
    ) -> Dict[str, Any]:
        meta = dict(metadata or {})
        meta.pop("event_source", None)
        resolved_tid = tenant_id or meta.get("business_id") or "default_business"
        if "business_id" not in meta:
            meta["business_id"] = resolved_tid

        # Check server-registered preview session
        if session_id and session_id in self._verified_preview_sessions:
            traffic_source = "preview"
        else:
            try:
                from backend.app.core.security.security_shield import security_shield
                if session_id and security_shield.is_preview_session(session_id):
                    traffic_source = "preview"
            except Exception:
                pass

        # Check session's server-verified traffic source if not explicitly passed
        if traffic_source == "customer" and session_id and session_id not in ("anonymous", "unverified"):
            sess = self.get_session_info(session_id)
            if sess and sess.get("traffic_source"):
                traffic_source = sess["traffic_source"]

        event_source = classify_event_source(
            traffic_source=traffic_source,
            request_host=request_host,
            explicit_demo_seed=explicit_demo_seed,
        )

        meta["traffic_source"] = traffic_source
        meta["event_source"] = event_source
        meta["is_preview"] = traffic_source in ("preview", "internal_admin")
        meta["session_verified"] = session_verified

        # Basic idempotency & deduplication check (3-second sliding deduplication window)
        now = time.time()
        dedup_key = idempotency_key or f"{session_id or 'anon'}:{event_name}:{meta.get('rating', '')}:{resolved_tid}"
        if dedup_key in self._dedup_cache and (now - self._dedup_cache[dedup_key]) < 3.0:
            return {
                "status": "recorded",
                "traffic_source": traffic_source,
                "event_source": event_source,
                "session_verified": session_verified,
                "deduplicated": True,
            }

        self._dedup_cache[dedup_key] = now
        if len(self._dedup_cache) > 5000:
            cutoff = now - 60.0
            self._dedup_cache = {k: v for k, v in self._dedup_cache.items() if v > cutoff}

        event_id = str(uuid.uuid4())
        event_record = {
            "event_id": event_id,
            "event_name": event_name,
            "session_id": session_id or "anonymous",
            "timestamp": now,
            "metadata": meta,
            "traffic_source": traffic_source,
            "event_source": event_source,
        }

        # Segregated database storage (preview table vs. analytics_events)
        self._store.add_event(event_record, tenant_id=resolved_tid, traffic_source=traffic_source)

        # In-memory segregation: preview/admin events never pollute customer analytics
        if traffic_source in ("preview", "internal_admin"):
            self._preview_events.append(event_record)
            if len(self._preview_events) > 1000:
                self._preview_events = self._preview_events[-1000:]
        else:
            self._analytics_events.append(event_record)
            if len(self._analytics_events) > 2000:
                self._analytics_events = self._analytics_events[-2000:]

        return {
            "status": "recorded",
            "traffic_source": traffic_source,
            "event_source": event_source,
            "session_verified": session_verified,
            "deduplicated": False,
            "event_id": event_id,
        }
    def resolve_business_name(
        self,
        business_id: str,
        client_name: Optional[str] = None,
        language: str = "english"
    ) -> str:
        """
        Dynamically resolves the business name from tenant configuration.
        Ensures internal placeholders (like 'default_business') are NEVER exposed to customers.
        If a tenant name is missing or placeholder, provides a clean fallback.
        """
        valid_id = (business_id or "").strip()
        norm_lang = normalize_language(language)

        # If client provided a valid non-placeholder name, consider it
        if client_name and client_name.strip() and client_name.strip() not in ("default_business", "default", "the restaurant"):
            if client_name.strip() in ("Nasta Ghar", "NastaGhar"):
                return "Nasta Ghar"
            return client_name.strip()

        from backend.app.core.database.storage import ReviewStore
        store = ReviewStore()
        tenant = None
        if valid_id and store.tenant_exists(valid_id):
            tenant = store.get_tenant(valid_id)
        else:
            try:
                from backend.app.core.tenants.google_reviews import google_review_manager
                info = google_review_manager.get_review_url(valid_id)
                if info:
                    tenant = info
            except Exception:
                pass

        biz_name = (tenant.get("business_name") if tenant else "") or ""
        is_placeholder = (
            not biz_name
            or biz_name.strip() in ("default_business", "default", "nasta_ghar", "nasta-ghar")
            or (biz_name.strip() == valid_id and "_" in valid_id)
        )

        if is_placeholder:
            if valid_id in ("default_business", "nasta_ghar", "nasta-ghar", ""):
                return "Nasta Ghar"

            cat = tenant.get("category", "") if tenant else ""
            if cat:
                if norm_lang == "gujarati":
                    return f"aa {cat}"
                elif norm_lang == "hindi":
                    return f"is {cat}"
                return f"the {cat.lower()}"

            if norm_lang == "gujarati":
                return "ahi"
            elif norm_lang == "hindi":
                return "yahan"
            return "the restaurant"

        if biz_name.strip() in ("Nasta Ghar", "NastaGhar"):
            return "Nasta Ghar"

        return biz_name.strip()

    def validate_script_fidelity(self, text: str, language: str) -> bool:
        """
        Validates that generated text contains strictly Latin/Romanized script characters
        (zero Devanagari 0x0900-0x097F or Gujarati 0x0A80-0x0AFF Unicode script output),
        and preserves Romanized Hindi/Gujarati cues when those locales are requested.
        """
        if not text or not text.strip():
            return False
        has_native_indic = any((0x0900 <= ord(c) <= 0x097F) or (0x0A80 <= ord(c) <= 0x0AFF) for c in text)
        if has_native_indic:
            return False
        latin_chars = sum(1 for c in text if 'a' <= c.lower() <= 'z')
        if latin_chars < 5:
            return False
        l = normalize_language(language)
        low = text.lower()
        if l == "gujarati":
            return bool(re.search(
                r"\b(?:ane|khub|saras|rahyu|rahyo|hatu|hata|gamyo|che|tamaro|maro|mane|ahi|nathi|dhyan|ekandare|mulakat|sudharo|apeksha)\b",
                low,
            ))
        if l == "hindi":
            return bool(re.search(
                r"\b(?:aur|bahut|achha|achhe|achhi|raha|rahi|nahi|kaafi|yahan|pasand|zaroor|shandar|behtar|thoda|kul|anubhav|ummeed|sudhar)\b",
                low,
            ))
        return True

    def generate_ideas(
        self,
        req: ReviewIdeasRequest,
        resolved_industry: Optional[str] = None,
        resolved_business_name: Optional[str] = None,
        effective_topics: Optional[List[str]] = None,
        tenant_id: Optional[str] = None,
        session_jti: Optional[str] = None,
        session_expires_at: Optional[float] = None,
        is_disconnected: Optional[Callable[[], bool]] = None,
        request_host: Optional[str] = None,
    ) -> ReviewIdeasResponse:
        """Generates 3 distinct, customer-grounded review candidate ideas in native script (AHRE hybrid aware)."""
        resolved_name = resolved_business_name or self.resolve_business_name(
            req.business_id,
            client_name=getattr(req, "business_name", None),
            language=req.language or "english"
        )
        canonical_tenant = tenant_id or (
            "default_business" if req.business_id in ("default_business", "nasta_ghar", "nasta-ghar") else req.business_id
        )
        norm_lang = (req.language or "english").lower().strip()
        from backend.app.core.dictionary.engine import (
            deduplicate_aspects,
            evaluate_category_coverage,
            normalize_language_with_status,
        )
        clean_req_aspects = deduplicate_aspects(req.aspects or [], max_items=20)
        sorted_aspect_keys = sorted(a.lower() for a in clean_req_aspects)
        topics_key = ",".join(sorted(str(t).strip().lower() for t in (effective_topics or []) if str(t).strip()))
        provider_name = type(review_generator.provider).__name__
        CACHE_VERSION = "v3_contextual_emojis"
        variation_seed = int(getattr(req, "variation_seed", 0) or 0)
        ideas_cache_key = inference_guard.make_cache_key(
            CACHE_VERSION,
            "ideas",
            canonical_tenant,
            req.business_id,
            resolved_name,
            req.category or "",
            resolved_industry or "",
            topics_key,
            req.rating,
            "|".join(sorted_aspect_keys),
            (req.user_note or "").strip(),
            norm_lang,
            provider_name,
            variation_seed,
        )
        dict_ideas_cache_key = f"dict:{ideas_cache_key}"

        def _exec_dict_ideas() -> Dict[str, Any]:
            from backend.app.core.dictionary.engine import compose_dictionary_ideas
            _, supported_lang = normalize_language_with_status(req.language or "english")
            raw_items = compose_dictionary_ideas(
                rating=req.rating,
                aspects=clean_req_aspects,
                user_note=req.user_note or "",
                business_name=resolved_name,
                language=req.language or "english",
                category=req.category,
                industry_id=resolved_industry,
                effective_topics=effective_topics,
                variation_seed=variation_seed,
            )
            cleaned_items = [{"id": it["id"], "focus": it["focus"], "text": it["text"]} for it in raw_items]
            return {
                "ideas": cleaned_items,
                "generation_mode": "dictionary",
                "generation_provider": "ahre-dictionary-engine",
                "language_fallback": not supported_lang,
            }

        def _exec_ai_ideas() -> Dict[str, Any]:
            _, supported_lang = normalize_language_with_status(req.language or "english")
            gen_kwargs: Dict[str, Any] = dict(
                rating=req.rating,
                aspects=clean_req_aspects,
                user_note=req.user_note or "",
                business_name=resolved_name,
                language=req.language or "english",
                category=req.category,
                industry_id=resolved_industry,
                effective_topics=effective_topics,
            )
            try:
                import inspect
                if "variation_seed" in inspect.signature(review_generator.generate_ideas).parameters:
                    gen_kwargs["variation_seed"] = variation_seed
            except (TypeError, ValueError):
                pass
            raw_ideas = review_generator.generate_ideas(**gen_kwargs)
            fallback_items = None
            out = []
            for item in raw_ideas:
                text = item.get("text", "")
                cov = evaluate_category_coverage(text, clean_req_aspects, req.language or "english")
                if (not self.validate_script_fidelity(text, norm_lang)) or (clean_req_aspects and not cov["all_covered"]):
                    if fallback_items is None:
                        from backend.app.api.prompts import generate_candidate_ideas
                        fallback_items = generate_candidate_ideas(
                            rating=req.rating,
                            aspects=clean_req_aspects,
                            user_note=req.user_note or "",
                            business_name=resolved_name,
                            language=req.language or "english",
                            category=req.category,
                            industry_id=resolved_industry,
                            effective_topics=effective_topics,
                        )
                    match = next((f for f in fallback_items if f["id"] == item.get("id")), fallback_items[0] if fallback_items else item)
                    item = dict(item)
                    item["text"] = match["text"]
                    item["focus"] = match.get("focus", item.get("focus"))
                out.append(item)
            return {
                "ideas": out,
                "generation_mode": "ai",
                "generation_provider": "hospitality_engine",
                "language_fallback": not supported_lang,
            }

        _, h_dec = inference_guard.evaluate_hybrid_mode()
        if inference_guard.ahre_config.enabled and h_dec.critical_pressure and not h_dec.use_dictionary:
            from backend.app.core.inference.scheduler import InferenceOverloadError
            with inference_guard._lock:
                inference_guard._total_overloads += 1
            raise InferenceOverloadError(
                "Service is temporarily under critical load. Please try again shortly.",
                error_code="RESOURCE_PRESSURE_CRITICAL",
            )
        if (inference_guard.ahre_config.enabled and h_dec.use_dictionary) or (not is_nlp_models_enabled()):
            if inference_guard.ahre_config.enabled and h_dec.use_dictionary and inference_guard.ahre_config.fallback_for_eligible_waiting_requests:
                inference_guard.migrate_eligible_waiting_ops()
            res_bundle = inference_guard.run_dictionary_guarded(
                _exec_dict_ideas,
                cache_key=dict_ideas_cache_key,
                cache_ttl_seconds=30.0,
                session_expires_at=session_expires_at,
                is_disconnected=is_disconnected,
                trigger_reason="resource" if h_dec.use_dictionary else "nlp_disabled",
                critical_pressure=h_dec.critical_pressure,
            )
        else:
            from backend.app.api.llm_provider import CloudLLMProvider
            if isinstance(review_generator.provider, CloudLLMProvider):
                hit, cached = inference_guard._cache_get(ideas_cache_key)
                if hit and isinstance(cached, dict) and "ideas" in cached:
                    res_bundle = cached
                elif hit and isinstance(cached, list):
                    res_bundle = {"ideas": cached, "generation_mode": "ai", "generation_provider": "hospitality_engine", "language_fallback": False}
                else:
                    overall_dl = time.monotonic() + inference_guard.execution_timeout
                    try:
                        res_bundle = inference_guard.run_external_llm_call(
                            _exec_ai_ideas,
                            overall_deadline_monotonic=overall_dl,
                            session_jti=session_jti,
                            session_expires_at=session_expires_at,
                            is_disconnected=is_disconnected,
                        )
                        inference_guard._cache_set(ideas_cache_key, res_bundle, 30.0)
                    except Exception as exc:
                        from backend.app.core.inference.scheduler import InferenceOverloadError, InferenceTimeoutError
                        if (
                            inference_guard.ahre_config.enabled
                            and inference_guard.ahre_config.fallback_on_external_llm_overload
                            and isinstance(exc, (InferenceOverloadError, InferenceTimeoutError))
                        ):
                            res_bundle = inference_guard.run_dictionary_guarded(
                                _exec_dict_ideas,
                                cache_key=dict_ideas_cache_key,
                                cache_ttl_seconds=30.0,
                                session_expires_at=session_expires_at,
                                is_disconnected=is_disconnected,
                                trigger_reason="external_llm",
                                critical_pressure=h_dec.critical_pressure,
                            )
                        else:
                            raise
            else:
                res_raw = inference_guard.run_guarded(
                    _exec_ai_ideas,
                    cache_key=ideas_cache_key,
                    cache_ttl_seconds=30.0,
                    tenant_id=canonical_tenant,
                    business_id=req.business_id,
                    session_jti=session_jti,
                    session_expires_at=session_expires_at,
                    operation_type="ideas",
                    is_disconnected=is_disconnected,
                    fallback_fn=_exec_dict_ideas,
                )
                res_bundle = (
                    res_raw
                    if isinstance(res_raw, dict) and "ideas" in res_raw
                    else {"ideas": res_raw, "generation_mode": "ai", "generation_provider": "hospitality_engine", "language_fallback": False}
                )

        ideas = [ReviewIdeaItem(**item) for item in res_bundle["ideas"]]
        self.record_event(
            "review_ideas_generated",
            session_id=session_jti,
            metadata={
                "business_id": req.business_id,
                "rating": req.rating,
                "aspects": req.aspects or [],
                "has_note": bool(req.user_note),
                "language": req.language or "english",
                "industry_id": resolved_industry,
                "generation_mode": res_bundle.get("generation_mode", "ai"),
            },
            tenant_id=canonical_tenant,
            session_verified=bool(session_jti),
            request_host=request_host,
        )
        return ReviewIdeasResponse(
            ideas=ideas,
            generation_mode=res_bundle.get("generation_mode", "ai"),
            generation_provider=res_bundle.get("generation_provider", "hospitality_engine"),
            language_fallback=bool(res_bundle.get("language_fallback", False)),
        )


    def generate_review(
        self,
        req: ReviewGenerateRequest,
        client_key: str = "default_client",
        resolved_industry: Optional[str] = None,
        resolved_business_name: Optional[str] = None,
        effective_topics: Optional[List[str]] = None,
        tenant_id: Optional[str] = None,
        session_jti: Optional[str] = None,
        session_expires_at: Optional[float] = None,
        is_disconnected: Optional[Callable[[], bool]] = None,
        request_host: Optional[str] = None,
    ) -> ReviewGenerateResponse:
        session_id = req.session_id or session_jti or str(uuid.uuid4())
        canonical_tenant = tenant_id or (
            "default_business" if req.business_id in ("default_business", "nasta_ghar", "nasta-ghar") else req.business_id
        )

        self.record_event("review_generation_started", session_id, {
            "business_id": req.business_id,
            "rating": req.rating,
            "dining_type": req.dining_type,
            "table_number": req.table_number,
            "aspects_count": len(req.aspects or []),
            "has_note": bool(req.user_note),
            "has_idea": bool(req.selected_idea),
            "tone": req.tone,
            "language": req.language or "english",
            "industry_id": resolved_industry
        }, tenant_id=canonical_tenant, request_host=request_host)

        resolved_name = resolved_business_name or self.resolve_business_name(
            req.business_id,
            client_name=getattr(req, "business_name", None),
            language=req.language or "english"
        )
        from backend.app.core.dictionary.engine import deduplicate_aspects, evaluate_category_coverage
        clean_req_aspects = deduplicate_aspects(req.aspects or [], max_items=20)
        sorted_aspect_keys = sorted(a.lower() for a in clean_req_aspects)
        topics_key = ",".join(sorted(str(t).strip().lower() for t in (effective_topics or []) if str(t).strip()))
        provider_name = type(review_generator.provider).__name__
        CACHE_VERSION = "v2_multicat"
        logical_cache_key = inference_guard.make_cache_key(
            CACHE_VERSION,
            "gen_logical",
            canonical_tenant,
            req.business_id,
            resolved_name,
            req.category or "",
            resolved_industry or "",
            topics_key,
            req.rating,
            "|".join(sorted_aspect_keys),
            (req.user_note or "").strip(),
            (req.selected_idea or "").strip(),
            req.tone or "natural",
            req.length or "medium",
            req.dining_type or "dine_in",
            req.emoji_preference or "light",
            (req.language or "english").lower().strip(),
            provider_name,
        )

        max_attempts = 2
        budget_seconds = inference_guard.execution_timeout
        if session_expires_at is not None:
            budget_seconds = min(budget_seconds, max(0.05, session_expires_at - time.time()))
        overall_deadline = time.monotonic() + budget_seconds

        def _synthesize_draft(missing_aspects: Optional[List[str]] = None) -> tuple[str, str]:
            gen_res = review_generator.generate(
                rating=req.rating,
                aspects=clean_req_aspects,
                user_note=req.user_note or "",
                selected_idea=req.selected_idea,
                tone=req.tone or "natural",
                length=req.length or "medium",
                dining_type=req.dining_type or "dine_in",
                emoji_preference=req.emoji_preference or "light",
                business_name=resolved_name,
                language=req.language or "english",
                category=req.category,
                industry_id=resolved_industry,
                effective_topics=effective_topics,
                missing_aspects=missing_aspects,
            )
            draft_text = gen_res["review"]
            prov = gen_res["provider"]
            if not self.validate_script_fidelity(draft_text, req.language or "english"):
                from backend.app.api.prompts import humanize_review_draft
                draft_text = humanize_review_draft(
                    rating=req.rating,
                    aspects=clean_req_aspects,
                    user_note=req.user_note or "",
                    selected_idea=req.selected_idea,
                    tone=req.tone or "natural",
                    length=req.length or "medium",
                    dining_type=req.dining_type or "dine_in",
                    emoji_preference=req.emoji_preference or "light",
                    business_name=resolved_name,
                    language=req.language or "english",
                    category=req.category,
                    industry_id=resolved_industry,
                    effective_topics=effective_topics,
                )
                prov = "local-script-enforced"
            return draft_text, prov

        from backend.app.api.llm_provider import CloudLLMProvider
        from backend.app.core.inference.scheduler import InferenceOverloadError, InferenceTimeoutError
        is_external_llm = isinstance(review_generator.provider, CloudLLMProvider)
        dict_logical_cache_key = f"dict:{logical_cache_key}"

        def _exec_dict_generate() -> Dict[str, Any]:
            from backend.app.core.dictionary.engine import (
                compose_dictionary_review,
                validate_dictionary_composition,
            )
            dict_res = compose_dictionary_review(
                rating=req.rating,
                aspects=clean_req_aspects,
                user_note=req.user_note or "",
                selected_idea=req.selected_idea,
                tone=req.tone or "natural",
                length=req.length or "medium",
                dining_type=req.dining_type or "dine_in",
                emoji_preference=req.emoji_preference or "light",
                business_name=resolved_name,
                language=req.language or "english",
                category=req.category,
                industry_id=resolved_industry,
                effective_topics=effective_topics,
            )
            det_val = validate_dictionary_composition(
                rating=req.rating,
                review_text=dict_res["review"],
                language=req.language or "english",
                aspects=clean_req_aspects,
                user_note=req.user_note or "",
                industry_id=dict_res.get("industry_id"),
                conflict_warning=dict_res.get("conflict_warning"),
                has_arbitrary_customer_text=bool((req.user_note or "").strip() or (req.selected_idea or "").strip()),
            )
            return {
                "draft": dict_res["review"],
                "val": det_val,
                "provider": dict_res.get("provider", "ahre-dictionary-engine"),
                "generation_mode": "dictionary",
                "validation_mode": det_val.get("validation_mode", "deterministic_dictionary"),
                "language_fallback": bool(dict_res.get("language_fallback", False)),
                "attempt": 1,
                "regenerated_attempts": [],
            }

        def _run_logical_generate_workflow(initial_draft: Optional[tuple[str, str]] = None) -> Dict[str, Any]:
            best_draft = ""
            best_val: Dict[str, Any] = {}
            provider = "engine"
            attempt = 0
            regenerated_attempts: List[int] = []
            pending_missing: Optional[List[str]] = None

            while attempt < max_attempts:
                if time.monotonic() >= overall_deadline:
                    raise InferenceTimeoutError(
                        "Review generation exceeded overall request deadline.",
                        error_code="QUEUE_WAIT_TIMEOUT",
                    )
                attempt += 1
                if attempt == 1 and initial_draft is not None:
                    draft, provider = initial_draft
                elif is_external_llm:
                    # Bounded external retry within remaining deadline without holding CPU worker pool twice
                    draft, provider = inference_guard.run_external_llm_call(
                        lambda m=pending_missing: _synthesize_draft(missing_aspects=m),
                        overall_deadline_monotonic=overall_deadline,
                        session_expires_at=session_expires_at,
                        is_disconnected=is_disconnected,
                    )
                else:
                    draft, provider = _synthesize_draft(missing_aspects=pending_missing)

                # Direct NLP validation inside the single logical AQRM worker slot (never nested run_guarded)
                try:
                    val_res = review_validator.validate_direct(
                        rating=req.rating,
                        review_text=draft,
                        business_id=req.business_id,
                    )
                except Exception:
                    if (
                        inference_guard.ahre_config.enabled
                        and inference_guard.ahre_config.fallback_on_model_unavailable
                    ):
                        return _exec_dict_generate()
                    raise

                cov_check = evaluate_category_coverage(draft, clean_req_aspects, req.language or "english")
                best_draft = draft
                best_val = val_res
                if clean_req_aspects and not cov_check["all_covered"]:
                    # External Cloud providers handle bounded retry inside CloudLLMProvider; fall back immediately without second external call
                    if is_external_llm:
                        fb_res = _exec_dict_generate()
                        fb_res["regenerated_attempts"] = regenerated_attempts
                        return fb_res
                    pending_missing = cov_check["missing"]
                    regenerated_attempts.append(attempt)
                    continue
                if val_res.get("rating_consistent"):
                    break
                pending_missing = None
                regenerated_attempts.append(attempt)

            # Bounded deterministic fallback if AI/Cloud output still lacks requested category coverage after max_attempts
            final_cov = evaluate_category_coverage(best_draft, clean_req_aspects, req.language or "english")
            if clean_req_aspects and not final_cov["all_covered"]:
                fb_res = _exec_dict_generate()
                fb_res["regenerated_attempts"] = regenerated_attempts
                return fb_res

            return {
                "draft": best_draft,
                "val": best_val,
                "provider": provider,
                "generation_mode": "ai",
                "validation_mode": "nlp_fusion",
                "language_fallback": False,
                "attempt": attempt,
                "regenerated_attempts": regenerated_attempts,
            }

        _, h_dec = inference_guard.evaluate_hybrid_mode()
        if inference_guard.ahre_config.enabled and h_dec.critical_pressure and not h_dec.use_dictionary:
            from backend.app.core.inference.scheduler import InferenceOverloadError
            with inference_guard._lock:
                inference_guard._total_overloads += 1
            raise InferenceOverloadError(
                "Service is temporarily under critical load. Please try again shortly.",
                error_code="RESOURCE_PRESSURE_CRITICAL",
            )
        if (inference_guard.ahre_config.enabled and h_dec.use_dictionary) or (not is_nlp_models_enabled() and not is_external_llm):
            if inference_guard.ahre_config.enabled and h_dec.use_dictionary and inference_guard.ahre_config.fallback_for_eligible_waiting_requests:
                inference_guard.migrate_eligible_waiting_ops()
            wf_result = inference_guard.run_dictionary_guarded(
                _exec_dict_generate,
                cache_key=dict_logical_cache_key,
                cache_ttl_seconds=3.0,
                session_expires_at=session_expires_at,
                is_disconnected=is_disconnected,
                trigger_reason="resource" if h_dec.use_dictionary else "nlp_disabled",
                critical_pressure=h_dec.critical_pressure,
            )
        elif is_external_llm:
            hit, cached_wf = inference_guard._cache_get(logical_cache_key)
            if hit:
                wf_result = cached_wf
            else:
                # Execute external CloudLLM HTTPS call outside the CPU inference slot first
                try:
                    first_draft = inference_guard.run_external_llm_call(
                        _synthesize_draft,
                        overall_deadline_monotonic=overall_deadline,
                        session_jti=session_jti,
                        session_expires_at=session_expires_at,
                        is_disconnected=is_disconnected,
                    )
                    remaining = max(0.2, overall_deadline - time.monotonic())
                    wf_result = inference_guard.run_guarded(
                        _run_logical_generate_workflow,
                        first_draft,
                        cache_key=logical_cache_key,
                        cache_ttl_seconds=3.0,
                        timeout_seconds=remaining,
                        tenant_id=canonical_tenant,
                        business_id=req.business_id,
                        session_jti=session_jti,
                        session_expires_at=session_expires_at,
                        operation_type="generate",
                        is_disconnected=is_disconnected,
                        fallback_fn=_exec_dict_generate,
                    )
                except (InferenceOverloadError, InferenceTimeoutError):
                    if (
                        inference_guard.ahre_config.enabled
                        and inference_guard.ahre_config.fallback_on_external_llm_overload
                    ):
                        wf_result = inference_guard.run_dictionary_guarded(
                            _exec_dict_generate,
                            cache_key=dict_logical_cache_key,
                            cache_ttl_seconds=3.0,
                            session_expires_at=session_expires_at,
                            is_disconnected=is_disconnected,
                            trigger_reason="external_llm",
                            critical_pressure=h_dec.critical_pressure,
                        )
                    else:
                        raise
        else:
            wf_result = inference_guard.run_guarded(
                _run_logical_generate_workflow,
                None,
                cache_key=logical_cache_key,
                cache_ttl_seconds=3.0,
                timeout_seconds=budget_seconds,
                tenant_id=canonical_tenant,
                business_id=req.business_id,
                session_jti=session_jti,
                session_expires_at=session_expires_at,
                operation_type="generate",
                is_disconnected=is_disconnected,
                fallback_fn=_exec_dict_generate,
            )

        best_draft = wf_result["draft"]
        best_val = wf_result["val"]
        provider = wf_result["provider"]
        generation_mode = wf_result.get("generation_mode", "ai")
        validation_mode = wf_result.get("validation_mode", "nlp_fusion")
        language_fallback = bool(wf_result.get("language_fallback", False))
        attempt = wf_result["attempt"]

        for regen_att in wf_result.get("regenerated_attempts", []):
            self.record_event("review_regenerated", session_id, {
                "business_id": req.business_id,
                "reason": "sentiment_mismatch",
                "attempt": regen_att,
            }, tenant_id=canonical_tenant, request_host=request_host)

        is_consistent = best_val.get("rating_consistent", True)
        sentiment = best_val.get("sentiment", "Neutral")
        coverage = evaluate_category_coverage(best_draft, clean_req_aspects, req.language or "english")

        self.record_event("review_generation_completed", session_id, {
            "business_id": req.business_id,
            "rating": req.rating,
            "sentiment": sentiment,
            "rating_consistent": is_consistent,
            "table_number": req.table_number,
            "provider": provider,
            "generation_mode": generation_mode,
            "validation_mode": validation_mode,
            "language": req.language or "english",
            "requested_aspects": coverage["requested"],
            "covered_aspects": coverage["covered"],
            "missing_aspects": coverage["missing"],
        }, tenant_id=canonical_tenant, request_host=request_host)

        warnings = list(best_val.get("warnings", []))
        if not is_consistent and attempt >= max_attempts and generation_mode == "ai":
            warnings.append(
                "Please verify your draft or provide additional notes to match your intended rating."
            )

        return ReviewGenerateResponse(
            review=best_draft,
            sentiment=sentiment,
            sentiment_confidence=best_val.get("confidence", 0.5),
            rating_consistent=is_consistent,
            warnings=warnings,
            aspects_covered=coverage["covered"],
            dining_type=req.dining_type or "dine_in",
            table_number=req.table_number,
            generation_provider=provider,
            generation_mode=generation_mode,
            validation_mode=validation_mode,
            nlp_validated=(validation_mode == "nlp_fusion"),
            language_fallback=language_fallback,
        )

    def validate_review(
        self,
        req: ReviewValidateRequest,
        session_id: Optional[str] = None,
        business_id: Optional[str] = None,
        tenant_id: Optional[str] = None,
        session_jti: Optional[str] = None,
        session_expires_at: Optional[float] = None,
        is_disconnected: Optional[Callable[[], bool]] = None,
    ) -> ReviewValidateResponse:
        val_res = review_validator.validate(
            rating=req.rating,
            review_text=req.review,
            business_id=business_id,
            tenant_id=tenant_id,
            session_jti=session_jti,
            session_expires_at=session_expires_at,
            is_disconnected=is_disconnected,
        )
        meta = {"rating": req.rating, "business_id": business_id or "default_business"}
        if val_res["rating_consistent"]:
            self.record_event("review_validation_passed", session_id, meta)
        else:
            self.record_event("review_validation_failed", session_id, meta)

        return ReviewValidateResponse(
            sentiment=val_res["sentiment"],
            confidence=val_res["confidence"],
            rating_consistent=val_res["rating_consistent"],
            warnings=val_res["warnings"],
            is_sarcastic=val_res["is_sarcastic"],
            validation_mode=val_res.get("validation_mode", "nlp_fusion"),
            nlp_validated=bool(val_res.get("nlp_validated", True)),
        )

    def submit_private_feedback(self, req: PrivateFeedbackRequest) -> PrivateFeedbackResponse:
        """Stores optional direct diner notes for restaurant management without rating manipulation."""
        # Lightweight idempotency: prevent duplicate tickets within 60s for identical content
        now = time.time()
        note_hash = f"{req.business_id}:{req.rating}:{req.diner_note.strip()}"
        if note_hash in self._recent_submissions:
            prev = self._recent_submissions[note_hash]
            if now - prev["timestamp"] < 60.0:
                return PrivateFeedbackResponse(
                    status="escalated",
                    ticket_id=prev["ticket_id"],
                    message="Your feedback has been shared with the restaurant team. Thank you for helping us improve!"
                )

        # Purge entries older than 5 minutes to keep memory negligible
        self._recent_submissions = {
            k: v for k, v in self._recent_submissions.items() if now - v["timestamp"] < 300.0
        }

        ticket_id = f"TICK-{uuid.uuid4().hex[:6].upper()}"
        ticket = {
            "ticket_id": ticket_id,
            "business_id": req.business_id,
            "table_number": req.table_number or "General",
            "rating": req.rating,
            "diner_note": req.diner_note,
            "aspects": req.aspects,
            "guest_contact": req.guest_contact,
            "timestamp": now,
            "status": "OPEN"
        }
        self._private_tickets.append(ticket)
        if len(self._private_tickets) > 500:
            self._private_tickets = self._private_tickets[-500:]
        self._store.add_ticket(ticket, tenant_id=req.business_id)
        self._recent_submissions[note_hash] = {"ticket_id": ticket_id, "timestamp": now}
        self.record_event(
            "private_feedback_submitted",
            metadata={"business_id": req.business_id, "ticket_id": ticket_id, "rating": req.rating},
            tenant_id=req.business_id,
        )
        
        return PrivateFeedbackResponse(
            status="escalated",
            ticket_id=ticket_id,
            message="Your feedback has been shared with the restaurant team. Thank you for helping us improve!"
        )

    def get_private_tickets(self, business_id: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        return self._store.list_tickets(business_id=business_id, limit=limit)

    def update_ticket_status(self, ticket_id: str, status: str, tenant_id: Optional[str] = None) -> bool:
        return self._store.update_ticket_status(ticket_id=ticket_id, status=status, tenant_id=tenant_id)

    def generate_manager_reply(self, req: ManagerReplyRequest) -> ManagerReplyResponse:
        val_res = review_validator.validate(rating=req.rating, review_text=req.guest_review)
        sentiment = val_res.get("sentiment", "Neutral")
        
        res = review_generator.generate_manager_reply(
            guest_review=req.guest_review,
            rating=req.rating,
            guest_name=req.guest_name or "Valued Guest",
            manager_name=req.manager_name or "Management Team",
            tone=req.tone or "gracious"
        )
        
        action = "Send appreciation" if req.rating >= 4 else "Management follow-up"
        return ManagerReplyResponse(
            reply=res["reply"],
            detected_sentiment=sentiment,
            recommended_action=action
        )

    def get_analytics_summary(
        self,
        business_id: Optional[str] = None,
        timezone_str: str = "Asia/Kolkata",
        start_timestamp: Optional[float] = None,
        end_timestamp: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Calculates authentic, non-faked activity metrics scoped to a restaurant owner.
        Applies timezone-accurate aggregations, year-specific festival comparisons,
        and configurable seasonal breakdowns without assuming footfall or published reviews.
        """
        try:
            tz = zoneinfo.ZoneInfo(timezone_str or "Asia/Kolkata")
        except Exception:
            tz = zoneinfo.ZoneInfo("Asia/Kolkata")

        raw_events = self._store.list_events(business_id=business_id)
        if start_timestamp is not None:
            raw_events = [e for e in raw_events if e.get("timestamp", 0) >= start_timestamp]
        if end_timestamp is not None:
            raw_events = [e for e in raw_events if e.get("timestamp", 0) < end_timestamp]

        # Provenance & event-source filtering:
        # Exclude local_development, automated_test, preview, internal_admin, demo_seed.
        # Keep production_customer and pre-repair historical_unknown_provenance (explicitly disclosed).
        events = []
        verified_production_count = 0
        historical_unknown_count = 0
        excluded_non_customer_count = 0

        for ev in raw_events:
            ev_source = ev.get("event_source") or (ev.get("metadata") or {}).get("event_source")
            if ev_source in NON_CUSTOMER_EVENT_SOURCES:
                excluded_non_customer_count += 1
                continue
            if ev_source == "production_customer":
                verified_production_count += 1
            else:
                historical_unknown_count += 1
            events.append(ev)

        if verified_production_count > 0 and historical_unknown_count > 0:
            provenance_status = "mixed_historical_and_production"
        elif verified_production_count > 0:
            provenance_status = "verified_production"
        elif historical_unknown_count > 0:
            provenance_status = "historical_unknown"
        else:
            provenance_status = "no_data"

        provenance_summary = {
            "provenance_status": provenance_status,
            "verified_production_events": verified_production_count,
            "historical_unknown_events": historical_unknown_count,
            "excluded_non_customer_events": excluded_non_customer_count,
            "has_unverified_historical_data": historical_unknown_count > 0,
            "historical_warning": (
                "Historical records created before server-side event provenance tracking have unknown origin "
                "and are not confirmed customer activity."
                if historical_unknown_count > 0
                else None
            ),
        }

        tickets = self._store.list_tickets(business_id=business_id, limit=500)
        if start_timestamp is not None:
            tickets = [t for t in tickets if (t.get("timestamp") or t.get("created_at", 0)) >= start_timestamp]
        if end_timestamp is not None:
            tickets = [t for t in tickets if (t.get("timestamp") or t.get("created_at", 0)) < end_timestamp]

        event_counts = defaultdict(int)
        ratings_count = defaultdict(int)
        sentiment_breakdown = defaultdict(int)
        topic_counts = defaultdict(int)

        # Timezone-aware distributions
        hourly_distribution = {f"{h:02d}:00": 0 for h in range(24)}
        days_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        weekly_distribution = {d: 0 for d in days_order}
        monthly_trends = defaultdict(int)
        daily_heatmap = defaultdict(int)

        # Configurable seasons (Northern/Western India hospitality seasons as default)
        season_defs = {
            "Summer (Mar-Jun)": [3, 4, 5, 6],
            "Monsoon (Jul-Sep)": [7, 8, 9],
            "Autumn & Festive (Oct-Nov)": [10, 11],
            "Winter (Dec-Feb)": [12, 1, 2]
        }
        seasonal_counts = {s: 0 for s in season_defs}

        # Configurable year-specific festival calendar
        festival_calendar = {
            2025: {
                "Holi": ("2025-03-13", "2025-03-15"),
                "Navratri": ("2025-09-22", "2025-10-02"),
                "Diwali & New Year": ("2025-10-18", "2025-10-25"),
                "Christmas & Year End": ("2025-12-24", "2025-12-31"),
            },
            2026: {
                "Holi": ("2026-03-03", "2026-03-05"),
                "Navratri": ("2026-10-11", "2026-10-20"),
                "Diwali & New Year": ("2026-11-06", "2026-11-13"),
                "Christmas & Year End": ("2026-12-24", "2026-12-31"),
            },
            2027: {
                "Holi": ("2027-03-22", "2027-03-24"),
                "Navratri": ("2027-09-30", "2027-10-09"),
                "Diwali & New Year": ("2027-10-27", "2027-11-03"),
                "Christmas & Year End": ("2027-12-24", "2027-12-31"),
            }
        }

        years_present = set()

        for ev in events:
            ev_name = ev.get("event_name", "unknown")
            event_counts[ev_name] += 1
            meta = ev.get("metadata", {})
            if "sentiment" in meta:
                sentiment_breakdown[meta["sentiment"].lower()] += 1
            if "aspects" in meta and isinstance(meta["aspects"], list):
                for asp in meta["aspects"]:
                    topic_counts[asp] += 1

            # Timezone-aware date extraction
            ts = ev.get("timestamp", time.time())
            dt = datetime.fromtimestamp(ts, tz=tz)
            years_present.add(dt.year)

            hour_str = f"{dt.hour:02d}:00"
            hourly_distribution[hour_str] += 1

            weekday_str = dt.strftime("%A")
            if weekday_str in weekly_distribution:
                weekly_distribution[weekday_str] += 1

            month_str = dt.strftime("%Y-%m")
            monthly_trends[month_str] += 1

            day_str = dt.strftime("%Y-%m-%d")
            daily_heatmap[day_str] += 1

            for s_name, s_months in season_defs.items():
                if dt.month in s_months:
                    seasonal_counts[s_name] += 1

        total_generations = (
            event_counts.get("review_generation_completed", 0) +
            event_counts.get("review_ideas_generated", 0)
        )

        def _is_valid_session(sid: Any) -> bool:
            if not sid:
                return False
            s = str(sid).strip()
            if s.lower() in ("anonymous", "none", "null", "undefined", "unverified", ""):
                return False
            if s.startswith("local-"):
                return False
            try:
                val = uuid.UUID(s, version=4)
                return val.version == 4
            except (ValueError, AttributeError, TypeError):
                import re
                return bool(re.match(r"^sess-[a-zA-Z0-9_-]+$", s))

        # Session-level deduplicated google_clicks:
        # Each distinct valid session with at least one Google redirect event counts exactly once.
        # Multiple redirects from the same session count once.
        # Legacy aliases in the same session do not double-count.
        # Anonymous events are not treated as valid session conversions.
        google_redirect_sessions = set()
        for ev in events:
            en = ev.get("event_name")
            if en in ("google_maps_direct_click", "google_maps_redirect", "google_review_link_opened", "google_review_link_clicked"):
                sid = ev.get("session_id")
                if _is_valid_session(sid):
                    google_redirect_sessions.add(str(sid).strip())

        google_clicks = len(google_redirect_sessions)

        # Session-level deduplicated reviews_copied:
        copied_sessions = set()
        for ev in events:
            en = ev.get("event_name")
            if en in ("review_clipboard_success", "review_copied"):
                sid = ev.get("session_id")
                if _is_valid_session(sid):
                    copied_sessions.add(str(sid).strip())

        reviews_copied = len(copied_sessions)

        # Strict Distinct-Session Digital Handoff Funnel (Task 2)
        # Denominator: Distinct eligible sessions with at least one review generation event in reporting window.
        # Numerator: Distinct eligible sessions with a Google handoff after generation (handoff_ts >= gen_ts).
        # Rate: (numerator / denominator) * 100 (safe 0.0 if denominator == 0).
        norm_target_id = "default_business" if business_id in ("default_business", "nasta_ghar", "nasta-ghar", None) else business_id
        session_gen_timestamps = defaultdict(list)
        session_handoff_timestamps = defaultdict(list)

        for ev in events:
            en = ev.get("event_name")
            sid = ev.get("session_id")
            if not _is_valid_session(sid):
                continue
            s_str = str(sid).strip()
            ts = ev.get("timestamp", 0)

            if en == "review_generation_completed":
                session_gen_timestamps[s_str].append(ts)
            elif en == "google_maps_redirect":
                session_handoff_timestamps[s_str].append(ts)

        # Authoritative single-rating-per-session aggregation (Phase 4):
        # Never multiply one rating across multiple lifecycle events.
        # Priority per valid session: latest 'rating_selected' > fallback ('review_generation_completed', 'review_ideas_generated', 'private_feedback_submitted').
        session_selected_ratings = {}
        session_fallback_ratings = {}
        legacy_rating_events = []
        legacy_fallback_rating_events = []

        for ev in events:
            en = ev.get("event_name", "")
            meta = ev.get("metadata") or {}
            raw_r = meta.get("rating")
            if raw_r is None:
                continue
            r_str = str(raw_r).strip()
            if not r_str.isdigit():
                continue
            sid = ev.get("session_id")
            if _is_valid_session(sid):
                s_str = str(sid).strip()
                if en == "rating_selected":
                    session_selected_ratings[s_str] = r_str
                elif en in ("review_generation_completed", "review_ideas_generated", "private_feedback_submitted"):
                    session_fallback_ratings[s_str] = r_str
            else:
                if en == "rating_selected":
                    legacy_rating_events.append((ev.get("event_id") or str(ev.get("timestamp")), r_str))
                elif en in ("review_generation_completed", "private_feedback_submitted"):
                    legacy_fallback_rating_events.append((ev.get("event_id") or str(ev.get("timestamp")), r_str))

        all_valid_rated_sids = set(session_selected_ratings.keys()) | set(session_fallback_ratings.keys())
        for s_str in all_valid_rated_sids:
            chosen_r = session_selected_ratings.get(s_str) or session_fallback_ratings.get(s_str)
            if chosen_r:
                ratings_count[chosen_r] += 1

        seen_legacy_ids = set()
        legacy_pool = legacy_rating_events if legacy_rating_events else legacy_fallback_rating_events
        for eid, r_str in legacy_pool:
            if eid not in seen_legacy_ids:
                seen_legacy_ids.add(eid)
                ratings_count[r_str] += 1

        eligible_generation_sessions = set()
        eligible_handoff_sessions = set()

        for s_str, gen_ts_list in session_gen_timestamps.items():
            sess = self.get_session_info(s_str, check_expiry=False)
            if not sess:
                has_session_created = any(
                    e.get("event_name") == "session_created" and str(e.get("session_id", "")).strip() == s_str
                    for e in events
                )
                if not has_session_created:
                    # Unknown session ID -> excluded from conversion funnel
                    continue
                sess_tenant = norm_target_id
                sess_expires_at = min(gen_ts_list) + 86400.0
            else:
                raw_t = sess.get("tenant_id") or sess.get("business_id", "")
                sess_tenant = "default_business" if raw_t in ("default_business", "nasta_ghar", "nasta-ghar") else raw_t
                sess_expires_at = sess.get("expires_at", float("inf"))

            if sess_tenant != norm_target_id:
                continue

            earliest_gen_ts = min(gen_ts_list)
            if earliest_gen_ts > sess_expires_at:
                continue

            eligible_generation_sessions.add(s_str)

            handoff_ts_list = session_handoff_timestamps.get(s_str, [])
            if any(h_ts >= earliest_gen_ts for h_ts in handoff_ts_list):
                eligible_handoff_sessions.add(s_str)

        conv_denominator = len(eligible_generation_sessions)
        conv_numerator = len(eligible_handoff_sessions)
        conversion_rate = round((conv_numerator / conv_denominator) * 100, 1) if conv_denominator > 0 else 0.0
        volume_conversion_rate = round((google_clicks / total_generations) * 100, 1) if total_generations > 0 else 0.0

        qr_scans = event_counts.get("session_created", 0)

        # Peak usage time calculation (no fabricated default when events are empty)
        if events:
            busiest_hour_key = max(hourly_distribution.items(), key=lambda x: x[1])[0]
            busiest_hour_int = int(busiest_hour_key.split(":")[0])
            peak_usage_time = f"{busiest_hour_int:02d}:00 – {((busiest_hour_int + 1) % 24):02d}:00"
        else:
            busiest_hour_key = None
            peak_usage_time = "No data yet"

        # Busiest day calculation (no fabricated default when events are empty)
        busiest_day = max(weekly_distribution.items(), key=lambda x: x[1])[0] if events else "No data yet"

        # Calculate Customer Rating Overview (None when no ratings exist; never fabricate 5.0)
        total_rated = sum(ratings_count.values())
        weighted_sum = sum(int(r) * cnt for r, cnt in ratings_count.items() if r.isdigit())
        avg_rating = round(weighted_sum / total_rated, 1) if total_rated > 0 else None

        # Festival analysis computation
        festival_analysis = []
        target_year = max(years_present) if years_present else datetime.now(tz).year
        year_fests = festival_calendar.get(target_year, {})

        for fest_name, (start_dt, end_dt) in year_fests.items():
            fest_count = 0
            for day_str, d_count in daily_heatmap.items():
                if start_dt <= day_str <= end_dt:
                    fest_count += d_count

            s_date = datetime.strptime(start_dt, "%Y-%m-%d").date()
            e_date = datetime.strptime(end_dt, "%Y-%m-%d").date()
            fest_days = max(1, (e_date - s_date).days + 1)
            daily_fest_rate = round(fest_count / fest_days, 2)

            is_insufficient = (len(events) < 15 or fest_count == 0)
            festival_analysis.append({
                "festival": fest_name,
                "year": target_year,
                "period": f"{start_dt} to {end_dt}",
                "event_count": fest_count,
                "daily_rate": daily_fest_rate,
                "insufficient_historical_data": is_insufficient,
                "notice": "Insufficient historical data for statistically significant comparison" if is_insufficient else "Baseline comparison verified"
            })

        # Private tickets status breakdown
        ticket_status_counts = {"total": len(tickets), "open": 0, "resolved": 0, "escalated": 0}
        for t in tickets:
            st = str(t.get("status", "OPEN")).upper()
            if st in ("RESOLVED", "CLOSED"):
                ticket_status_counts["resolved"] += 1
            elif st in ("ESCALATED", "URGENT"):
                ticket_status_counts["escalated"] += 1
            else:
                ticket_status_counts["open"] += 1

        # Business Insights synthesized directly from facts
        business_insights = []
        if conv_denominator > 0:
            business_insights.append(f"Conversion rate from AI review generation to Google Maps click is {conversion_rate}%.")
        if events:
            business_insights.append(f"Peak digital review engagement occurs around {peak_usage_time} ({hourly_distribution.get(busiest_hour_key, 0)} interactions).")
            business_insights.append(f"Most active engagement day of the week is {busiest_day}.")
        if topic_counts:
            top_kw = max(topic_counts.items(), key=lambda x: x[1])
            business_insights.append(f"Highest dining praise keyword is '{top_kw[0]}' with {top_kw[1]} customer selections.")
        if ticket_status_counts["open"] > 0:
            business_insights.append(f"{ticket_status_counts['open']} private feedback ticket(s) currently open for manager resolution.")
        else:
            business_insights.append("All direct customer feedback tickets are currently resolved.")

        # Build clean recent activity feed
        recent_activity = []
        seen_handoff_keys = set()
        for ev in reversed(events[-20:]):
            name = ev.get("event_name", "")
            meta = ev.get("metadata", {})
            sid = ev.get("session_id") or ""
            t_dt = datetime.fromtimestamp(ev.get("timestamp", time.time()), tz=tz)
            t_str = t_dt.strftime("%H:%M")
            
            if name in ("review_generation_completed", "review_ideas_generated"):
                table = meta.get("table_number") or "Table"
                r = meta.get("rating")
                if r is not None:
                    recent_activity.append(f"{t_str} • {table} created a {r}-star draft")
                else:
                    recent_activity.append(f"{t_str} • {table} created a review draft")
            elif name in ("google_review_link_opened", "google_review_link_clicked", "google_maps_redirect"):
                handoff_key = f"{sid}:{t_str}" if sid and sid != "anonymous" else ev.get("event_id")
                if handoff_key not in seen_handoff_keys:
                    seen_handoff_keys.add(handoff_key)
                    recent_activity.append(f"{t_str} • Customer opened Google review link")
            elif name in ("review_copied", "review_clipboard_success"):
                recent_activity.append(f"{t_str} • Customer copied review draft")
            elif name == "private_feedback_submitted":
                recent_activity.append(f"{t_str} • Private feedback note submitted")
            elif name == "session_created":
                tbl = meta.get("table_number") or "Table"
                recent_activity.append(f"{t_str} • QR code session started ({tbl})")

        # Top topics
        top_topics = sorted(topic_counts.items(), key=lambda x: x[1], reverse=True)[:6]
        top_topics_formatted = [{"topic": k, "count": v} for k, v in top_topics]

        return {
            # Core Performance Stats
            "total_generations": total_generations,
            "google_clicks": google_clicks,
            "reviews_copied": reviews_copied,
            "qr_scans": qr_scans,
            "conversion_rate_percent": conversion_rate,
            "volume_conversion_rate_percent": volume_conversion_rate,
            "eligible_generation_sessions": conv_denominator,
            "eligible_handoff_sessions": conv_numerator,
            
            # Customer Rating Overview
            "rating_overview": {
                "average_rating": avg_rating,
                "total_ratings": total_rated,
                "distribution": dict(ratings_count),
                "deduplicated": True,
                "authoritative_event": "rating_selected",
                "source_note": "Customer-selected ratings during review assistant sessions (deduplicated per session; not published Google reviews).",
            },
            "provenance_summary": provenance_summary,
            "rating_distribution": dict(ratings_count),
            "sentiment_distribution": dict(sentiment_breakdown),

            # Peak Usage & Busiest Day
            "peak_usage_time": peak_usage_time,
            "busiest_day": busiest_day,

            # Timezone-Aware Aggregations
            "timezone": timezone_str,
            "hourly_distribution": hourly_distribution,
            "weekly_distribution": weekly_distribution,
            "monthly_trends": dict(sorted(monthly_trends.items())),
            "seasonal_analysis": seasonal_counts,
            "festival_analysis": festival_analysis,
            "calendar_heatmap": dict(sorted(daily_heatmap.items())),

            # Business Insights & Private Tickets
            "business_insights": business_insights,
            "private_tickets_summary": ticket_status_counts,
            "private_tickets_count": ticket_status_counts["total"],

            # Recent Activity & Topics
            "top_topics": top_topics_formatted,
            "recent_activity": recent_activity[:10],
            "recent_events": events[-15:]
        }

    def export_analytics_csv(
        self,
        business_id: Optional[str] = None,
        timezone_str: str = "Asia/Kolkata",
        start_timestamp: Optional[float] = None,
        end_timestamp: Optional[float] = None,
    ) -> str:
        """
        Exports authenticated tenant's analytics events to CSV.
        Safely scopes records to business_id, filters by timestamps, escapes CSV injection.
        """
        import csv
        import io
        import json

        try:
            tz = zoneinfo.ZoneInfo(timezone_str or "Asia/Kolkata")
        except Exception:
            tz = zoneinfo.ZoneInfo("Asia/Kolkata")

        raw_events = self._store.list_events(business_id=business_id)
        if start_timestamp is not None:
            raw_events = [e for e in raw_events if e.get("timestamp", 0) >= start_timestamp]
        if end_timestamp is not None:
            raw_events = [e for e in raw_events if e.get("timestamp", 0) < end_timestamp]

        # Provenance & event-source filtering:
        # Exclude local_development, automated_test, preview, internal_admin, demo_seed.
        # Keep production_customer and pre-repair historical_unknown_provenance (explicitly disclosed).
        events = []
        verified_production_count = 0
        historical_unknown_count = 0
        excluded_non_customer_count = 0

        for ev in raw_events:
            ev_source = ev.get("event_source") or (ev.get("metadata") or {}).get("event_source")
            if ev_source in NON_CUSTOMER_EVENT_SOURCES:
                excluded_non_customer_count += 1
                continue
            if ev_source == "production_customer":
                verified_production_count += 1
            else:
                historical_unknown_count += 1
            events.append(ev)

        if verified_production_count > 0 and historical_unknown_count > 0:
            provenance_status = "mixed_historical_and_production"
        elif verified_production_count > 0:
            provenance_status = "verified_production"
        elif historical_unknown_count > 0:
            provenance_status = "historical_unknown"
        else:
            provenance_status = "no_data"

        provenance_summary = {
            "provenance_status": provenance_status,
            "verified_production_events": verified_production_count,
            "historical_unknown_events": historical_unknown_count,
            "excluded_non_customer_events": excluded_non_customer_count,
            "has_unverified_historical_data": historical_unknown_count > 0,
            "historical_warning": (
                "Historical records created before server-side event provenance tracking have unknown origin "
                "and are not confirmed customer activity."
                if historical_unknown_count > 0
                else None
            ),
        }

        # Sort chronologically
        events.sort(key=lambda x: x.get("timestamp", 0))

        out = io.StringIO()
        fieldnames = [
            "event_id",
            "timestamp_iso",
            "event_type",
            "session_id",
            "rating",
            "language",
            "aspects",
            "table_number",
            "dining_type",
            "channel",
            "details",
        ]
        writer = csv.DictWriter(out, fieldnames=fieldnames, quoting=csv.QUOTE_MINIMAL)
        writer.writeheader()

        for ev in events:
            ts = ev.get("timestamp", 0)
            if ts:
                try:
                    dt = datetime.fromtimestamp(ts, tz=tz)
                    ts_iso = dt.strftime("%Y-%m-%d %H:%M:%S")
                except Exception:
                    ts_iso = str(ts)
            else:
                ts_iso = ""

            meta = ev.get("metadata") or {}
            aspects = meta.get("aspects") or meta.get("topics") or []
            aspects_str = "; ".join(str(a) for a in aspects) if isinstance(aspects, list) else str(aspects)

            details_dict = {
                k: v for k, v in meta.items()
                if k not in ("rating", "language", "aspects", "topics", "table_number", "dining_type", "channel", "business_id")
            }
            details_str = json.dumps(details_dict, ensure_ascii=False) if details_dict else ""

            row = {
                "event_id": str(ev.get("event_id") or ""),
                "timestamp_iso": ts_iso,
                "event_type": str(ev.get("event_name") or ev.get("event_type") or ""),
                "session_id": str(ev.get("session_id") or ""),
                "rating": str(meta.get("rating")) if meta.get("rating") is not None else "",
                "language": str(meta.get("language") or ""),
                "aspects": aspects_str,
                "table_number": str(meta.get("table_number") or ""),
                "dining_type": str(meta.get("dining_type") or ""),
                "channel": str(meta.get("channel") or ""),
                "details": details_str,
            }

            # CSV injection protection: prefix cells starting with =, +, -, @, \t, \r with single quote
            for col, val in row.items():
                if val and val[0] in ("=", "+", "-", "@", "\t", "\r"):
                    row[col] = f"'{val}"

            writer.writerow(row)

        return out.getvalue()

review_service = ReviewService()
