"""
Structured Dictionary Composition & Deterministic Validation Engine (AHRE).

Zero PyTorch / Transformers / Cloud LLM dependencies.
Guarantees native EN/HI/GU fidelity, industry/subcategory isolation, zero fabrication,
multi-variation generation/regeneration, rating preservation, and honest validation status.
"""

from __future__ import annotations

import hashlib
from typing import Any, Dict, List, Optional, Tuple

from backend.app.core.dictionary.phrases import (
    INDUSTRY_CONTEXT,
    NEGATIVE_NOTE_CUES,
    NEUTRAL_EMPTY_INFO_PROMPTS,
    NEGATION_CUES,
    POSITIVE_NOTE_CUES,
    RATING_CLOSINGS,
    RATING_OPENINGS,
    SUBCATEGORY_CONTEXT,
    TOPIC_CLAUSES,
)
from backend.app.core.industry_registry import resolve_industry


SUPPORTED_LANGUAGES = ("english", "hindi", "gujarati")


def normalize_language_with_status(lang: Optional[str]) -> Tuple[str, bool]:
    """
    Normalizes language tags to ('english' | 'hindi' | 'gujarati', is_explicitly_supported).
    Unsupported languages fall back safely to English (`is_supported=False`).
    """
    if not lang or not str(lang).strip():
        return "english", True
    raw = str(lang).lower().strip()
    if raw in ("en", "eng", "english") or raw.startswith("en-") or raw.startswith("en_"):
        return "english", True
    if "guj" in raw or raw == "gu" or raw.startswith("gu-") or raw.startswith("gu_"):
        return "gujarati", True
    if "hin" in raw or raw == "hi" or raw.startswith("hi-") or raw.startswith("hi_"):
        return "hindi", True
    return "english", False


def _clean_business_name(name: Optional[str], lang: str) -> str:
    n = (name or "").strip()
    if not n or n in ("default_business", "default", "nasta_ghar", "nasta-ghar"):
        if lang == "gujarati":
            return "નાસ્તા ઘર"
        if lang == "hindi":
            return "नाश्ता घर"
        return "Nasta Ghar"
    if n in ("Nasta Ghar", "NastaGhar"):
        if lang == "gujarati":
            return "નાસ્તા ઘર"
        if lang == "hindi":
            return "नाश्ता घर"
    return n


def _sanitize_note(note: Optional[str]) -> str:
    if not note:
        return ""
    cleaned = " ".join(str(note).strip().split())
    return cleaned[:1000]


def _clamp_rating(rating: int) -> int:
    return max(1, min(5, int(rating or 3)))


def _detect_rating_note_conflict(rating: int, user_note: str) -> Optional[str]:
    """
    Deterministic check flagging clear contradiction between star rating and customer note,
    without modifying the customer's words or altering the star rating.
    """
    note_l = (user_note or "").lower()
    if not note_l:
        return None
    has_negation = any(neg in note_l for neg in NEGATION_CUES)
    has_neg = any(cue in note_l for cue in NEGATIVE_NOTE_CUES)
    has_pos = any(cue in note_l for cue in POSITIVE_NOTE_CUES) and not has_negation

    if rating >= 4 and has_neg:
        return (
            f"Your note mentions concerns while a {rating}-star rating is selected. "
            "Please review or edit your draft and rating before posting."
        )
    if rating <= 2 and has_pos and not has_neg:
        return (
            f"Your note sounds positive while a {rating}-star rating is selected. "
            "Please review or edit your draft and rating before posting."
        )
    return None


def _resolve_framings(
    industry_id: Optional[str],
    category: Optional[str],
    lang: str,
) -> Tuple[str, str, str, str]:
    ind_def = resolve_industry(category=category, explicit_industry_id=industry_id)
    ind_key = ind_def.industry_id if ind_def.industry_id in INDUSTRY_CONTEXT else "unclassified"
    visit_noun, default_aspects_phrase, alt_visit = INDUSTRY_CONTEXT[ind_key].get(
        lang, INDUSTRY_CONTEXT[ind_key]["english"]
    )
    if category and category.strip().lower() in SUBCATEGORY_CONTEXT:
        sub_map = SUBCATEGORY_CONTEXT[category.strip().lower()]
        visit_noun = sub_map.get(lang, visit_noun)
    return ind_key, visit_noun, default_aspects_phrase, alt_visit


