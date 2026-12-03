"""
Humanized Prompt Engineering & Real-World Review Synthesis Engine for ChurnLens / VRAJA AI.
Strictly adheres to:
1. Zero fabrication (never invent unmentioned dishes, staff names, or events).
2. Proper native script language enforcement (Gujarati in Gujarati Unicode script, Hindi in Devanagari script, English in natural English).
3. Human-like natural phrasing (15-45 words, everyday language, no corporate jargon).
4. 1-2 contextual emojis for every rating level (tasteful, rating-appropriate).
5. Review idea generation (3 distinct perspectives: Short & Natural, Detailed & Expressive, Simple & Personal).
"""

import random
from typing import List, Dict, Any, Optional

SYSTEM_HUMANIZED_PROMPT = """You are helping a customer write a short, genuine review to post on Google Maps.

CORE PRINCIPLES:
1. WRITE LIKE A NORMAL PERSON typing on their phone, not like a marketing professional.
2. SCRIPT & LANGUAGE RULES:
   - If Gujarati: Write the complete review in natural, grammatically correct Gujarati using Gujarati Unicode script (ગુજરાતી લિપિ). Every sentence must be written in Gujarati script. Never transliterate Gujarati into English/Roman letters. Never generate Roman Gujarati, Gujlish, Hinglish, or English sentences mixed with Gujarati words. Use natural Gujarati vocabulary and grammar, preserving the customer's original meaning and factual details.
   - If Hindi: Write the complete review in natural, grammatically correct Hindi using Devanagari script (देवनागरी लिपि). Every sentence must be written in Devanagari script. Never transliterate Hindi into English/Roman letters. Never generate Roman Hindi or Hinglish. Use natural Hindi vocabulary and grammar.
   - If English: Write in simple, natural everyday English.
   - NEVER generate in English and translate via translation tools. Formulate naturally in the requested native language and script.
3. STRICT ZERO FABRICATION:
   - Reflect ONLY information supplied by the customer or selected from the provided options.
   - NEVER invent dishes, drinks, ingredients, prices, staff names, wait times, parking, delivery, live music, discounts, or events that were not provided.
4. FORBIDDEN PHRASES: Do NOT use "culinary excellence", "exceptional hospitality", "truly unforgettable experience", "top-tier", "delighted", "remarkable", "artisanal craftsmanship", or corporate openings/closings.
5. LENGTH: Calibrate length naturally to the number of selected topics (15-45 words for 0-2 topics, expanding smoothly when 3-20 topics are selected so every topic fits cleanly without padding).
6. TOPIC FIDELITY: Cover EVERY customer-selected topic naturally without inventing unselected items and without merging distinct items (keep Coffee separate from Tea unless both are selected).
7. EMOJIS: Use 1 to 2 tasteful, contextual emojis for 4-5 stars, 0-1 for 3 stars, 0 for 1-2 stars.
8. STAR CALIBRATION:
   - 5 Stars: Genuinely happy, warm, enthusiastic, would return.
   - 4 Stars: Very good visit, positive but natural and slightly measured.
   - 3 Stars: Balanced, decent experience with minor drawback noted honestly.
   - 2 Stars: Disappointed with specific aspect, constructive, hope for improvement.
   - 1 Star: Honest dissatisfaction without aggression, polite but firm.

Output ONLY the review text. No quotes, no intro, no conversational filler.
"""

def normalize_language(lang: Optional[str]) -> str:
    """Normalizes language string to 'english', 'hindi', or 'gujarati'."""
    if not lang:
        return "english"
    l = lang.lower().strip()
    if "guj" in l or l == "gu" or l.startswith("gu-") or l.startswith("gu_"):
        return "gujarati"
    if "hin" in l or l == "hi" or l.startswith("hi-") or l.startswith("hi_"):
        return "hindi"
    return "english"

