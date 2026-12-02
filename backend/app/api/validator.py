"""
Review Validation Module for ChurnLens.
Validates review draft sentiment against selected star rating using the existing NLP & Fusion pipeline.
Protected by bounded concurrency, bounded queue, real execution timeout, and short-TTL dedup caching.
Never silently fabricates success when required inference fails or times out.
"""

from typing import Dict, Any, Tuple, List, Optional, Callable
from backend.app.preprocessing.text_cleaner import text_cleaner
from backend.app.models.sentiment import sentiment_model
from backend.app.models.sarcasm import sarcasm_model
from backend.app.fusion.engine import fusion_engine
from backend.app.core.inference.resource_guard import inference_guard

MAX_REVIEW_LENGTH = 2000


class ReviewValidator:
    def _run_model_validation(self, rating: int, cleaned: str) -> Dict[str, Any]:
        # 1. Run sarcasm model
        sarcasm_res = sarcasm_model.predict(cleaned)
        sarcasm_prob = sarcasm_res.get("sarcasm_probability", 0.0)

        # 2. Run sentiment model
        sentiment_res = sentiment_model.predict(cleaned)

        # 3. Fusion Engine
        fusion_res = fusion_engine.fuse(sentiment_res, sarcasm_prob)
        predicted_sentiment = fusion_res["prediction"].upper()  # POSITIVE, NEUTRAL, NEGATIVE
        fused_probs = fusion_res["probabilities"]
        confidence = float(fused_probs.get(predicted_sentiment.lower(), 0.5))
        is_sarcastic = fusion_res["debug"].get("sarcasm_activated", False)

        # 4. Consistency Check against Rating
        rating_consistent, warnings = self._check_rating_consistency(
            rating=rating,
            sentiment=predicted_sentiment,
            confidence=confidence,
            is_sarcastic=is_sarcastic,
        )

        return {
            "sentiment": predicted_sentiment.capitalize(),
            "confidence": round(confidence, 4),
            "rating_consistent": rating_consistent,
            "is_sarcastic": is_sarcastic,
            "warnings": warnings,
            "probabilities": fused_probs,
        }

    def validate_direct(self, rating: int, review_text: str, business_id: str | None = None) -> Dict[str, Any]:
        """
        Executes sentiment + sarcasm fusion directly WITHOUT re-entering `inference_guard.run_guarded`,
        using and populating the short-TTL dedup cache cleanly. Intended strictly for callers already
        executing inside an active logical `inference_guard` worker slot (e.g. `generate_review()`).
        """
        text = review_text.strip() if review_text else ""
        if not text:
            return {
                "sentiment": "Neutral",
                "confidence": 0.0,
                "rating_consistent": False,
                "is_sarcastic": False,
                "warnings": ["Review text is empty."],
            }

        if len(text) > MAX_REVIEW_LENGTH:
            text = text[:MAX_REVIEW_LENGTH]

        cleaned = text_cleaner.clean(text)
        scope_id = business_id or "default"
        cache_key = inference_guard.make_cache_key("validate", scope_id, rating, cleaned)
        hit, cached = inference_guard._cache_get(cache_key)
        if hit:
            return cached

        res = self._run_model_validation(rating, cleaned)
        inference_guard._cache_set(cache_key, res, 30.0)
        return res

    def validate(
        self,
        rating: int,
        review_text: str,
        business_id: str | None = None,
        tenant_id: Optional[str] = None,
        session_jti: Optional[str] = None,
        session_expires_at: Optional[float] = None,
        is_disconnected: Optional[Callable[[], bool]] = None,
        timeout_seconds: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Runs the review text through the existing sentiment and sarcasm fusion engine,
        then evaluates consistency against the user's star rating.
        Protected by AQRM adaptive admission, fair queuing, real execution timeout,
        payload size limits, and 30-second context-scoped duplicate-inference caching.
        """
        text = review_text.strip() if review_text else ""
        if not text:
            return {
                "sentiment": "Neutral",
                "confidence": 0.0,
                "rating_consistent": False,
                "is_sarcastic": False,
                "warnings": ["Review text is empty."],
            }

        if len(text) > MAX_REVIEW_LENGTH:
            text = text[:MAX_REVIEW_LENGTH]

        cleaned = text_cleaner.clean(text)
        scope_id = business_id or "default"
        cache_key = inference_guard.make_cache_key("validate", scope_id, rating, cleaned)

        return inference_guard.run_guarded(
            self._run_model_validation,
            rating,
            cleaned,
            cache_key=cache_key,
            cache_ttl_seconds=30.0,
            timeout_seconds=timeout_seconds,
            tenant_id=tenant_id or scope_id,
            business_id=scope_id,
            session_jti=session_jti,
            session_expires_at=session_expires_at,
            operation_type="validate",
            is_disconnected=is_disconnected,
        )

    def _check_rating_consistency(
        self, rating: int, sentiment: str, confidence: float, is_sarcastic: bool
    ) -> Tuple[bool, List[str]]:
        warnings = []
        consistent = True

        if rating >= 4:
            # 4 or 5 stars should not be negative
            if sentiment == "NEGATIVE":
                consistent = False
                warnings.append(
                    f"Selected rating is {rating} stars, but the review tone was analyzed as Negative ({int(confidence*100)}% confidence)."
                )
            elif is_sarcastic:
                consistent = False
                warnings.append("Sarcastic phrasing was detected in a positive rating.")
        elif rating <= 2:
            # 1 or 2 stars should not be positive
            if sentiment == "POSITIVE":
                consistent = False
                warnings.append(
                    f"Selected rating is {rating} stars, but the review tone was analyzed as Positive ({int(confidence*100)}% confidence)."
                )
        elif rating == 3:
            # 3 stars is balanced/neutral; high positive or high negative can be noted
            if is_sarcastic:
                consistent = False
                warnings.append("Sarcastic tone detected in a balanced review.")

        return consistent, warnings


review_validator = ReviewValidator()