def _format_topics(aspects: List[str], lang: str, is_restaurant: bool) -> str:
    cleaned = [a.strip() for a in (aspects or []) if str(a).strip()]
    if not cleaned:
        return ""
    lowered = [a.lower() for a in cleaned]

    if is_restaurant:
        has_breakfast = any("breakfast" in a or "nasto" in a or "nasta" in a for a in lowered)
        has_coffee = any("coffee" in a or "chai" in a or "tea" in a or "drink" in a or "beverage" in a for a in lowered)
        has_food = any("food" in a or "taste" in a or "breakfast" in a or "snack" in a or "bakery" in a for a in lowered)
        has_service = any("service" in a or "staff" in a for a in lowered)
        has_ambience = any("ambience" in a or "atmosphere" in a or "vibe" in a for a in lowered)
        has_clean = any("clean" in a or "sitting" in a for a in lowered)

        if has_breakfast and has_coffee:
            return {"hindi": "नाश्ता और चाय", "gujarati": "નાસ્તો અને ચા"}.get(lang, "breakfast and chai")
        if has_breakfast:
            return {"hindi": "नाश्ता", "gujarati": "નાસ્તો"}.get(lang, "breakfast")
        if has_coffee:
            return {"hindi": "चाय और कॉफ़ी", "gujarati": "ચા અને કૉફી"}.get(lang, "coffee and tea")
        if has_food and not has_service and len(cleaned) == 1:
            return {"hindi": "स्वादिष्ट भोजन", "gujarati": "સ્વાદિષ્ટ વાનગીઓ"}.get(lang, "food")
        if has_service and len(cleaned) == 1:
            return {"hindi": "सर्विस", "gujarati": "સર્વિસ"}.get(lang, "service")
        if has_ambience and len(cleaned) == 1:
            return {"hindi": "माहौल", "gujarati": "વાતાવરણ"}.get(lang, "atmosphere")
        if has_clean and len(cleaned) == 1:
            return {"hindi": "बैठक व्यवस्था और साफ़-सफ़ाई", "gujarati": "બેઠક વ્યવસ્થા અને સ્વચ્છતા"}.get(
                lang, "seating area and cleanliness"
            )

    chosen = cleaned[:2]
    if lang == "hindi":
        return " और ".join(chosen)
    if lang == "gujarati":
        return " અને ".join(chosen)
    return " and ".join(c.lower() for c in chosen)


def _select_emojis(rating: int, aspects: List[str], preference: str, industry_id: str) -> str:
    """Strict rating calibration: zero positive or playful emojis on 1-star (and 2-star unless noted)."""
    if preference == "none" or rating <= 2:
        return ""
    from backend.app.api.prompts import pick_tasteful_emojis
    return pick_tasteful_emojis(rating, aspects, preference=preference, industry_id=industry_id)