# Contextual emoji mapping across all supported industries
EMOJI_MAP = {
    # Food & Restaurant
    "coffee": "☕",
    "chai": "☕",
    "tea": "☕",
    "drinks": "☕",
    "beverage": "☕",
    "food": "😋",
    "breakfast": "🍳",
    "snacks": "🥪",
    "taste": "😋",
    "flavour": "😋",
    "bakery": "🥐",
    "dessert": "🍰",
    # Hotel & Accommodation
    "room": "🛏️",
    "stay": "🏨",
    "hotel": "🏨",
    "resort": "🌴",
    "bed": "🛏️",
    # Fitness & Wellness
    "gym": "💪",
    "fitness": "🏋️",
    "workout": "💪",
    "trainer": "🏃",
    "equipment": "🏋️",
    # Salon & Spa
    "hair": "💇",
    "salon": "✂️",
    "spa": "💆",
    "beauty": "✨",
    "facial": "✨",
    # Retail
    "shopping": "🛍️",
    "store": "🛍️",
    "collection": "✨",
    "billing": "🧾",
    # Automotive
    "car": "🚗",
    "vehicle": "🚗",
    "repair": "🔧",
    "service": "🔧",
    "mechanic": "🔧",
    # Education
    "teaching": "📚",
    "class": "🎓",
    "learning": "📖",
    "faculty": "👨‍🏫",
    # Events
    "event": "🎉",
    "banquet": "🎊",
    "wedding": "✨",
    "celebration": "🎉",
    # Travel
    "travel": "✈️",
    "tour": "🧳",
    "trip": "🌍",
    # Common / Shared
    "atmosphere": "✨",
    "ambience": "✨",
    "vibe": "✨",
    "service": "😊",
    "staff": "😊",
    "cleanliness": "✨",
    "value": "👍",
    "price": "👍",
    "love": "❤️",
    "return": "❤️",
    "happy": "😊",
}

def pick_tasteful_emojis(rating: int, aspects: List[str], preference: str = "light", industry_id: Optional[str] = None) -> str:
    """Selects 1-2 tasteful contextual emojis based on rating, industry, and mentioned aspects."""
    if preference == "none" or rating <= 1:
        return ""

    emojis = []
    aspect_text = " ".join([a.lower() for a in aspects])

    # Industry or aspect-first emoji selection
    if "breakfast" in aspect_text or "nasta" in aspect_text:
        emojis.append(EMOJI_MAP["breakfast"])
    elif any(k in aspect_text for k in ("chai", "tea", "coffee", "drink", "beverage")):
        emojis.append(EMOJI_MAP["chai"])
    elif any(k in aspect_text for k in ("snack", "sandwich")):
        emojis.append(EMOJI_MAP["snacks"])
    elif any(k in aspect_text for k in ("food", "taste", "flavour", "dish")):
        emojis.append(EMOJI_MAP["taste"])
    elif any(k in aspect_text for k in ("gym", "workout", "fitness", "trainer", "machine")):
        emojis.append(EMOJI_MAP.get("fitness", "💪"))
    elif any(k in aspect_text for k in ("room", "stay", "bed")):
        emojis.append(EMOJI_MAP.get("room", "🛏️"))
    elif any(k in aspect_text for k in ("hair", "salon", "facial", "spa", "styling")):
        emojis.append(EMOJI_MAP.get("salon", "✂️"))
    elif any(k in aspect_text for k in ("car", "repair", "vehicle", "mechanic")):
        emojis.append(EMOJI_MAP.get("repair", "🔧"))
    elif any(k in aspect_text for k in ("class", "teaching", "learning", "course")):
        emojis.append(EMOJI_MAP.get("teaching", "📚"))
    elif any(k in aspect_text for k in ("event", "banquet", "wedding")):
        emojis.append(EMOJI_MAP.get("event", "🎉"))
    elif any(k in aspect_text for k in ("tour", "travel", "trip")):
        emojis.append(EMOJI_MAP.get("travel", "✈️"))
    elif any(k in aspect_text for k in ("store", "shop", "product", "collection")):
        emojis.append(EMOJI_MAP.get("shopping", "🛍️"))
    elif any(k in aspect_text for k in ("value", "price")):
        emojis.append(EMOJI_MAP["value"])

    if any(k in aspect_text for k in ("ambience", "atmosphere", "vibe")):
        emojis.append(EMOJI_MAP["atmosphere"])
    elif any(k in aspect_text for k in ("service", "staff", "hospitality")):
        emojis.append(EMOJI_MAP["service"])

    if not emojis:
        if rating == 5:
            emojis = ["😊", "❤️"]
        elif rating == 4:
            emojis = ["😊"]
        elif rating == 3:
            emojis = ["🙂"]
        elif rating == 2:
            emojis = ["😕"]
        else:
            emojis = ["😞"]

    selected = emojis[:2] if preference == "light" else emojis[:1]
    return " " + "".join(selected) if selected else ""

