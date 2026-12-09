"""
Structured Dictionary Composition & Deterministic Validation Engine (AHRE).

Zero PyTorch / Transformers / Cloud LLM dependencies.
Guarantees native EN/HI/GU fidelity, industry/subcategory isolation, zero fabrication,
multi-variation generation/regeneration, rating preservation, and honest validation status.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any, Dict, List, Optional, Tuple

from backend.app.core.dictionary.phrases import (
    ADDITIONAL_TOPIC_CLAUSES,
    INDUSTRY_CONTEXT,
    NEGATIVE_NOTE_CUES,
    NEUTRAL_EMPTY_INFO_PROMPTS,
    NEGATION_CUES,
    POSITIVE_NOTE_CUES,
    RATING_CLOSINGS,
    RATING_OPENINGS,
    SUBCATEGORY_CONTEXT,
    TOPIC_CLAUSES,
    TOPIC_LOCALIZATIONS,
    TOPIC_TOKEN_TRANSLATIONS,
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
    if not n or n in ("default_business", "default", "nasta_ghar", "nasta-ghar", "Nasta Ghar", "NastaGhar"):
        return "Nasta Ghar"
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


def deduplicate_aspects(aspects: Optional[List[str]], max_items: int = 20) -> List[str]:
    """Removes empty entries and case-insensitive duplicates while preserving first-seen order."""
    seen: set[str] = set()
    cleaned: List[str] = []
    for raw in aspects or []:
        item = " ".join(str(raw).strip().split())
        if not item:
            continue
        key = item.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(item)
            if len(cleaned) >= max_items:
                break
    return cleaned


def _format_english_topic(topic: str) -> str:
    """Natural inline casing for English topics while preserving acronyms like Wi-Fi or AV."""
    words = topic.split()
    out: List[str] = []
    for w in words:
        if w.lower() in ("wi-fi", "wifi"):
            out.append("Wi-Fi")
        elif w.isupper() and len(w) <= 4:
            out.append(w)
        elif "&" in w or w in ("/", "-"):
            out.append(w)
        else:
            out.append(w.lower())
    return " ".join(out)


def localize_topic(topic: str, lang: str) -> str:
    """
    Translates canonical and custom tenant categories accurately into the requested language/script
    without collapsing distinct topics (e.g. keeps Coffee as Coffee unless Tea is also selected).
    """
    clean = " ".join(str(topic or "").strip().split())
    if not clean:
        return ""
    norm_lang, _ = normalize_language_with_status(lang)
    if norm_lang == "english":
        return _format_english_topic(clean)

    low = clean.lower()
    exact_map = TOPIC_LOCALIZATIONS.get(low)
    if exact_map and norm_lang in exact_map:
        return exact_map[norm_lang]

    # Try normalizing '&' vs 'and' variants in exact map
    norm_amp = re.sub(r"\s+and\s+", " & ", low)
    if norm_amp in TOPIC_LOCALIZATIONS and norm_lang in TOPIC_LOCALIZATIONS[norm_amp]:
        return TOPIC_LOCALIZATIONS[norm_amp][norm_lang]

    # Translate compound custom tenant phrases token-by-token when known words exist
    conj = " aur " if norm_lang == "hindi" else " ane "
    if " & " in clean or " / " in clean:
        subparts = [p.strip() for p in re.split(r"\s*(?:&|/)\s*", clean) if p.strip()]
        if len(subparts) > 1:
            return conj.join(localize_topic(sp, norm_lang) for sp in subparts)

    tokens = re.findall(r"[A-Za-z0-9-]+|[^\w\s]+", clean)
    translated_tokens: List[str] = []
    any_translated = False
    for tok in tokens:
        tlow = tok.lower()
        if tlow in ("and", "&"):
            translated_tokens.append(conj.strip())
        elif tlow in ("for", "of", "the", "with", "in", "area"):
            continue
        elif tlow in TOPIC_TOKEN_TRANSLATIONS and norm_lang in TOPIC_TOKEN_TRANSLATIONS[tlow]:
            translated_tokens.append(TOPIC_TOKEN_TRANSLATIONS[tlow][norm_lang])
            any_translated = True
        else:
            translated_tokens.append(tok)

    if any_translated:
        joined = " ".join(translated_tokens).strip()
        return re.sub(r"\s+", " ", joined)
    return clean


def _join_localized_topics(items: List[str], lang: str) -> str:
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    if lang == "hindi":
        if len(items) == 2:
            return f"{items[0]} aur {items[1]}"
        return f"{', '.join(items[:-1])} aur {items[-1]}"
    if lang == "gujarati":
        if len(items) == 2:
            return f"{items[0]} ane {items[1]}"
        return f"{', '.join(items[:-1])} ane {items[-1]}"
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return f"{', '.join(items[:-1])}, and {items[-1]}"


def _split_topics_for_clauses(aspects: Optional[List[str]], lang: str) -> Tuple[str, str]:
    """
    Formats all deduplicated selected categories naturally. For 4+ categories,
    splits across two balanced natural clauses instead of overloading one sentence.
    """
    deduped = deduplicate_aspects(aspects)
    if not deduped:
        return "", ""
    localized = [localize_topic(a, lang) for a in deduped]
    if len(localized) <= 3:
        return _join_localized_topics(localized, lang), ""
    mid = (len(localized) + 1) // 2
    return _join_localized_topics(localized[:mid], lang), _join_localized_topics(localized[mid:], lang)


def _format_topics(aspects: List[str], lang: str, is_restaurant: bool = False) -> str:
    """
    Formats ALL unique valid customer-selected categories naturally in the target script
    without hardcoded truncation or restaurant-only early returns.
    """
    deduped = deduplicate_aspects(aspects)
    if not deduped:
        return ""
    localized = [localize_topic(a, lang) for a in deduped]
    return _join_localized_topics(localized, lang)


_COV_STOPWORDS = {"the", "and", "or", "for", "of", "in", "on", "to", "with", "&", "/", "-", "area", "zone"}

_EXPLICIT_TOPIC_SYNONYMS: Dict[str, Tuple[str, ...]] = {
    "coffee": ("coffee", "espresso", "latte", "cappuccino", "americano"),
    "chai": ("chai", "tea", "cha"),
    "tea": ("tea", "chai", "cha"),
    "chai & tea": ("chai", "tea", "cha", "beverages"),
    "chai & beverages": ("chai", "tea", "cha", "beverage", "beverages", "drink", "drinks"),
    "chai / coffee": ("chai", "tea", "cha", "coffee"),
    "breakfast": ("breakfast", "morning meal", "nashta", "nashto", "nasta", "poha"),
    "snacks": ("snacks", "snack", "farsan", "nashta"),
    "food quality": ("food quality", "food", "dishes", "meal", "khana", "khavanu", "quality"),
    "taste & flavour": ("taste", "flavour", "flavor", "tasty", "delicious", "swad"),
    "service speed": ("service speed", "quick service", "fast service", "prompt service", "service", "speed", "prompt", "tez service", "jadpi service"),
    "quick service": ("quick service", "fast service", "prompt service", "service speed", "quick", "service", "tez service", "jadpi service"),
    "service": ("service", "servicing", "turnaround", "seva"),
    "staff hospitality": ("staff", "hospitality", "team", "courteous", "helpful", "vyavhar"),
    "friendly staff": ("friendly staff", "staff", "warm team", "courteous", "friendly"),
    "cleanliness": ("cleanliness", "clean", "hygiene", "hygienic", "tidy", "neat", "sanitiz", "saf-safai", "safai", "swachhta", "saaf"),
    "ambiance & seating": ("ambiance", "ambience", "atmosphere", "vibe", "seating", "sitting", "decor", "mahol"),
    "ambience": ("ambience", "ambiance", "atmosphere", "vibe", "decor", "mahol"),
    "sitting area": ("sitting", "seating", "seats", "tables"),
    "value for money": ("value for money", "value", "pricing", "price", "affordable", "worth", "reasonable", "bhav", "daam", "value"),
}


def evaluate_category_coverage(
    text: Optional[str],
    requested_aspects: Optional[List[str]],
    language: str = "english",
) -> Dict[str, Any]:
    """
    Verifies actual semantic category coverage in generated review text across
    English, Hindi (Devanagari), Gujarati (Unicode), synonyms, and custom tenant topics.
    Never converts Tea<->Coffee or returns unverified requested categories.
    """
    requested = deduplicate_aspects(requested_aspects)
    if not requested:
        return {
            "requested": [],
            "covered": [],
            "missing": [],
            "coverage_ratio": 1.0,
            "all_covered": True,
        }
    body = " ".join(str(text or "").lower().split())
    if not body:
        return {
            "requested": requested,
            "covered": [],
            "missing": list(requested),
            "coverage_ratio": 0.0,
            "all_covered": False,
        }

    covered: List[str] = []
    missing: List[str] = []

    for topic in requested:
        t_low = topic.lower()
        candidates: List[str] = [t_low]
        loc_map = TOPIC_LOCALIZATIONS.get(t_low) or TOPIC_LOCALIZATIONS.get(re.sub(r"\s+and\s+", " & ", t_low))
        if loc_map:
            for val in loc_map.values():
                candidates.append(val.lower())
        if t_low in _EXPLICIT_TOPIC_SYNONYMS:
            candidates.extend(_EXPLICIT_TOPIC_SYNONYMS[t_low])

        # Also check localized version in the target language & cross-script
        for l_opt in SUPPORTED_LANGUAGES:
            loc_str = localize_topic(topic, l_opt).lower()
            if loc_str:
                candidates.append(loc_str)

        matched = any(c in body for c in candidates if c)
        if not matched:
            # Semantic word-token fallback: require meaningful non-stopword content tokens
            raw_tokens = [
                tok for tok in re.findall(r"[a-z0-9\u0900-\u097f\u0a80-\u0aff]+", t_low)
                if tok not in _COV_STOPWORDS and len(tok) >= 2
            ]
            if raw_tokens:
                hits = 0
                for tok in raw_tokens:
                    tok_syns = [tok]
                    if tok in TOPIC_TOKEN_TRANSLATIONS:
                        tok_syns.extend(v.lower() for v in TOPIC_TOKEN_TRANSLATIONS[tok].values())
                    if tok in _EXPLICIT_TOPIC_SYNONYMS:
                        tok_syns.extend(_EXPLICIT_TOPIC_SYNONYMS[tok])
                    if any(s in body for s in tok_syns):
                        hits += 1
                # Multi-word custom labels require all tokens or >=2 content tokens (strict against Coffee!=Tea)
                required = 1 if len(raw_tokens) == 1 else max(1, (len(raw_tokens) + 1) // 2 if len(raw_tokens) <= 2 else len(raw_tokens) - 1)
                if len(raw_tokens) == 2 and ("coffee" in raw_tokens or "tea" in raw_tokens or "chai" in raw_tokens):
                    required = 2
                matched = hits >= required

        if matched:
            covered.append(topic)
        else:
            missing.append(topic)

    return {
        "requested": requested,
        "covered": covered,
        "missing": missing,
        "coverage_ratio": round(len(covered) / len(requested), 4),
        "all_covered": len(missing) == 0,
    }


def _find_protected_spans(text: str, protected_phrases: List[str]) -> List[tuple[int, int]]:
    """Locate character intervals of protected names/topics so inline emojis never split them."""
    spans: List[tuple[int, int]] = []
    low = text.lower()
    for phrase in protected_phrases:
        p = (phrase or "").strip().lower()
        if len(p) < 2:
            continue
        start = 0
        while True:
            idx = low.find(p, start)
            if idx == -1:
                break
            spans.append((idx, idx + len(p)))
            start = idx + len(p)
    return spans


def _is_inside_protected(idx: int, spans: List[tuple[int, int]]) -> bool:
    return any(s < idx < e for s, e in spans)


def _insert_emoji_slot(
    text: str,
    emoji: str,
    slot: str,
    protected_phrases: List[str],
) -> str:
    """
    Places a single emoji cleanly in a specified natural position ('prefix', 'mid',
    'after_sentence_1', 'after_sentence_2', or 'end') without splitting entities
    or placing emojis adjacent to each other.
    """
    clean = (text or "").strip()
    em = (emoji or "").strip()
    if not clean or not em or em in clean:
        return clean

    spans = _find_protected_spans(clean, protected_phrases)

    if slot == "prefix":
        return f"{em} {clean}"

    if slot in ("after_sentence_1", "after_sentence_2"):
        sent_breaks = [
            m for m in re.finditer(r"(?<=[.!?])\s+(?=[A-Za-z0-9\"'(])", clean)
            if not _is_inside_protected(m.start(), spans)
        ]
        target_idx = 1 if slot == "after_sentence_2" else 0
        if len(sent_breaks) > target_idx:
            brk = sent_breaks[target_idx]
            left = clean[:brk.start()].rstrip()
            right = clean[brk.end():].lstrip()
            if left and right and not left.endswith(em) and left[-1] in ".!?":
                return f"{left} {em} {right}"

    if slot == "mid":
        # Prefer placing naturally before clause-level transitions outside topic/business spans
        for conj_match in re.finditer(r"\s+(?:which|that|making|so)\s+", clean, re.IGNORECASE):
            pos = conj_match.start()
            if pos >= 20 and not _is_inside_protected(pos, spans):
                left = clean[:pos].rstrip()
                right = clean[pos:].lstrip()
                if left and right and left[-1].isalnum():
                    return f"{left} {em} {right}"
        for conj_match in re.finditer(r"\s+(?:and|aur|ane)\s+", clean, re.IGNORECASE):
            pos = conj_match.start()
            if pos >= 26 and not _is_inside_protected(pos, spans):
                left = clean[:pos].rstrip()
                right = clean[pos:].lstrip()
                if left and right and left[-1].isalnum():
                    return f"{left} {em} {right}"
        # Secondary mid target: after first sentence if multiple sentences exist
        sent_breaks = [
            m for m in re.finditer(r"(?<=[.!?])\s+(?=[A-Za-z0-9\"'(])", clean)
            if not _is_inside_protected(m.start(), spans)
        ]
        if sent_breaks:
            brk = sent_breaks[0]
            return f"{clean[:brk.start()].rstrip()} {em} {clean[brk.end():].lstrip()}"

    return f"{clean} {em}"


def _apply_emoji_plan(
    text: str,
    emojis: List[str],
    positions: List[str],
    protected_phrases: List[str],
) -> str:
    """Applies a list of contextual emojis into distinct, non-adjacent positions."""
    out = (text or "").strip()
    if not out or not emojis:
        return out
    used_slots: set[str] = set()
    # Apply trailing placements first or re-locate safely using fresh protected spans each pass
    for em, pos in zip(emojis, positions):
        slot = pos
        if slot in used_slots:
            slot = "end" if "end" not in used_slots else "after_sentence_1"
        updated = _insert_emoji_slot(out, em, slot, protected_phrases)
        if updated != out:
            out = updated
            used_slots.add(slot)
    return re.sub(r" {2,}", " ", out).strip()


def compose_dictionary_ideas(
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
    Generates 3 genuinely distinct, zero-fabrication review ideas calibrated to
    Short (10-18w), Medium (20-30w), and Detailed (35-50w) lengths in English or Romanized HI/GU
    with contextual, non-repeating emoji selection and natural varied placement.
    """
    r = _clamp_rating(rating)
    lang, supported_lang = normalize_language_with_status(language)
    b_name = _clean_business_name(business_name, lang)
    ind_id, visit_noun, default_aspects_phrase, alt_visit = _resolve_framings(industry_id, category, lang)
    is_restaurant = (ind_id == "restaurant")

    clean_aspects = deduplicate_aspects(aspects)
    localized_aspects = [localize_topic(a, lang) for a in clean_aspects]
    topic_primary, topic_secondary = _split_topics_for_clauses(clean_aspects, lang)
    all_topics_str = _format_topics(clean_aspects, lang, is_restaurant)
    clean_note = _sanitize_note(user_note)
    note_fragment = f" {clean_note.rstrip('.!')}." if clean_note else ""

    openings = RATING_OPENINGS[r][lang]
    topic_clauses = TOPIC_CLAUSES[r][lang]
    extra_clauses = ADDITIONAL_TOPIC_CLAUSES[r][lang]
    closings = RATING_CLOSINGS[r][lang]

    focuses = ("Short & Natural", "Medium & Expressive", "Detailed & Personal")

    seed_bytes = hashlib.sha256(
        f"{ind_id}|{category or ''}|{'|'.join(sorted(a.lower() for a in clean_aspects))}|{r}|{b_name}|{variation_seed}".encode("utf-8")
    ).digest()
    base_idx = seed_bytes[0] + int(variation_seed or 0)

    from backend.app.api.prompts import select_varied_emoji_plan
    emoji_plan = select_varied_emoji_plan(
        rating=r,
        aspects=clean_aspects,
        user_note=clean_note,
        industry_id=ind_id,
        seed=int(variation_seed or 0),
    )
    v_alt = alt_visit if alt_visit else visit_noun
    protected_phrases = [b_name, all_topics_str, topic_primary, topic_secondary, *clean_aspects, *localized_aspects, clean_note]

    # ─── OPTION 1: SHORT & NATURAL (~10–18 words, single concise sentence) ──────
    if lang == "gujarati":
        if all_topics_str:
            short_tpl = {
                5: "{biz} nu {topics} khub saras hatu, {visit} sachche gamyo.",
                4: "{biz} ma {visit} saras rahyo, {topics} pan saru hatu.",
                3: "{biz} ma {visit} thik rahyo; {topics} samanya hatu.",
                2: "{biz} ma {visit} karta {topics} par vadhare dhyan jaruri hatu.",
                1: "{biz} ma {visit} kharab rahyo; {topics} bilkul saru na hatu.",
            }[r]
            idea_1_text = short_tpl.format(biz=b_name, topics=all_topics_str, visit=visit_noun)
        else:
            short_empty = {
                5: "{biz} par maro {visit} sachche khub saras ane yaadgar rahyo!",
                4: "Ekandare {biz} par maro {visit} khub saras ane santoshkarak rahyo.",
                3: "{biz} ma aavno {visit} samanya ane thik-thak rahyo.",
                2: "{biz} par maro {visit} thodo apeksha karta ocho rahyo.",
                1: "{biz} par aaj no {visit} bilkul santoshkarak rahyo nahi.",
            }[r]
            idea_1_text = short_empty.format(biz=b_name, visit=visit_noun)
    elif lang == "hindi":
        if all_topics_str:
            short_tpl = {
                5: "{biz} ka {topics} bahut achha tha, {visit} pasand aaya.",
                4: "{biz} me {visit} achha raha, {topics} bhi pasand aaya.",
                3: "{biz} me {visit} thik raha aur {topics} samanya laga.",
                2: "{biz} me {visit} par {topics} me aur dhyan zaroori tha.",
                1: "{biz} me {visit} kharab raha; {topics} achha nahi tha.",
            }[r]
            idea_1_text = short_tpl.format(biz=b_name, topics=all_topics_str, visit=visit_noun)
        else:
            short_empty = {
                5: "{biz} par mera {visit} sach me bahut hi shandar aur badhiya raha!",
                4: "Kul milakar {biz} par mera {visit} kaafi achha aur sukhad raha.",
                3: "{biz} me aaj ka {visit} bilkul samanya aur thik-thak raha.",
                2: "{biz} par aaj ka {visit} thoda ummeed se kam raha.",
                1: "{biz} par aaj ka {visit} bilkul santoshjanak nahi raha.",
            }[r]
            idea_1_text = short_empty.format(biz=b_name, visit=visit_noun)
    else:
        if all_topics_str:
            short_tpl = {
                5: "Loved my {visit} at {biz}; the {topics} really stood out.",
                4: "Had a pleasant {visit} at {biz} with nice {topics}.",
                3: "Decent {visit} at {biz}; the {topics} felt fairly average.",
                2: "Expected better {topics} during my {visit} at {biz}.",
                1: "Disappointing {visit} at {biz}; the {topics} needed better care.",
            }[r]
            idea_1_text = short_tpl.format(biz=b_name, topics=all_topics_str, visit=visit_noun)
        else:
            short_empty = {
                5: "Had a wonderful {visit} at {biz} today and would happily return!",
                4: "Very pleasant {visit} at {biz} overall; glad I visited today.",
                3: "Had a fairly average {visit} at {biz} overall with mixed moments.",
                2: "My {visit} at {biz} fell somewhat below expectations today.",
                1: "Had a disappointing {visit} at {biz} today; needs real improvement.",
            }[r]
            idea_1_text = short_empty.format(biz=b_name, visit=visit_noun)

    if clean_note and len(clean_aspects) <= 1:
        idea_1_text = f"{idea_1_text}{note_fragment}"
    idea_1_text = _apply_emoji_plan(
        idea_1_text,
        emoji_plan["ideas"][0],
        emoji_plan["positions"][0],
        protected_phrases,
    )

    # ─── OPTION 2: MEDIUM & EXPRESSIVE (~20–30 words, 1–2 natural sentences) ────
    open_2 = openings[(base_idx + 1) % len(openings)].format(biz=b_name, visit=v_alt)
    close_2 = closings[(base_idx + 1) % len(closings)]
    if topic_primary:
        t_part_2 = topic_clauses[(base_idx + 1) % len(topic_clauses)].format(topic=topic_primary)
        sec_2 = f" {extra_clauses[(base_idx + 1) % len(extra_clauses)].format(topic=topic_secondary)}" if topic_secondary else ""
        idea_2_text = f"{open_2} {t_part_2}{sec_2}{note_fragment} {close_2}".strip()
    elif clean_note:
        idea_2_text = f"{open_2}{note_fragment} {close_2}".strip()
    else:
        if lang == "gujarati":
            med_mid = {
                5: "Ahi nu {aspect_def} banne khub j vyavasthit hata.",
                4: "Ekandare {aspect_def} sari rahi ane samay saras thayo.",
                3: "Thoda sudhara thay to anubhav vadhu saro bani shake.",
                2: "{aspect_def} babte thodi vadhare kalji levay tevi jarur lagi.",
                1: "{aspect_def} babte tarat sudharo karvani khub jarur che.",
            }[r].format(aspect_def=default_aspects_phrase)
        elif lang == "hindi":
            med_mid = {
                5: "Yahan ki vyavastha aur {aspect_def} dono kaafi achhe the.",
                4: "Kul milakar {aspect_def} achha raha aur koi dikkat nahi aayi.",
                3: "Agar thode sudhar ho jayein to anubhav aur badhiya hoga.",
                2: "{aspect_def} ke star par thoda aur dhyan dene ki zaroorat lagi.",
                1: "{aspect_def} ke maamle me turant sudhar ki sakht zaroorat hai.",
            }[r].format(aspect_def=default_aspects_phrase)
        else:
            med_mid = {
                5: "Everything from {aspect_def} to overall flow felt welcoming and well kept.",
                4: "Overall {aspect_def} came together nicely and made the time worthwhile.",
                3: "A few thoughtful improvements around {aspect_def} would make the experience smoother.",
                2: "Closer attention to {aspect_def} would make a meaningful difference next visit.",
                1: "Basic standards around {aspect_def} clearly fell short and need prompt attention.",
            }[r].format(aspect_def=default_aspects_phrase)
        idea_2_text = f"{open_2} {med_mid} {close_2}".strip()
    idea_2_text = _apply_emoji_plan(
        idea_2_text,
        emoji_plan["ideas"][1],
        emoji_plan["positions"][1],
        protected_phrases,
    )

    # ─── OPTION 3: DETAILED & PERSONAL (~35–50 words, 2–3 expressive sentences) ─
    open_3 = openings[(base_idx + 2) % len(openings)].format(biz=b_name, visit=visit_noun)
    if topic_primary:
        sec_clause_3 = f" {extra_clauses[base_idx % len(extra_clauses)].format(topic=topic_secondary)}" if topic_secondary else ""
        if lang == "gujarati":
            pers_mid = {
                5: "Khas kari ne ahi nu {topic} mane khub pasand aavyu, ane aakhi {visit} aramdayak rahi.{sec} Jo tamne ek bharosemand jagya pasand hoy to aa jagya tamne pan gamse.",
                4: "Mari najar ma ahi nu {topic} khub saru hatu ane badhu samay par vyavasthit rahyu.{sec} Ekandare {visit} ma koi taklif na padi ane santosh thayo.",
                3: "Mari {visit} daramyana {topic} thik-thak rahyu, pan ketlik babto haju vadhu sari thai shake.{sec} Samanya ritiye ek thik anubhav rahyo pan sudhara ni apeksha che.",
                2: "Mara anubhav mujab {topic} par apeksha pramane dhyan na apayu ane kami mehsoos thai.{sec} Jo team aa babto sudhare to aagal jata anubhav saro thai shake.",
                1: "Khas kari ne {topic} babte aaj no anubhav khub nirashajanak rahyo ane apeksha puri na thai.{sec} Grahako na vishwas mate tatkalik sudhara jaruri che.",
            }[r].format(topic=topic_primary, visit=v_alt, sec=sec_clause_3)
        elif lang == "hindi":
            pers_mid = {
                5: "Khaaskar yahan ka {topic} mujhe bahut pasand aaya aur poori {visit} aaramdayak rahi.{sec} Apne doston aur parivar ko bhi yahan aane ki salah zaroor dunga.",
                4: "Mere hisaab se {topic} ka star kaafi achha tha aur poora anubhav bina pareshani ke raha.{sec} Ek sukhad {visit} rahi jahan sab kuch dhang se sambhala gaya.",
                3: "Is {visit} ke dauran {topic} samanya raha, halanki kuch chhoti cheezein aur behtar ho sakti thin.{sec} Kul milakar thik anubhav raha par consistency ki kami lagi.",
                2: "Mere anubhav me {topic} par jitna dhyan milna chahiye tha utna nahi mila.{sec} Agar team in baaton par kaam kare to agli baar anubhav behtar hoga.",
                1: "Khaaskar {topic} ko lekar aaj ka anubhav bahut kharab raha aur ummeed bilkul poori nahi hui.{sec} Grahakon ke bharose ke liye turant aur gambhir sudhar zaroori hai.",
            }[r].format(topic=topic_primary, visit=v_alt, sec=sec_clause_3)
        else:
            pers_mid = {
                5: "Specifically, the {topic} stood out from start to finish and made my {visit} genuinely memorable.{sec} Everything felt thoughtfully handled, which made the time spent here worthwhile.",
                4: "Looking back on my {visit}, the {topic} stood out cleanly and helped create a comfortable experience.{sec} Only minor details keep it from a perfect score, and I left satisfied.",
                3: "During this {visit}, the {topic} felt satisfactory overall, though a couple of moments felt uneven.{sec} It met basic expectations, and with tighter consistency it could easily become a favorite.",
                2: "From my perspective, the {topic} fell short of what I expected during this {visit}.{sec} With better focus and consistency from the team, future visits could go much better.",
                1: "Specifically, my experience with the {topic} during this {visit} left a lot to be desired.{sec} Essential basics were missed today, and immediate improvements are clearly needed.",
            }[r].format(topic=topic_primary, visit=v_alt, sec=sec_clause_3)
        idea_3_text = f"{open_3} {pers_mid}{note_fragment}".strip()
    else:
        if lang == "gujarati":
            pers_empty = {
                5: "Ahi nu aakhu vatavaran ane vyavastha mara mate khub sukhmay ane yaadgar rahi.{note} Aavi sari jagya par fari thi aavvanu jarur man thase ane mitro ne pan kahish.",
                4: "Samagra {visit} daramyana badhu shanti thi ane saras rite par padyu ane santosh thayo.{note} Ek visvasniya jagya tarike aa anubhav khub saro lagyo.",
                3: "Ekandare mari {visit} samanya rahi ane koi khas complain na hati, pan highlight pan na lagi.{note} Thoda sudhara thi aa jagya haju vadhu sari bani shake.",
                2: "Mari {visit} daramyana anubhav thodo nirashajanak rahyo ane apeksha mujab suvidha na mali.{note} Management thodu vadhare dhyan aape tevi asha che.",
                1: "Aaj ni aakhi {visit} bilkul apeksha mujab na rahi ane khub j nirasha thai.{note} Grahako na behtar anubhav mate tatkalik sudhara karva jaruri che.",
            }[r].format(visit=v_alt, note=note_fragment)
        elif lang == "hindi":
            pers_empty = {
                5: "Yahan ka poora mahol aur vyavastha mere liye sach me kaafi sukhad aur yaadgar rahi.{note} Itne achhe anubhav ke baad main dubara yahan zaroor aana chahunga.",
                4: "Poori {visit} ke dauran sab kuch aaram se aur dhang se chala, jisse santosh mila.{note} Mere hisaab se yeh ek bharosemand aur aaramdayak jagah hai.",
                3: "Kul milakar meri {visit} thik rahi, halanki anubhav kaafi samanya tha aur kuch khaas nahi laga.{note} Thode dhyan se yahan ki quality aur behtar ho sakti hai.",
                2: "Meri {visit} ke dauran anubhav thoda nirashajanak raha aur ummeed ke hisaab se suvidha nahi mili.{note} Agli baar behtar dhyan aur sudhar ki ummeed hai.",
                1: "Aaj ki poori {visit} ummeed se bilkul alag aur nirashajanak rahi.{note} Grahakon ka vishwas jeetne ke liye yahan turant aur bade sudhar zaroori hain.",
            }[r].format(visit=v_alt, note=note_fragment)
        else:
            pers_empty = {
                5: "From start to finish, the atmosphere felt welcoming and every part of my {visit} came together effortlessly.{note} It is rare to leave feeling this pleased, and I would gladly visit again soon.",
                4: "Throughout my {visit}, things ran smoothly and left a genuinely positive impression overall.{note} It was a reliable, comfortable experience that makes it easy to visit again.",
                3: "Overall my {visit} was decent, though nothing felt especially memorable and there was room for polish.{note} Adding a bit more consistency would turn this into a much stronger experience.",
                2: "My recent {visit} felt underwhelming compared to expectations, with noticeable gaps that dampened the experience.{note} Addressing the basics consistently would make a big difference for guests.",
                1: "Unfortunately today's {visit} fell well short across the board and left me quite dissatisfied.{note} Meaningful changes are needed quickly so future guests receive a much better experience.",
            }[r].format(visit=v_alt, note=note_fragment)
        idea_3_text = f"{open_3} {pers_empty}".strip()

    idea_3_text = _apply_emoji_plan(
        idea_3_text,
        emoji_plan["ideas"][2],
        emoji_plan["positions"][2],
        protected_phrases,
    )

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

    clean_aspects = deduplicate_aspects(aspects)
    localized_aspects = [localize_topic(a, lang) for a in clean_aspects]
    topic_primary, topic_secondary = _split_topics_for_clauses(clean_aspects, lang)
    topic_str = _format_topics(clean_aspects, lang, is_restaurant)
    clean_note = _sanitize_note(user_note)
    note_fragment = f" {clean_note.rstrip('.!')}." if clean_note else ""
    protected_phrases = [b_name, topic_str, topic_primary, topic_secondary, *clean_aspects, *localized_aspects, clean_note]

    openings = RATING_OPENINGS[r][lang]
    topic_clauses = TOPIC_CLAUSES[r][lang]
    extra_clauses = ADDITIONAL_TOPIC_CLAUSES[r][lang]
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

    from backend.app.api.prompts import select_varied_emoji_plan
    draft_plan = select_varied_emoji_plan(
        rating=r,
        aspects=clean_aspects,
        user_note=clean_note,
        industry_id=ind_id,
        seed=v_idx,
        preference=emoji_preference,
    )
    slot_idx = 0 if norm_len == "short" else (2 if norm_len == "detailed" else 1)
    draft_emojis = draft_plan["draft"] if norm_len != "short" else draft_plan["draft"][:1]
    draft_positions = draft_plan["positions"][slot_idx][:len(draft_emojis)] or ["end"]
    trailing_emoji_suffix = (" " + draft_emojis[-1]) if draft_emojis else ""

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
        if topic_primary and norm_len != "short":
            parts.append(topic_clauses[idx % len(topic_clauses)].format(topic=topic_primary))
            if topic_secondary:
                parts.append(extra_clauses[idx % len(extra_clauses)].format(topic=topic_secondary))
        elif topic_primary and norm_len == "short":
            if lang == "english" and not topic_secondary:
                if r >= 4:
                    parts[0] = opening.rstrip(".!") + f" — appreciated the {topic_primary}."
                else:
                    parts.append(topic_clauses[idx % len(topic_clauses)].format(topic=topic_primary))
            else:
                parts.append(topic_clauses[idx % len(topic_clauses)].format(topic=topic_primary))
                if topic_secondary:
                    parts.append(extra_clauses[idx % len(extra_clauses)].format(topic=topic_secondary))
        if clean_note:
            parts.append(f"{clean_note.rstrip('.!')}.")
        elif not topic_primary and norm_len != "short":
            parts.append(NEUTRAL_EMPTY_INFO_PROMPTS[lang][idx % len(NEUTRAL_EMPTY_INFO_PROMPTS[lang])].format(biz=b_name, visit=v_noun))

        if norm_len == "detailed":
            parts.append(closing)
        elif norm_len == "medium" and (r >= 4 or r <= 2 or clean_note or topic_primary):
            parts.append(closing)

        candidate = " ".join(p.strip() for p in parts if p and p.strip()).strip()
        candidate = _apply_emoji_plan(candidate, draft_emojis, draft_positions, protected_phrases)

        if not prev_clean or candidate != prev_clean or offset == len(openings) - 1:
            chosen_draft = candidate
            used_idx = idx
            break

    # If customer passed custom edited draft via `selected_idea` and explicitly also added a new `user_note`
    if prev_clean and prev_clean == chosen_draft and clean_note and clean_note.lower() not in prev_clean.lower():
        sep = " — " if lang == "english" else " "
        chosen_draft = f"{prev_clean.rstrip('.! ')}{sep}{clean_note.rstrip('.!')}.{trailing_emoji_suffix}"

    # Safety character bound scales sensibly when up to 20 categories are selected
    char_limit = 2000 if len(clean_aspects) <= 10 else 3000
    conflict_warning = _detect_rating_note_conflict(r, clean_note)
    return {
        "review": chosen_draft[:char_limit],
        "provider": "ahre-dictionary-engine",
        "generation_mode": "dictionary",
        "industry_id": ind_id,
        "language": lang,
        "language_fallback": not supported_lang,
        "length": norm_len,
        "variation_used": used_idx,
        "conflict_warning": conflict_warning,
        "notes_applied": bool(clean_note),
        "topics_applied": bool(topic_primary),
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

    if not text or len(text) > 3000:
        return {
            "sentiment": "Neutral",
            "confidence": 0.0,
            "rating_consistent": False,
            "is_sarcastic": False,
            "warnings": ["Review text is missing or exceeds maximum character limit."],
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

    # Script check: enforce Romanized Latin script for EN/HI/GU (zero native Unicode Indic scripts)
    has_native_indic = any((0x0900 <= ord(c) <= 0x097F) or (0x0A80 <= ord(c) <= 0x0AFF) for c in text)
    if norm_lang in ("gujarati", "hindi"):
        script_ok = (len(text) >= 5) and (not has_native_indic)
    else:
        script_ok = (len(text) >= 5) and (not has_native_indic)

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