def compose_dictionary_ideas(
    rating: int,
    aspects: List[str],
    user_note: str = "",
    business_name: str = "Nasta Ghar",
    language: str = "english",
    category: Optional[str] = None,
    industry_id: Optional[str] = None,
    effective_topics: Optional[List[str]] = None,
) -> List[Dict[str, str]]:
    """
    Generates 3 distinct, zero-fabrication contextual review ideas using the structured dictionary.
    """
    r = _clamp_rating(rating)
    lang, supported_lang = normalize_language_with_status(language)
    b_name = _clean_business_name(business_name, lang)
    ind_id, visit_noun, _, alt_visit = _resolve_framings(industry_id, category, lang)
    is_restaurant = (ind_id == "restaurant")

    topic_str = _format_topics(aspects or [], lang, is_restaurant)
    clean_note = _sanitize_note(user_note)
    note_fragment = f" {clean_note.rstrip('.!')}." if clean_note else ""

    openings = RATING_OPENINGS[r][lang]
    topic_clauses = TOPIC_CLAUSES[r][lang]
    closings = RATING_CLOSINGS[r][lang]

    # Maintain exact historical focus labels tested across EN/HI/GU suites
    if lang == "gujarati":
        focuses = ("ટૂંકું અને સ્વાભાવિક", "વિગતવાર અને અભિવ્યક્તિપૂર્ણ", "સરળ અને વ્યક્તિગત")
    elif lang == "hindi":
        focuses = ("छोटा और स्वाभाविक", "विस्तृत और स्पष्ट", "सरल और व्यक्तिगत")
    else:
        focuses = ("Short & Natural", "Detailed & Expressive", "Simple & Personal")

    # Deterministic variation anchor so different tenants/aspects feel varied without random thrashing
    seed_bytes = hashlib.sha256(f"{ind_id}|{category or ''}|{topic_str}|{r}|{b_name}".encode("utf-8")).digest()
    base_idx = seed_bytes[0]

    emojis_opt1 = _select_emojis(r, aspects, "single", ind_id)
    emojis_opt2 = _select_emojis(r, aspects, "light", ind_id)

    # Idea 1: Short & Natural (no fabricated claims; neutral starter if both topics and note missing)
    open_1 = openings[base_idx % len(openings)].format(biz=b_name, visit=visit_noun)
    if topic_str:
        t_part_1 = topic_clauses[base_idx % len(topic_clauses)].format(topic=topic_str)
        idea_1_text = f"{open_1} {t_part_1}{note_fragment}{emojis_opt1}".strip()
    elif clean_note:
        idea_1_text = f"{open_1}{note_fragment}{emojis_opt1}".strip()
    else:
        if r >= 4 or r <= 2:
            c1 = closings[base_idx % len(closings)]
            idea_1_text = f"{open_1} {c1}{emojis_opt1}".strip()
        else:
            starter = NEUTRAL_EMPTY_INFO_PROMPTS[lang][0].format(biz=b_name, visit=visit_noun)
            idea_1_text = f"{open_1} {starter}".strip()

    # Idea 2: Detailed & Expressive (distinct opening + topic clause + closing)
    open_2 = openings[(base_idx + 1) % len(openings)].format(biz=b_name, visit=alt_visit if alt_visit else visit_noun)
    close_2 = closings[(base_idx + 1) % len(closings)]
    if topic_str:
        t_part_2 = topic_clauses[(base_idx + 1) % len(topic_clauses)].format(topic=topic_str)
        idea_2_text = f"{open_2} {t_part_2}{note_fragment} {close_2}{emojis_opt2}".strip()
    elif clean_note:
        idea_2_text = f"{open_2}{note_fragment} {close_2}{emojis_opt2}".strip()
    else:
        idea_2_text = f"{open_2} {close_2}{emojis_opt2}".strip()

    # Idea 3: Simple & Personal
    open_3 = openings[(base_idx + 2) % len(openings)].format(biz=b_name, visit=visit_noun)
    close_3 = closings[(base_idx + 2) % len(closings)]
    if topic_str:
        if lang == "hindi":
            personal_topic = f"{topic_str} का अनुभव उल्लेखनीय रहा।" if r >= 4 else f"{topic_str} पर ध्यान देने की अपेक्षा रही।"
        elif lang == "gujarati":
            personal_topic = f"{topic_str}નો અનુભવ નોંધપાત્ર રહ્યો." if r >= 4 else f"{topic_str} પર વધુ ધ્યાનની અપેક્ષા રહી."
        else:
            personal_topic = (
                f"Especially appreciated the {topic_str}."
                if r >= 4
                else (f"The {topic_str} felt mixed." if r == 3 else f"The {topic_str} needs real improvement.")
            )
        idea_3_text = f"{open_3} {personal_topic}{note_fragment} {close_3}{emojis_opt1}".strip()
    else:
        idea_3_text = f"{open_3}{note_fragment} {close_3}".strip()

    return [
        {"id": "idea_1", "focus": focuses[0], "text": idea_1_text, "language_fallback": not supported_lang},
        {"id": "idea_2", "focus": focuses[1], "text": idea_2_text, "language_fallback": not supported_lang},
        {"id": "idea_3", "focus": focuses[2], "text": idea_3_text, "language_fallback": not supported_lang},
    ]