def _clean_business_name(name: str, lang: str) -> str:
    n = (name or "").strip()
    if not n or n in ("default_business", "default", "nasta_ghar", "nasta-ghar"):
        if lang == "gujarati":
            return "નાસ્તા ઘર"
        elif lang == "hindi":
            return "नाश्ता घर"
        return "Nasta Ghar"
    if n in ("Nasta Ghar", "NastaGhar"):
        if lang == "gujarati":
            return "નાસ્તા ઘર"
        elif lang == "hindi":
            return "नाश्ता घर"
    return n

def generate_candidate_ideas(
    rating: int,
    aspects: List[str],
    user_note: str = "",
    business_name: str = "Nasta Ghar",
    language: str = "english",
    category: Optional[str] = None,
    industry_id: Optional[str] = None,
    effective_topics: Optional[List[str]] = None
) -> List[Dict[str, str]]:
    """
    Generates up to 3 distinct, strictly factually grounded review candidate ideas
    using the shared structured multilingual dictionary engine.
    """
    from backend.app.core.dictionary.engine import compose_dictionary_ideas
    raw = compose_dictionary_ideas(
        rating=rating,
        aspects=aspects,
        user_note=user_note,
        business_name=business_name,
        language=language,
        category=category,
        industry_id=industry_id,
        effective_topics=effective_topics,
    )
    return [{"id": item["id"], "focus": item["focus"], "text": item["text"]} for item in raw]


def humanize_review_draft(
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
) -> str:
    """
    Deterministic Humanization Engine delegating to the shared structured dictionary engine
    adhering to contextual emojis, zero fabrication, industry context, and native EN/HI/GU scripts.
    """
    from backend.app.core.dictionary.engine import compose_dictionary_review
    res = compose_dictionary_review(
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
        effective_topics=effective_topics,
    )
    return res["review"]

def compute_prompt_length_bounds(topic_count: int, length: str = "medium") -> tuple[int, int]:
    """Dynamically scales target word bounds cleanly based on selected category count and length preference."""
    n = max(0, int(topic_count))
    norm_len = (length or "medium").lower().strip()
    if n <= 2:
        base_min, base_max = (15, 35) if norm_len == "short" else ((30, 65) if norm_len == "detailed" else (15, 45))
    elif n <= 5:
        base_min, base_max = (25, 60) if norm_len == "short" else ((45, 90) if norm_len == "detailed" else (30, 75))
    elif n <= 10:
        base_min, base_max = (40, 85) if norm_len == "short" else ((65, 130) if norm_len == "detailed" else (50, 110))
    else:
        base_min, base_max = (60, 125) if norm_len == "short" else ((85, 180) if norm_len == "detailed" else (70, 155))
    return base_min, base_max


