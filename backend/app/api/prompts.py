"""
Humanized Prompt Engineering & Real-World Review Synthesis Engine for ChurnLens / VAJRA AI.
Strictly adheres to:
1. Zero fabrication (never invent unmentioned dishes, staff names, or events).
2. Proper native script language enforcement (Gujarati in Gujarati Unicode script, Hindi in Devanagari script, English in natural English).
3. Human-like natural phrasing (15-45 words, everyday language, no corporate jargon).
4. 1-2 contextual emojis for every rating level (tasteful, rating-appropriate).
5. Review idea generation (3 distinct perspectives: Short & Natural, Detailed & Expressive, Simple & Personal).
"""

import hashlib
from typing import List, Dict, Any, Optional, Sequence, Tuple

SYSTEM_HUMANIZED_PROMPT = """You are helping a customer write a short, genuine review to post on Google Maps.

CORE PRINCIPLES:
1. WRITE LIKE A NORMAL PERSON typing on their phone, not like a marketing professional.
2. SCRIPT & LANGUAGE RULES:
   - If Gujarati: Write the complete review in natural, conversational Romanized Gujarati using Latin alphabet characters (a-z, A-Z) ONLY. Example: "Ahi nu coffee ane service banne khub sara hata. Mane ahi no ambience khub gamyo." STRICTLY DO NOT output Gujarati Unicode script characters (ગુજરાતી લિપિ). Do NOT translate back into pure English sentences.
   - If Hindi: Write the complete review in natural, conversational Romanized Hindi using Latin alphabet characters (a-z, A-Z) ONLY. Example: "Yahan ka coffee aur service dono bahut achhe the. Mujhe yahan ka ambience bahut pasand aaya." STRICTLY DO NOT output Devanagari Unicode script characters (देवनागरी लिपि). Do NOT translate back into pure English sentences.
   - If English: Write in simple, natural everyday English using Latin alphabet characters.
   - NEVER generate in Devanagari or Gujarati native script; ALWAYS use natural Romanized phrasing for Hindi/Gujarati.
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

# Contextual emoji pools across categories, content keywords, and industries
EMOJI_MAP = {
    "coffee": "☕",
    "chai": "☕",
    "tea": "☕",
    "drinks": "🥤",
    "beverage": "🧋",
    "food": "🍽️",
    "breakfast": "🍳",
    "snacks": "🥪",
    "taste": "😋",
    "flavour": "🤤",
    "bakery": "🥐",
    "dessert": "🍰",
    "room": "🛏️",
    "stay": "🏨",
    "hotel": "🏨",
    "resort": "🌴",
    "bed": "🛏️",
    "gym": "💪",
    "fitness": "🏋️",
    "workout": "💪",
    "trainer": "🙌",
    "equipment": "🏋️",
    "hair": "💇",
    "salon": "✂️",
    "spa": "💆",
    "beauty": "✨",
    "facial": "✨",
    "shopping": "🛍️",
    "store": "🛍️",
    "collection": "✨",
    "billing": "🧾",
    "car": "🚗",
    "vehicle": "🚗",
    "repair": "🔧",
    "mechanic": "🔧",
    "teaching": "📚",
    "class": "🎓",
    "learning": "📖",
    "faculty": "🎓",
    "event": "🎉",
    "banquet": "🎊",
    "wedding": "✨",
    "celebration": "🎉",
    "travel": "✈️",
    "tour": "🧭",
    "trip": "🌍",
    "atmosphere": "✨",
    "ambience": "🪴",
    "vibe": "🌟",
    "service": "😊",
    "staff": "🙌",
    "cleanliness": "✨",
    "value": "👍",
    "price": "👌",
    "love": "❤️",
    "return": "🥰",
    "happy": "😊",
}

_CULINARY_EMOJIS = frozenset({"🍳", "🥐", "🍽️", "😋", "🤤", "☕", "🥤", "🧋", "🥪", "🍰"})

_KEYWORD_EMOJI_POOLS: Tuple[Tuple[Tuple[str, ...], Tuple[str, ...], bool], ...] = (
    # (keywords, emoji pool, is_culinary)
    (("chai", "tea", "coffee", "espresso", "latte", "drink", "beverage", "juice", "shake"), ("☕", "🥤", "🧋"), True),
    (("breakfast", "nashta", "nasta", "nashto", "brunch", "poha", "paratha", "idli", "dosa"), ("🍳", "🥐", "🍽️"), True),
    (("bakery", "cake", "pastry", "dessert", "sweet", "snack", "sandwich", "baked"), ("🍰", "🍨", "🥐"), True),
    (("food", "taste", "flavour", "flavor", "dish", "meal", "dining", "dinner", "lunch", "catering", "khana", "swad"), ("🍽️", "😋", "🤤"), True),
    (("ambience", "ambiance", "atmosphere", "vibe", "seating", "decor", "music", "interior", "quiet", "peaceful", "vatavaran", "mahol"), ("✨", "🪴", "🌟"), False),
    (("clean", "hygiene", "sanit", "tidy", "swachh", "safai"), ("✨", "🌟", "👌"), False),
    (("staff", "service", "hospitality", "friendly", "waiter", "team", "courteous", "advisor", "barista", "vyavahar"), ("😊", "🙌", "🤝"), False),
    (("quick", "fast", "speed", "turnaround", "timel", "wait", "billing", "checkout", "zadap", "tez"), ("⚡", "👌", "😊"), False),
    (("packaging", "parcel", "delivery", "takeaway", "takeout", "box", "packed"), ("📦", "🛍️", "👌"), False),
    (("value", "price", "pricing", "offer", "worth", "money", "fair", "budget", "bhav", "daam"), ("👍", "👌", "💯"), False),
    (("room", "stay", "bed", "hotel", "resort", "check-in", "suite", "amenities"), ("🏨", "🛏️", "✨", "🌟"), False),
    (("gym", "fitness", "workout", "trainer", "equipment", "weights", "yoga", "pilates", "cardio"), ("💪", "🏋️", "🙌", "⭐"), False),
    (("hair", "salon", "barber", "stylist", "spa", "facial", "massage", "nail", "lash", "skin", "groom"), ("✂️", "💆", "✨", "🌟"), False),
    (("store", "shop", "shopping", "product", "variety", "collection", "fashion", "apparel", "shoe", "retail", "grocery"), ("🛍️", "✨", "👍", "💯"), False),
    (("car", "vehicle", "repair", "mechanic", "workshop", "auto", "handover"), ("🚗", "🔧", "🤝", "👍"), False),
    (("faculty", "teaching", "study", "class", "coaching", "course", "doubt", "mentor", "curriculum"), ("📚", "🎓", "⭐", "🙌"), False),
    (("event", "banquet", "wedding", "party", "celebration", "venue", "sound", "stage"), ("🎉", "🎊", "✨", "🌟"), False),
    (("travel", "tour", "trip", "itinerary", "guide", "flight", "transport", "cab"), ("✈️", "🧭", "🌍", "✨"), False),
)

_INDUSTRY_EMOJI_POOLS: Dict[str, Tuple[str, ...]] = {
    "restaurant": ("🍽️", "😋", "☕", "✨", "😊", "🙌"),
    "hotel": ("🏨", "🛏️", "✨", "😊", "🌟", "⭐"),
    "fitness": ("💪", "🏋️", "🙌", "⭐", "💯", "✨"),
    "salon": ("✂️", "💆", "✨", "😊", "🌟", "❤️"),
    "retail": ("🛍️", "✨", "👍", "😊", "💯", "⭐"),
    "automotive": ("🚗", "🔧", "🤝", "👍", "⭐", "💯"),
    "education": ("📚", "🎓", "⭐", "🙌", "💯", "✨"),
    "events": ("🎉", "🎊", "✨", "🌟", "🙌", "❤️"),
    "travel": ("✈️", "🧭", "🌍", "✨", "😊", "⭐"),
    "unclassified": ("😊", "✨", "👍", "⭐", "❤️", "💯"),
}

_OVERALL_POSITIVE_POOL: Tuple[str, ...] = ("🎉", "⭐", "💯", "❤️", "🥰", "😊", "✨", "🌟")
_NEUTRAL_RATING_POOL: Tuple[str, ...] = ("🙂", "👍", "👌")


def _collect_contextual_emoji_candidates(
    rating: int,
    aspects: Sequence[str],
    user_note: str = "",
    industry_id: Optional[str] = None,
) -> List[str]:
    """Build an ordered, deduplicated list of contextual emojis across matched categories & content."""
    if rating <= 2:
        return []

    combined_text = " ".join([*(a.lower() for a in (aspects or [])), (user_note or "").lower()])
    is_restaurant = (industry_id or "restaurant").strip().lower() == "restaurant"
    has_culinary_context = is_restaurant or any(
        k in combined_text for k in ("food", "dining", "catering", "coffee", "chai", "tea", "breakfast", "snack", "dessert", "cake", "bakery")
    )

    if rating == 3:
        pool: List[str] = list(_NEUTRAL_RATING_POOL)
        for kw_list, emojis, is_culinary in _KEYWORD_EMOJI_POOLS:
            if is_culinary and not has_culinary_context:
                continue
            if any(k in combined_text for k in kw_list):
                for e in emojis:
                    if e not in ("🤤", "❤️", "🥰", "🎉") and e not in pool:
                        pool.append(e)
        return pool

    matched_pools: List[Tuple[str, ...]] = []
    # Match each aspect individually first so multiple selected categories interleave cleanly
    for item in [*(aspects or []), user_note or ""]:
        low = item.lower().strip()
        if not low:
            continue
        for kw_list, emojis, is_culinary in _KEYWORD_EMOJI_POOLS:
            if is_culinary and not has_culinary_context:
                continue
            if any(k in low for k in kw_list) and emojis not in matched_pools:
                matched_pools.append(emojis)

    ordered: List[str] = []
    if matched_pools:
        max_len = max(len(p) for p in matched_pools)
        for idx in range(max_len):
            for group in matched_pools:
                em = group[idx % len(group)]
                if em not in ordered:
                    ordered.append(em)

    ind_key = (industry_id or "unclassified").strip().lower()
    for em in _INDUSTRY_EMOJI_POOLS.get(ind_key, _INDUSTRY_EMOJI_POOLS["unclassified"]):
        if not has_culinary_context and em in _CULINARY_EMOJIS:
            continue
        if em not in ordered:
            ordered.append(em)

    for em in _OVERALL_POSITIVE_POOL:
        if em not in ordered:
            ordered.append(em)

    return ordered


def select_varied_emoji_plan(
    rating: int,
    aspects: Sequence[str],
    user_note: str = "",
    industry_id: Optional[str] = None,
    seed: int = 0,
    preference: str = "light",
) -> Dict[str, Any]:
    """
    Selects independent, non-repeating contextual emojis and placement slots
    for Short, Medium, Detailed review suggestions and single review drafts.
    """
    if preference == "none" or rating <= 2:
        return {"ideas": [[], [], []], "positions": [[], [], []], "draft": []}

    pool = _collect_contextual_emoji_candidates(rating, aspects, user_note, industry_id)
    if not pool:
        return {"ideas": [[], [], []], "positions": [[], [], []], "draft": []}

    # Deterministic rotation controlled by caller seed + input hash
    ctx_digest = hashlib.sha256(
        f"{industry_id or ''}|{rating}|{'|'.join(sorted(a.lower() for a in aspects))}|{user_note.strip()}|{seed}".encode("utf-8")
    ).digest()
    rot = ctx_digest[0] + int(seed or 0)

    if rating == 3:
        e1 = pool[rot % len(pool)]
        e2 = pool[(rot + 1) % len(pool)]
        return {
            "ideas": [[e1], [], [e2]] if rot % 2 == 0 else [[e1], [e2], []],
            "positions": [["end"], [], ["after_sentence_1"]] if rot % 2 == 0 else [["mid"], ["end"], []],
            "draft": [e1],
        }

    # Rotate candidate pool across the top curated category/industry emojis so contextual relevance stays high
    picks: List[str] = []
    focus_span = min(len(pool), 3 if seed == 0 else 6)
    start_offset = rot % focus_span
    for i in range(len(pool)):
        candidate = pool[(start_offset + i) % len(pool)]
        if candidate not in picks:
            picks.append(candidate)
        if len(picks) >= 5:
            break

    while len(picks) < 5:
        for em in _OVERALL_POSITIVE_POOL:
            if em not in picks:
                picks.append(em)
            if len(picks) >= 5:
                break
        if len(picks) < 5:
            picks.append(_OVERALL_POSITIVE_POOL[len(picks) % len(_OVERALL_POSITIVE_POOL)])

    short_pos_choices = ("prefix", "mid", "end")
    med_pos_choices = (("after_sentence_1", "end"), ("prefix", "end"), ("mid", "end"))
    det_pos_choices = (("mid", "after_sentence_1"), ("prefix", "after_sentence_2"), ("after_sentence_1", "end"))

    p_idx = (rot + ctx_digest[1]) % 3
    # Ensure distinct position patterns across the 3 variations
    pos_short = [short_pos_choices[p_idx]]
    pos_med = [med_pos_choices[(p_idx + 1) % 3][0]] if len(picks) < 3 else list(med_pos_choices[(p_idx + 1) % 3])
    pos_det = list(det_pos_choices[(p_idx + 2) % 3])

    # Avoid exact same emoji across Short, Medium, and Detailed
    idea_1_emojis = [picks[0]]
    idea_2_emojis = [picks[1], picks[2]] if len(pos_med) == 2 else [picks[1]]
    idea_3_emojis = [picks[3], picks[4]]

    return {
        "ideas": [idea_1_emojis, idea_2_emojis, idea_3_emojis],
        "positions": [pos_short, pos_med, pos_det],
        "draft": [picks[0]] if preference == "single" else [picks[0], picks[1]],
    }


def pick_tasteful_emojis(
    rating: int,
    aspects: List[str],
    preference: str = "light",
    industry_id: Optional[str] = None,
    user_note: str = "",
    seed: int = 0,
) -> str:
    """Selects 1-2 tasteful contextual emojis based on rating, industry, and mentioned aspects."""
    if preference == "none" or rating <= 2:
        return ""
    plan = select_varied_emoji_plan(
        rating=rating,
        aspects=aspects,
        user_note=user_note,
        industry_id=industry_id,
        seed=seed,
        preference=preference,
    )
    selected = plan["draft"]
    return " " + " ".join(selected) if selected else ""

def _clean_business_name(name: str, lang: str) -> str:
    n = (name or "").strip()
    if not n or n in ("default_business", "default", "nasta_ghar", "nasta-ghar", "Nasta Ghar", "NastaGhar"):
        return "Nasta Ghar"
    return n

def generate_candidate_ideas(
    rating: int,
    aspects: List[str],
    user_note: str = "",
    business_name: str = "Nasta Ghar",
    language: str = "english",
    category: Optional[str] = None,
    industry_id: Optional[str] = None,
    effective_topics: Optional[List[str]] = None,
    variation_seed: int = 0,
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
        variation_seed=variation_seed,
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
            "Language & Writing System: Write the complete review in natural, conversational Romanized Gujarati using Latin letters ONLY "
            "(for example: 'Ahi nu coffee ane service banne khub sara hata'). Strictly DO NOT output Gujarati Unicode characters."
        )
    elif lang == "hindi":
        lang_rule = (
            "Language & Writing System: Write the complete review in natural, conversational Romanized Hindi using Latin letters ONLY "
            "(for example: 'Yahan ka coffee aur service dono bahut achhe the'). Strictly DO NOT output Devanagari Unicode characters."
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