def compose_dictionary_review(
    rating: int,
    aspects: List[str],
    user_note: str = "",
    selected_idea: Optional[str] = None,
    tone: str = "natural",
    length: str = "medium",
    dining_type: str = "dine_in",
    emoji_preference: str = "light",
    business_name: str = "Nasta Ghar",
    language: str = "english",
    category: Optional[str] = None,
    industry_id: Optional[str] = None,
    effective_topics: Optional[List[str]] = None,
    variation_index: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Synthesizes a contextual, grounded review draft using ONLY dictionary structures,
    preserving genuine customer experience, length calibration, tone, and variation on regeneration.
    Never calls PyTorch, Transformers, or Cloud LLMs.
    """
    r = _clamp_rating(rating)
    lang, supported_lang = normalize_language_with_status(language)
    b_name = _clean_business_name(business_name, lang)
    ind_id, visit_noun, _, alt_visit = _resolve_framings(industry_id, category, lang)
    is_restaurant = (ind_id == "restaurant")

    topic_str = _format_topics(aspects or [], lang, is_restaurant)
    clean_note = _sanitize_note(user_note)
    note_fragment = f" {clean_note.rstrip('.!')}." if clean_note else ""
    emojis = _select_emojis(r, aspects or [], emoji_preference, ind_id)

    openings = RATING_OPENINGS[r][lang]
    topic_clauses = TOPIC_CLAUSES[r][lang]
    closings = RATING_CLOSINGS[r][lang]

    norm_len = (length or "medium").lower().strip()
    if norm_len not in ("short", "medium", "detailed"):
        norm_len = "medium"

    norm_tone = (tone or "natural").lower().strip()
    if variation_index is not None:
        v_idx = int(variation_index)
    elif selected_idea and selected_idea.strip():
        # Pick an alternate variation deterministically when regenerating existing text
        digest = hashlib.sha256(selected_idea.strip().encode("utf-8")).digest()
        v_idx = (digest[0] % max(1, len(openings) - 1)) + 1
    else:
        tone_offset = {"natural": 0, "casual": 1, "professional": 2, "short": 0, "detailed": 1}.get(norm_tone, 0)
        v_idx = tone_offset

    # Assemble candidate drafts and ensure regeneration avoids identical duplication of selected_idea
    prev_clean = (selected_idea or "").strip()
    chosen_draft = ""
    used_idx = v_idx

    for offset in range(max(len(openings), 3)):
        idx = v_idx + offset
        v_noun = visit_noun if (idx % 2 == 0 or not alt_visit) else alt_visit
        opening = openings[idx % len(openings)].format(biz=b_name, visit=v_noun)
        closing = closings[idx % len(closings)]

        parts: List[str] = [opening]
        if topic_str and norm_len != "short":
            parts.append(topic_clauses[idx % len(topic_clauses)].format(topic=topic_str))
        elif topic_str and norm_len == "short":
            if lang == "english":
                parts[0] = opening.rstrip(".!") + f" — appreciated the {topic_str}." if r >= 4 else f"{opening} {topic_clauses[idx % len(topic_clauses)].format(topic=topic_str)}"
        if clean_note:
            parts.append(f"{clean_note.rstrip('.!')}.")
        elif not topic_str and norm_len != "short":
            parts.append(NEUTRAL_EMPTY_INFO_PROMPTS[lang][idx % len(NEUTRAL_EMPTY_INFO_PROMPTS[lang])].format(biz=b_name, visit=v_noun))

        if norm_len == "detailed":
            parts.append(closing)
        elif norm_len == "medium" and (r >= 4 or r <= 2 or clean_note or topic_str):
            parts.append(closing)

        candidate = " ".join(p.strip() for p in parts if p and p.strip()).strip()
        if emojis and not candidate.endswith(emojis.strip()):
            candidate = f"{candidate}{emojis}"

        if not prev_clean or candidate != prev_clean or offset == len(openings) - 1:
            chosen_draft = candidate
            used_idx = idx
            break

    # If customer passed custom edited draft via `selected_idea` and explicitly also added a new `user_note`
    if prev_clean and prev_clean == chosen_draft and clean_note and clean_note.lower() not in prev_clean.lower():
        sep = " — " if lang == "english" else " "
        chosen_draft = f"{prev_clean.rstrip('.! ')}{sep}{clean_note.rstrip('.!')}.{emojis}"

    conflict_warning = _detect_rating_note_conflict(r, clean_note)
    return {
        "review": chosen_draft[:2000],
        "provider": "ahre-dictionary-engine",
        "generation_mode": "dictionary",
        "industry_id": ind_id,
        "language": lang,
        "language_fallback": not supported_lang,
        "length": norm_len,
        "variation_used": used_idx,
        "conflict_warning": conflict_warning,
        "notes_applied": bool(clean_note),
        "topics_applied": bool(topic_str),
    }


def validate_dictionary_composition(
    rating: int,
    review_text: str,
    language: str = "english",
    aspects: Optional[List[str]] = None,
    user_note: Optional[str] = None,
    industry_id: Optional[str] = None,
    conflict_warning: Optional[str] = None,
    has_arbitrary_customer_text: Optional[bool] = None,
) -> Dict[str, Any]:
    """
    Lightweight deterministic verification of dictionary-generated output.
    Strictly DOES NOT claim AI NLP sentiment analysis or sarcasm detection ran.
    """
    r = _clamp_rating(rating)
    text = (review_text or "").strip()
    norm_lang, supported_lang = normalize_language_with_status(language)
    warnings: List[str] = []

    if not text or len(text) > 2000:
        return {
            "sentiment": "Neutral",
            "confidence": 0.0,
            "rating_consistent": False,
            "is_sarcastic": False,
            "warnings": ["Review text is missing or exceeds 2000 characters."],
            "validation_mode": "deterministic_dictionary",
            "nlp_validated": False,
        }

    if not supported_lang:
        warnings.append("Requested browser language is unsupported in dictionary mode; English phrasing was used.")

    note_conflict = conflict_warning or _detect_rating_note_conflict(r, user_note or text)
    if note_conflict:
        warnings.append(note_conflict)
    elif has_arbitrary_customer_text or (user_note and user_note.strip()):
        warnings.append(
            "Generated with structural checks only; arbitrary notes were not checked by AI sentiment or sarcasm models. Please review before posting."
        )

    # Script check matching CustomerReview / service fidelity rules
    if norm_lang == "gujarati":
        guj_chars = sum(1 for c in text if 0x0A80 <= ord(c) <= 0x0AFF)
        script_ok = guj_chars >= 3
    elif norm_lang == "hindi":
        hin_chars = sum(1 for c in text if 0x0900 <= ord(c) <= 0x097F)
        script_ok = hin_chars >= 3
    else:
        script_ok = len(text) >= 5

    if not script_ok:
        warnings.append("Generated text script verification did not meet expected language rules; please edit before posting.")

    # Cross-check non-restaurant leakage safeguard
    if industry_id and industry_id not in ("restaurant", "unclassified"):
        low = text.lower()
        if "breakfast and chai" in low or "margherita pizza" in low:
            warnings.append("Industry terminology mismatch detected; please review your draft.")

    if r >= 4:
        calibrated_sentiment = "Positive"
    elif r == 3:
        calibrated_sentiment = "Neutral"
    else:
        calibrated_sentiment = "Negative"

    consistent = script_ok and (note_conflict is None)
    return {
        "sentiment": calibrated_sentiment,
        "confidence": 0.0,  # Honest zero ML confidence because no AI sentiment model ran
        "rating_consistent": consistent,
        "is_sarcastic": False,
        "warnings": warnings,
        "validation_mode": "deterministic_dictionary",
        "nlp_validated": False,
    }