def build_humanized_prompt(
    rating: int,
    aspects: List[str],
    user_note: str = "",
    selected_idea: Optional[str] = None,
    tone: str = "natural",
    length: str = "medium",
    dining_type: str = "dine_in",
    emoji_preference: str = "light",
    business_name: str = "the business",
    language: str = "english",
    category: Optional[str] = None,
    industry_id: Optional[str] = None,
    effective_topics: Optional[List[str]] = None,
    missing_aspects: Optional[List[str]] = None,
) -> str:
    lang = normalize_language(language)
    b_name = _clean_business_name(business_name, lang)
    from backend.app.core.industry_registry import resolve_industry
    from backend.app.core.dictionary.engine import deduplicate_aspects, localize_topic

    ind_def = resolve_industry(category=category, explicit_industry_id=industry_id)
    cleaned_aspects = deduplicate_aspects(aspects, max_items=20)
    localized_aspects = [localize_topic(a, lang) for a in cleaned_aspects]
    aspects_str = ", ".join(localized_aspects) if localized_aspects else "General visit"
    min_words, max_words = compute_prompt_length_bounds(len(cleaned_aspects), length)

    clean_note = user_note.strip() if user_note else ""
    note_instruction = (
        f'Customer note: "{clean_note}"'
        if clean_note
        else "No customer note provided. Rely strictly on the selected topics."
    )
    clean_idea = selected_idea.strip() if selected_idea else ""
    idea_instruction = (
        f'The customer picked this starting idea: "{clean_idea}". Personalize it naturally without changing its facts.'
        if clean_idea
        else "Create a fresh natural review idea."
    )

    correction_line = ""
    if missing_aspects:
        clean_missing = [localize_topic(a, lang) for a in deduplicate_aspects(missing_aspects, max_items=20)]
        if clean_missing:
            correction_line = (
                f"\n- IMPORTANT CORRECTION: Your previous draft omitted these customer-selected topics: "
                f"{', '.join(clean_missing)}. Ensure EVERY selected topic is naturally included without inventing extra details."
            )

    if lang == "gujarati":
        lang_rule = (
            "Language & Writing System: Write the complete review in natural, grammatically correct Gujarati using Gujarati Unicode script (ગુજરાતી લિપિ). "
            "Every sentence and every category mention must be written in Gujarati script. Never transliterate Gujarati into English letters. "
            "Never generate Roman Gujarati, Gujlish, Hinglish, or English sentences mixed with Gujarati words. "
            "Use natural Gujarati vocabulary and preserve the customer's original meaning and factual details."
        )
    elif lang == "hindi":
        lang_rule = (
            "Language & Writing System: Write the complete review in natural, grammatically correct Hindi using Devanagari script (देवनागरी लिपि). "
            "Every sentence and every category mention must be written in Devanagari script. Never transliterate Hindi into English letters. "
            "Never generate Roman Hindi or Hinglish. Use natural Hindi vocabulary and preserve the customer's original meaning."
        )
    else:
        lang_rule = "Language & Writing System: Write the complete review in natural everyday English."

    coverage_rule = (
        f"You MUST mention all {len(cleaned_aspects)} selected topics cleanly with natural grammar (do NOT drop any selected topic, do NOT add unselected topics, and never convert Coffee into Coffee & Tea unless both were selected)."
        if cleaned_aspects
        else "No specific category was selected; write a concise experience-grounded review without inventing topics."
    )

    return f"""Draft a short, human-like {ind_def.display_name} review:
- Star Rating: {rating} of 5 Stars
- Business Name: {b_name}
- Industry: {ind_def.display_name} ({ind_def.industry_id})
- Category: {category or ind_def.default_subcategory}
- Context: {ind_def.prompt_context}
- Selected Topics ({len(cleaned_aspects)}): {aspects_str}
- Topic Coverage Rule: {coverage_rule}
- {lang_rule}
- {note_instruction}
- {idea_instruction}
- Length: {min_words} to {max_words} words
- Emojis: {emoji_preference} (at most 1-2 for 4-5 stars, 0-1 for 3 stars, 0 for 1-2 stars)
- Tone: Natural, friendly, human tone. Never use marketing or corporate words. Zero fabrication.{correction_line}

Output ONLY the review text."""


def resolve_industry_id(business_id: Optional[str] = None, category: Optional[str] = None) -> str:
    """Helper to resolve canonical industry ID from business attributes."""
    from backend.app.core.industry_registry import resolve_industry
    ind = resolve_industry(category=category)
    return ind.industry_id if ind else "restaurant"


def extract_aspect_summary(aspects: Optional[List[str]] = None, language: str = "english") -> str:
    """Helper to format a concise aspect summary for prompts."""
    if not aspects:
        return ""
    return ", ".join(aspects)
