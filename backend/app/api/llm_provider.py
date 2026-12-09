"""
Review LLM Provider Abstraction for ChurnLens.
Supports Local, Hosted Inference, and Cloud providers (OpenAI, Gemini)
behind a unified, provider-agnostic interface.
"""

from abc import ABC, abstractmethod
import os
import json
import time
import urllib.request
import urllib.error
from typing import List, Dict, Any, Optional

class ReviewLLMProvider(ABC):
    @abstractmethod
    def generate_review(
        self,
        rating: int,
        aspects: List[str],
        user_note: str = "",
        selected_idea: Optional[str] = None,
        tone: str = "natural",
        length: str = "medium",
        dining_type: str = "dine_in",
        emoji_preference: str = "light",
        business_name: str = "the restaurant",
        language: str = "english",
        category: Optional[str] = None,
        industry_id: Optional[str] = None,
        effective_topics: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """Generates a humanized, customer-grounded review draft."""
        pass

    @abstractmethod
    def generate_review_ideas(
        self,
        rating: int,
        aspects: List[str],
        user_note: str = "",
        business_name: str = "the restaurant",
        language: str = "english",
        category: Optional[str] = None,
        industry_id: Optional[str] = None,
        effective_topics: Optional[List[str]] = None,
        variation_seed: int = 0
    ) -> List[Dict[str, str]]:
        """Generates 3-5 distinct, natural review candidate ideas."""
        pass


class LocalLLMProvider(ReviewLLMProvider):
    """
    Local High-Precision Hospitality Synthesis & Humanization Engine.
    Executes entirely on-premise without external network dependency.
    Enforces strict zero-fabrication, 15-45 word length, and 0-2 contextual emojis.
    """

    def generate_review_ideas(
        self,
        rating: int,
        aspects: List[str],
        user_note: str = "",
        business_name: str = "the restaurant",
        language: str = "english",
        category: Optional[str] = None,
        industry_id: Optional[str] = None,
        effective_topics: Optional[List[str]] = None,
        variation_seed: int = 0
    ) -> List[Dict[str, str]]:
        from backend.app.api.prompts import generate_candidate_ideas
        return generate_candidate_ideas(
            rating=rating,
            aspects=aspects,
            user_note=user_note,
            business_name=business_name,
            language=language,
            category=category,
            industry_id=industry_id,
            effective_topics=effective_topics,
            variation_seed=variation_seed
        )

    def generate_review(
        self,
        rating: int,
        aspects: List[str],
        user_note: str = "",
        selected_idea: Optional[str] = None,
        tone: str = "natural",
        length: str = "medium",
        dining_type: str = "dine_in",
        emoji_preference: str = "light",
        business_name: str = "the restaurant",
        language: str = "english",
        category: Optional[str] = None,
        industry_id: Optional[str] = None,
        effective_topics: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        from backend.app.api.prompts import humanize_review_draft
        review_text = humanize_review_draft(
            rating=rating,
            aspects=aspects,
            user_note=user_note,
            selected_idea=selected_idea,
            tone=tone,
            length=length,
            dining_type=dining_type,
            emoji_preference=emoji_preference,
            business_name=business_name,
            language=language,
            category=category,
            industry_id=industry_id,
            effective_topics=effective_topics
        )
        return {
            "review": review_text,
            "provider": "local-hospitality-engine"
        }


class CloudLLMProvider(ReviewLLMProvider):
    """
    Cloud / Hosted Inference Provider supporting Gemini & OpenAI.
    Gracefully falls back to LocalLLMProvider if network/API fails.
    """

    def __init__(self):
        self.local_fallback = LocalLLMProvider()
        self.gemini_api_key = os.getenv("GEMINI_API_KEY") or os.getenv("LLM_API_KEY") or ""
        self.openai_api_key = os.getenv("OPENAI_API_KEY", "")

    def generate_review_ideas(
        self,
        rating: int,
        aspects: List[str],
        user_note: str = "",
        business_name: str = "the restaurant",
        language: str = "english",
        category: Optional[str] = None,
        industry_id: Optional[str] = None,
        effective_topics: Optional[List[str]] = None,
        variation_seed: int = 0
    ) -> List[Dict[str, str]]:
        # Fast, deterministic ideas are consistent and instant
        return self.local_fallback.generate_review_ideas(
            rating=rating,
            aspects=aspects,
            user_note=user_note,
            business_name=business_name,
            language=language,
            category=category,
            industry_id=industry_id,
            effective_topics=effective_topics,
            variation_seed=variation_seed
        )

    def _post_json_with_retry(
        self,
        url: str,
        payload: Dict[str, Any],
        headers: Dict[str, str],
        timeout_seconds: float = 3.5,
        max_attempts: int = 2,
    ) -> Dict[str, Any]:
        """Controlled HTTP call with bounded timeout and 1 retry on transient 5xx/network error."""
        last_err: Optional[Exception] = None
        encoded = json.dumps(payload).encode("utf-8")
        for attempt in range(max_attempts):
            try:
                req = urllib.request.Request(
                    url,
                    data=encoded,
                    headers=headers,
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=timeout_seconds) as response:
                    return json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                last_err = e
                # Never retry client errors (400/401/403/404/422)
                if e.code < 500 and e.code != 429:
                    raise
            except Exception as e:
                last_err = e
            if attempt + 1 < max_attempts:
                time.sleep(0.15)
        if last_err:
            raise last_err
        return {}

    def _invoke_cloud_endpoint(self, prompt: str, max_tokens: int) -> Optional[Dict[str, Any]]:
        """Executes one configured Cloud LLM attempt (Gemini or OpenAI), returning result dict or None."""
        from backend.app.api.prompts import SYSTEM_HUMANIZED_PROMPT

        if self.gemini_api_key:
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key={self.gemini_api_key}"
                payload = {
                    "system_instruction": {"parts": [{"text": SYSTEM_HUMANIZED_PROMPT}]},
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": 0.4, "maxOutputTokens": max_tokens}
                }
                res_data = self._post_json_with_retry(
                    url,
                    payload,
                    headers={"Content-Type": "application/json"},
                    timeout_seconds=3.5,
                    max_attempts=2,
                )
                cands = res_data.get("candidates", [])
                if cands:
                    text = cands[0].get("content", {}).get("parts", [{}])[0].get("text", "")
                    if text:
                        return {"review": text.strip(' "\'\n'), "provider": "gemini-cloud-llm"}
            except Exception as e:
                print(f"[CloudLLMProvider] Gemini fallback triggered ({type(e).__name__})")

        if self.openai_api_key:
            try:
                url = "https://api.openai.com/v1/chat/completions"
                payload = {
                    "model": "gpt-4o-mini",
                    "messages": [
                        {"role": "system", "content": SYSTEM_HUMANIZED_PROMPT},
                        {"role": "user", "content": prompt}
                    ],
                    "temperature": 0.4,
                    "max_tokens": max_tokens
                }
                res_data = self._post_json_with_retry(
                    url,
                    payload,
                    headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.openai_api_key}"},
                    timeout_seconds=3.5,
                    max_attempts=2,
                )
                choices = res_data.get("choices", [])
                if choices:
                    text = choices[0].get("message", {}).get("content", "").strip()
                    if text:
                        return {"review": text.strip(' "\'\n'), "provider": "openai-cloud-llm"}
            except Exception as e:
                print(f"[CloudLLMProvider] OpenAI fallback triggered ({type(e).__name__})")

        return None

    def generate_review(
        self,
        rating: int,
        aspects: List[str],
        user_note: str = "",
        selected_idea: Optional[str] = None,
        tone: str = "natural",
        length: str = "medium",
        dining_type: str = "dine_in",
        emoji_preference: str = "light",
        business_name: str = "the restaurant",
        language: str = "english",
        category: Optional[str] = None,
        industry_id: Optional[str] = None,
        effective_topics: Optional[List[str]] = None,
        missing_aspects: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        from backend.app.api.prompts import (
            build_humanized_prompt,
            compute_prompt_length_bounds,
            normalize_language,
        )
        from backend.app.core.dictionary.engine import deduplicate_aspects, evaluate_category_coverage

        # Align 20-category cap cleanly with API schemas (no 15-category truncation)
        bounded_aspects = [a[:80] for a in deduplicate_aspects(aspects, max_items=20)]
        bounded_note = (user_note or "")[:1000]
        bounded_idea = selected_idea[:1000] if selected_idea else None
        norm_lang = normalize_language(language)
        _, max_words = compute_prompt_length_bounds(len(bounded_aspects), length)
        # Hindi/Gujarati Unicode requires higher subword token headroom than English ASCII
        tokens_per_word = 4.2 if norm_lang != "english" else 2.2
        dynamic_max_tokens = min(900, max(200, int(max_words * tokens_per_word) + 60))

        def _make_prompt(missing: Optional[List[str]] = None) -> str:
            return build_humanized_prompt(
                rating=rating,
                aspects=bounded_aspects,
                user_note=bounded_note,
                selected_idea=bounded_idea,
                tone=tone,
                length=length,
                dining_type=dining_type,
                emoji_preference=emoji_preference,
                business_name=business_name,
                language=language,
                category=category,
                industry_id=industry_id,
                effective_topics=effective_topics,
                missing_aspects=missing,
            )

        cloud_res = self._invoke_cloud_endpoint(_make_prompt(missing_aspects), dynamic_max_tokens)
        if cloud_res:
            cov = evaluate_category_coverage(cloud_res["review"], bounded_aspects, language)
            if cov["all_covered"]:
                return cloud_res
            # Bounded single corrective retry naming missed categories (never unlimited retries)
            if missing_aspects is None and cov["missing"]:
                retry_res = self._invoke_cloud_endpoint(_make_prompt(cov["missing"]), dynamic_max_tokens)
                if retry_res:
                    retry_cov = evaluate_category_coverage(retry_res["review"], bounded_aspects, language)
                    if retry_cov["all_covered"]:
                        return retry_res

        # Deterministic fallback if cloud unavailable or still incomplete after bounded correction
        return self.local_fallback.generate_review(
            rating=rating,
            aspects=bounded_aspects,
            user_note=bounded_note,
            selected_idea=bounded_idea,
            tone=tone,
            length=length,
            dining_type=dining_type,
            emoji_preference=emoji_preference,
            business_name=business_name,
            language=language,
            category=category,
            industry_id=industry_id,
            effective_topics=effective_topics
        )


def get_llm_provider() -> ReviewLLMProvider:
    provider_name = os.getenv("LLM_PROVIDER", "local").lower().strip()
    if provider_name in ["cloud", "openai", "gemini", "hosted"]:
        return CloudLLMProvider()
    return LocalLLMProvider()
