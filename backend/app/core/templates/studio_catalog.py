"""
VAJRA AI — Product A Multi-Industry Dynamic Review UI Studio Catalog.
Provides 15+ business categories and 3 genuinely distinct template directions per category
(Classic/Premium, Minimal/Clean, Modern/Bold) stored as structured configuration.
Adding categories or templates here or in SQLite requires zero per-business code changes.
"""
from copy import deepcopy
from typing import Any, Dict, List, Optional

SUPPORTED_FONT_OPTIONS: List[Dict[str, str]] = [
    {"key": "playfair_display", "label": "Playfair Display (Editorial Serif)", "css": "'Playfair Display', Georgia, 'Noto Serif Gujarati', 'Noto Serif Devanagari', serif"},
    {"key": "cormorant_garamond", "label": "Cormorant Garamond (Luxury Serif)", "css": "'Cormorant Garamond', Georgia, 'Noto Serif Gujarati', 'Noto Serif Devanagari', serif"},
    {"key": "space_grotesk", "label": "Space Grotesk (Modern Geometric)", "css": "'Space Grotesk', 'Plus Jakarta Sans', 'Noto Sans Gujarati', 'Noto Sans Devanagari', sans-serif"},
    {"key": "dm_sans", "label": "DM Sans (Clean Contemporary)", "css": "'DM Sans', 'Inter', 'Noto Sans Gujarati', 'Noto Sans Devanagari', sans-serif"},
    {"key": "inter", "label": "Inter (Crisp UI Sans)", "css": "'Inter', system-ui, 'Noto Sans Gujarati', 'Noto Sans Devanagari', sans-serif"},
    {"key": "nunito", "label": "Nunito (Friendly Rounded)", "css": "'Nunito', 'Nunito Sans', 'Noto Sans Gujarati', 'Noto Sans Devanagari', sans-serif"},
    {"key": "lato", "label": "Lato (Warm Humanist)", "css": "'Lato', system-ui, 'Noto Sans Gujarati', 'Noto Sans Devanagari', sans-serif"},
    {"key": "system_ui", "label": "System Default (Fast Native)", "css": "system-ui, -apple-system, 'Noto Sans Gujarati', 'Noto Sans Devanagari', sans-serif"},
]

SUPPORTED_FONT_KEYS = {f["key"] for f in SUPPORTED_FONT_OPTIONS}

SUPPORTED_BUTTON_STYLES: List[Dict[str, str]] = [
    {"key": "solid", "label": "Solid Fill"},
    {"key": "elevated", "label": "Elevated Shadow"},
    {"key": "outline", "label": "Outlined Border"},
    {"key": "soft", "label": "Soft Tinted"},
]
SUPPORTED_BUTTON_STYLE_KEYS = {b["key"] for b in SUPPORTED_BUTTON_STYLES}

SUPPORTED_BUTTON_SHAPES: List[Dict[str, str]] = [
    {"key": "pill", "label": "Pill (Full Rounded)"},
    {"key": "rounded", "label": "Rounded (10px)"},
    {"key": "sharp", "label": "Sharp (4px)"},
]
SUPPORTED_BUTTON_SHAPE_KEYS = {b["key"] for b in SUPPORTED_BUTTON_SHAPES}

SUPPORTED_HEADER_STYLES: List[Dict[str, str]] = [
    {"key": "centered_crest", "label": "Centered Crest & Logo"},
    {"key": "hero_banner", "label": "Hero Cover Banner"},
    {"key": "left_minimal", "label": "Minimal Left-Aligned"},
    {"key": "split_showcase", "label": "Split Brand Showcase"},
]
SUPPORTED_HEADER_STYLE_KEYS = {h["key"] for h in SUPPORTED_HEADER_STYLES}

SUPPORTED_LAYOUT_VARIANTS: List[Dict[str, str]] = [
    {"key": "editorial_split", "label": "Classic Split Folio"},
    {"key": "minimal_zen", "label": "Minimal Centered Column"},
    {"key": "modern_hero", "label": "Modern Bold Hero Stack"},
]
SUPPORTED_LAYOUT_VARIANT_KEYS = {l["key"] for l in SUPPORTED_LAYOUT_VARIANTS}

SUPPORTED_RATING_STYLES = {"classic_stars", "pill_scale", "emoji_cards", "constellation_stars", "segmented_score"}
SUPPORTED_TOPIC_STYLES = {"outlined_chips", "pill_tags", "grid_tiles", "editorial_rows"}


def _topics(items: List[tuple]) -> List[Dict[str, str]]:
    return [{"label": label, "icon": icon} for label, icon in items]


STUDIO_CATEGORIES: List[Dict[str, Any]] = [
    {
        "id": "cat_restaurant",
        "slug": "restaurant",
        "name": "Restaurant",
        "icon": "🍽️",
        "description": "Fine dining, casual bistros, family restaurants, and culinary kitchens.",
        "canonical_industry_id": "restaurant",
        "touchpoint_noun": "Table / Counter",
        "default_tagline": "Memorable Flavors & Warm Hospitality",
        "note_placeholder": "e.g. Delicious signature dishes and attentive table service!",
        "default_topics": _topics([
            ("Food Quality", "🍽️"), ("Taste & Flavour", "😋"), ("Freshness", "🥗"),
            ("Quick Service", "⚡"), ("Friendly Staff", "😊"), ("Ambience", "🕯️"), ("Value for Money", "💰"),
        ]),
    },
    {
        "id": "cat_cafe",
        "slug": "cafe",
        "name": "Cafe",
        "icon": "☕",
        "description": "Specialty coffee houses, roasteries, bakeries, and tea lounges.",
        "canonical_industry_id": "restaurant",
        "touchpoint_noun": "Table / Brew Bar",
        "default_tagline": "Crafted Coffee, Fresh Bakes & Cozy Vibes",
        "note_placeholder": "e.g. Loved the pour-over coffee, warm pastries, and relaxed seating!",
        "default_topics": _topics([
            ("Coffee & Beverages", "☕"), ("Fresh Bakes & Snacks", "🥐"), ("Cozy Ambience", "🪴"),
            ("Barista Friendliness", "😊"), ("Wi-Fi & Seating", "💻"), ("Cleanliness", "✨"), ("Value for Money", "💰"),
        ]),
    },
    {
        "id": "cat_barber_shop",
        "slug": "barber_shop",
        "name": "Barber Shop",
        "icon": "💈",
        "description": "Classic barbershops, beard lounges, and men's grooming studios.",
        "canonical_industry_id": "salon",
        "touchpoint_noun": "Barber Chair",
        "default_tagline": "Precision Cuts, Hot Towel Shaves & Craft Grooming",
        "note_placeholder": "e.g. Sharp skin fade, clean beard trim, and relaxing hot towel!",
        "default_topics": _topics([
            ("Haircut & Fade Precision", "✂️"), ("Beard & Shave Craft", "🪒"), ("Barber Skill", "💈"),
            ("Hygiene & Tools", "🧼"), ("Wait Time & Booking", "⏱️"), ("Lounge Vibe", "🥃"), ("Value for Money", "💰"),
        ]),
    },
    {
        "id": "cat_gym_fitness",
        "slug": "gym_fitness",
        "name": "Gym & Fitness",
        "icon": "🏋️",
        "description": "Strength clubs, CrossFit boxes, yoga studios, and personal training.",
        "canonical_industry_id": "fitness",
        "touchpoint_noun": "Training Zone",
        "default_tagline": "Train Stronger Every Single Day",
        "note_placeholder": "e.g. Top-notch equipment, motivating coaches, and spotless locker rooms!",
        "default_topics": _topics([
            ("Equipment Quality", "🏋️"), ("Trainer Guidance", "💪"), ("Gym Cleanliness", "✨"),
            ("Locker & Showers", "🚿"), ("Music & Energy", "⚡"), ("Crowd Space", "📐"), ("Membership Value", "🏅"),
        ]),
    },
    {
        "id": "cat_shopping_mall",
        "slug": "shopping_mall",
        "name": "Shopping Center / Mall",
        "icon": "🏬",
        "description": "Shopping malls, lifestyle plazas, and multi-brand retail centers.",
        "canonical_industry_id": "retail",
        "touchpoint_noun": "Atrium / Wing",
        "default_tagline": "Shopping, Dining & Family Entertainment Destination",
        "note_placeholder": "e.g. Great brand mix, easy parking, and clean family facilities!",
        "default_topics": _topics([
            ("Store Variety", "🛍️"), ("Cleanliness & Restrooms", "✨"), ("Parking & Access", "🅿️"),
            ("Food Court & Dining", "🍔"), ("Security & Helpdesk", "🛡️"), ("Family Ambience", "🌟"), ("Navigation & Signage", "🧭"),
        ]),
    },
    {
        "id": "cat_clothing_store",
        "slug": "clothing_store",
        "name": "Clothing Store",
        "icon": "👗",
        "description": "Apparel boutiques, ethnic wear showrooms, fashion labels, and streetwear.",
        "canonical_industry_id": "retail",
        "touchpoint_noun": "Section / Trial Room",
        "default_tagline": "Curated Collections & Effortless Fit",
        "note_placeholder": "e.g. Loved the fabric quality, fresh styles, and helpful stylists!",
        "default_topics": _topics([
            ("Fabric & Quality", "🧵"), ("Style & Collection", "👗"), ("Fit & Trial Rooms", "🪞"),
            ("Staff Styling Help", "😊"), ("Pricing & Offers", "🏷️"), ("Quick Billing", "⚡"), ("Store Presentation", "✨"),
        ]),
    },
    {
        "id": "cat_shoe_store",
        "slug": "shoe_store",
        "name": "Shoe Store",
        "icon": "👟",
        "description": "Footwear showrooms, sneaker boutiques, running gear, and leather craft.",
        "canonical_industry_id": "retail",
        "touchpoint_noun": "Footwear Bay",
        "default_tagline": "Crafted Comfort & Every Step Elevated",
        "note_placeholder": "e.g. Great size availability, comfortable fit, and attentive staff!",
        "default_topics": _topics([
            ("Comfort & Fit", "👟"), ("Design & Brand Range", "✨"), ("Size Availability", "📏"),
            ("Staff Assistance", "😊"), ("Quality & Durability", "🛡️"), ("Fair Pricing", "💰"), ("Checkout Speed", "⚡"),
        ]),
    },
    {
        "id": "cat_dental_care",
        "slug": "dental_care",
        "name": "Dental Care",
        "icon": "🦷",
        "description": "Dental studios, orthodontics, cosmetic dentistry, and family oral care.",
        "canonical_industry_id": "salon",  # Non-restricted active canonical fallback for demo/studio
        "touchpoint_noun": "Dental Suite",
        "default_tagline": "Gentle, Modern & Stress-Free Oral Care",
        "note_placeholder": "e.g. Gentle cleaning, transparent explanation, and spotless clinic!",
        "default_topics": _topics([
            ("Dentist Care & Empathy", "🦷"), ("Painless Treatment", "🕊️"), ("Hygiene & Sterilization", "🛡️"),
            ("Clear Explanation", "💬"), ("Appointment Punctuality", "⏱️"), ("Friendly Staff", "😊"), ("Transparent Billing", "📋"),
        ]),
    },
    {
        "id": "cat_salon_spa",
        "slug": "salon_spa",
        "name": "Salon & Spa",
        "icon": "💆",
        "description": "Hair salons, day spas, skincare studios, nail bars, and bridal glam.",
        "canonical_industry_id": "salon",
        "touchpoint_noun": "Station / Spa Suite",
        "default_tagline": "Relax, Restore & Radiate Confidence",
        "note_placeholder": "e.g. Amazing hair styling, serene spa ambience, and skilled therapist!",
        "default_topics": _topics([
            ("Stylist & Therapist Skill", "✂️"), ("Relaxing Ambience", "🕯️"), ("Hygiene & Cleanliness", "🧼"),
            ("Product Quality", "🧴"), ("On-Time Service", "⏰"), ("Personal Consultation", "💬"), ("Value for Money", "💰"),
        ]),
    },
    {
        "id": "cat_hotel_hospitality",
        "slug": "hotel_hospitality",
        "name": "Hotel & Hospitality",
        "icon": "🏨",
        "description": "Luxury resorts, boutique hotels, business suites, and heritage stays.",
        "canonical_industry_id": "hotel",
        "touchpoint_noun": "Room / Suite",
        "default_tagline": "Refined Comfort & Gracious Stays",
        "note_placeholder": "e.g. Spotless room, swift check-in, and warm hospitality throughout!",
        "default_topics": _topics([
            ("Room Cleanliness", "🛏️"), ("Staff Hospitality", "🛎️"), ("Smooth Check-in", "⚡"),
            ("Bed & Sleep Comfort", "🌙"), ("Breakfast & Dining", "🍳"), ("Amenities & Wi-Fi", "📶"), ("Location & Calm", "🌅"),
        ]),
    },
    {
        "id": "cat_hospital_healthcare",
        "slug": "hospital_healthcare",
        "name": "Hospital & Healthcare",
        "icon": "🏥",
        "description": "Multi-specialty hospitals, outpatient care centers, and diagnostic hubs.",
        "canonical_industry_id": "salon",  # Active non-restricted fallback when studio category enabled
        "touchpoint_noun": "Department / Desk",
        "default_tagline": "Compassionate Care & Clinical Excellence",
        "note_placeholder": "e.g. Caring doctors, supportive nursing team, and well-organized reception!",
        "default_topics": _topics([
            ("Doctor Attentiveness", "🩺"), ("Nursing & Support Care", "🤍"), ("Cleanliness & Hygiene", "🛡️"),
            ("Waiting Time & Triage", "⏱️"), ("Clear Communication", "💬"), ("Modern Facilities", "🏥"), ("Billing Clarity", "📋"),
        ]),
    },
    {
        "id": "cat_automobile_showroom",
        "slug": "automobile_showroom",
        "name": "Automobile Showroom",
        "icon": "🚘",
        "description": "Car dealerships, EV showrooms, two-wheeler lounges, and service bays.",
        "canonical_industry_id": "automotive",
        "touchpoint_noun": "Showroom Bay",
        "default_tagline": "Driven by Precision & Transparent Delivery",
        "note_placeholder": "e.g. Smooth test drive, knowledgeable advisor, and seamless delivery!",
        "default_topics": _topics([
            ("Advisor Knowledge", "🚘"), ("Test Drive Experience", "🏁"), ("Delivery & Handover", "🔑"),
            ("Transparent Pricing", "📋"), ("Showroom Lounge", "✨"), ("Documentation Speed", "⚡"), ("After-Sales Support", "🛠️"),
        ]),
    },
    {
        "id": "cat_coaching_classes",
        "slug": "coaching_classes",
        "name": "Coaching Classes",
        "icon": "🎓",
        "description": "Competitive exam institutes, tuition academies, and skill bootcamps.",
        "canonical_industry_id": "education",
        "touchpoint_noun": "Batch / Classroom",
        "default_tagline": "Clarity, Mentorship & Proven Results",
        "note_placeholder": "e.g. Concept clarity from faculty, great study notes, and doubt support!",
        "default_topics": _topics([
            ("Faculty Teaching", "👩‍🏫"), ("Doubt Solving", "💡"), ("Study Material", "📚"),
            ("Classroom Comfort", "🏫"), ("Test Series & Feedback", "📝"), ("Admin Support", "🤝"), ("Overall Results", "🏆"),
        ]),
    },
    {
        "id": "cat_electronics_store",
        "slug": "electronics_store",
        "name": "Electronics Store",
        "icon": "📱",
        "description": "Smartphone hubs, laptop showrooms, home appliances, and audio stores.",
        "canonical_industry_id": "retail",
        "touchpoint_noun": "Tech Counter",
        "default_tagline": "Authentic Tech & Expert Guidance",
        "note_placeholder": "e.g. Genuine product demo, clear warranty guidance, and fast checkout!",
        "default_topics": _topics([
            ("Product Demos & Stock", "📱"), ("Tech Expert Advice", "🎧"), ("Genuine Pricing & Deals", "🏷️"),
            ("Warranty & Support", "🛡️"), ("Billing & Setup Speed", "⚡"), ("Store Layout", "✨"), ("Exchange Offers", "🔄"),
        ]),
    },
    {
        "id": "cat_grocery_store",
        "slug": "grocery_store",
        "name": "Grocery Store",
        "icon": "🛒",
        "description": "Supermarkets, organic food markets, fresh produce & daily essentials.",
        "canonical_industry_id": "retail",
        "touchpoint_noun": "Aisle / Checkout",
        "default_tagline": "Farm-Fresh Produce & Everyday Essentials",
        "note_placeholder": "e.g. Crisp fresh vegetables, well-stocked aisles, and quick billing!",
        "default_topics": _topics([
            ("Produce Freshness", "🥬"), ("Product Variety & Stock", "🛒"), ("Store Hygiene & Aisles", "✨"),
            ("Fair Pricing & Offers", "💰"), ("Fast Checkout", "⚡"), ("Helpful Staff", "😊"), ("Packing & Convenience", "📦"),
        ]),
    },
]

_CAT_BY_SLUG = {c["slug"]: c for c in STUDIO_CATEGORIES}


def _make_template(
    *,
    template_id: str,
    category_slug: str,
    name: str,
    direction: str,  # 'classic' | 'minimal' | 'modern'
    description: str,
    layout_variant: str,
    header_style: str,
    rating_style: str,
    topic_style: str,
    button_style: str,
    button_shape: str,
    card_density: str,
    image_placement: str,
    primary_color: str,
    secondary_color: str,
    background_color: str,
    card_surface_color: str,
    text_color: str,
    button_color: str,
    border_color: str,
    heading_font_key: str,
    body_font_key: str,
    motif: str,
    badge_text: str,
    tagline_override: Optional[str] = None,
) -> Dict[str, Any]:
    cat = _CAT_BY_SLUG[category_slug]
    direction_labels = {
        "classic": "Premium / Classic",
        "minimal": "Minimal / Clean",
        "modern": "Modern / Bold",
    }
    return {
        "id": template_id,
        "slug": template_id,
        "category_slug": category_slug,
        "category_name": cat["name"],
        "category_icon": cat["icon"],
        "name": name,
        "design_direction": direction,
        "design_direction_label": direction_labels[direction],
        "description": description,
        "version": "1.0.0",
        "config": {
            "schema_version": "2.0",
            "template_id": template_id,
            "category_slug": category_slug,
            "design_direction": direction,
            "branding": {
                "tagline": tagline_override or cat["default_tagline"],
                "logo_url": "",
                "cover_image_url": "",
                "cover_position": "50% 50%",
                "cover_zoom": 1.0,
                "cover_height": "standard",
                "show_logo": True,
                "show_cover_image": True,
                "badge_text": badge_text,
            },
            "theme": {
                "variant": template_id,
                "primary_color": primary_color,
                "primary_accent": primary_color,
                "secondary_color": secondary_color,
                "secondary_accent": secondary_color,
                "background_color": background_color,
                "card_surface_color": card_surface_color,
                "text_color": text_color,
                "button_color": button_color,
                "border_color": border_color,
                "heading_font_key": heading_font_key,
                "body_font_key": body_font_key,
                "gujarati_font_key": "noto_serif_gujarati" if heading_font_key in ("playfair_display", "cormorant_garamond") else "noto_sans_gujarati",
                "hindi_font_key": "noto_serif_devanagari" if heading_font_key in ("playfair_display", "cormorant_garamond") else "noto_sans_devanagari",
            },
            "layout": {
                "layout_variant": layout_variant,
                "header_style": header_style,
                "rating_style": rating_style,
                "topic_style": topic_style,
                "button_style": button_style,
                "button_shape": button_shape,
                "card_density": card_density,
                "image_placement": image_placement,
                # Legacy schema alignment keys
                "header_variant": "centered_crest" if header_style == "centered_crest" else ("left_aligned_tech" if header_style == "left_minimal" else "illustrated_banner"),
                "rating_variant": "classic_stars",
                "topic_selector_variant": "outlined_chips",
                "review_suggestion_card_variant": "framed_parchment",
                "review_editor_variant": "editorial_salon",
                "button_variant": "emerald_pill",
                "spacing_preset": "editorial" if card_density == "spacious" else ("compact" if card_density == "compact" else "normal"),
                "border_radius_preset": "full" if button_shape == "pill" else ("none" if button_shape == "sharp" else "md"),
                "layout_density": card_density,
            },
            "industry_visual": {
                "motif": motif,
                "icon": cat["icon"],
                "touchpoint_noun": cat["touchpoint_noun"],
            },
            "components": [
                "business_header", "rating_selector", "topic_selector",
                "personal_note", "ai_suggestions", "review_editor",
                "google_handoff", "private_feedback",
            ],
            "topics": deepcopy(cat["default_topics"]),
            "rating_labels": {
                "5": {"text": "Loved it!", "emoji": "🤩"},
                "4": {"text": "Really good", "emoji": "😊"},
                "3": {"text": "It was okay", "emoji": "🙂"},
                "2": {"text": "Disappointed", "emoji": "😕"},
                "1": {"text": "Not good", "emoji": "😞"},
            },
            "experience_labels": {
                "whatStoodOut": "What stood out?",
                "pickMatched": "Pick anything that matched your experience",
                "notePlaceholder": cat["note_placeholder"],
            },
        },
    }


STUDIO_TEMPLATES: List[Dict[str, Any]] = [
    # 1. RESTAURANT (Three Distinct Reference-Aligned Restaurant Mobile Templates)
    _make_template(
        template_id="restaurant_classic_bistro", category_slug="restaurant",
        name="Premium Dining", direction="classic",
        description="Full-screen dark espresso atmosphere with seamless photography fade, warm orange-gold stars, and elevated pill CTA.",
        layout_variant="editorial_split", header_style="hero_banner", rating_style="classic_stars",
        topic_style="outlined_chips", button_style="elevated", button_shape="pill",
        card_density="spacious", image_placement="top_hero_banner",
        primary_color="#EA580C", secondary_color="#F59E0B", background_color="#0D0704",
        card_surface_color="#18100B", text_color="#FFF7ED", button_color="#EA580C",
        border_color="#3D2616", heading_font_key="playfair_display", body_font_key="lato",
        motif="culinary_crest", badge_text="Restaurant",
    ),
    _make_template(
        template_id="restaurant_minimal_table", category_slug="restaurant",
        name="Traditional", direction="minimal",
        description="Warm ivory canvas with top heritage branding, centered food showcase photography, and warm terracotta-brown controls.",
        layout_variant="minimal_zen", header_style="centered_crest", rating_style="classic_stars",
        topic_style="pill_tags", button_style="solid", button_shape="pill",
        card_density="normal", image_placement="crest_avatar",
        primary_color="#9A3412", secondary_color="#D97706", background_color="#FBF3E4",
        card_surface_color="#FFFBF2", text_color="#2A180D", button_color="#8C3D19",
        border_color="#E5D0B1", heading_font_key="cormorant_garamond", body_font_key="dm_sans",
        motif="culinary_minimal", badge_text="Traditional Taste",
    ),
    _make_template(
        template_id="restaurant_modern_urban", category_slug="restaurant",
        name="Modern & Bold", direction="modern",
        description="Deep obsidian interior canvas with vertical gold framing, glowing amber stars, and high-contrast champagne CTA.",
        layout_variant="modern_hero", header_style="hero_banner", rating_style="classic_stars",
        topic_style="grid_tiles", button_style="solid", button_shape="pill",
        card_density="normal", image_placement="top_hero_banner",
        primary_color="#D4AF37", secondary_color="#F59E0B", background_color="#07080B",
        card_surface_color="#111319", text_color="#F8FAFC", button_color="#F4E2C1",
        border_color="#2E2618", heading_font_key="playfair_display", body_font_key="space_grotesk",
        motif="culinary_modern", badge_text="Fine Dining",
    ),

    # 2. CAFE
    _make_template(
        template_id="cafe_classic_roastery", category_slug="cafe",
        name="Heritage Coffee Roastery", direction="classic",
        description="Warm espresso & oat crema split-card aesthetic with refined serif menu typography.",
        layout_variant="editorial_split", header_style="split_showcase", rating_style="classic_stars",
        topic_style="editorial_rows", button_style="solid", button_shape="rounded",
        card_density="spacious", image_placement="split_side_cover",
        primary_color="#5C2D16", secondary_color="#C68B59", background_color="#F7F1E8",
        card_surface_color="#FFFDF9", text_color="#2C1A12", button_color="#5C2D16",
        border_color="#E6D7C3", heading_font_key="cormorant_garamond", body_font_key="dm_sans",
        motif="coffee_roastery", badge_text="Artisan Roastery",
    ),
    _make_template(
        template_id="cafe_minimal_pour", category_slug="cafe",
        name="Minimal Pour-Over Bar", direction="minimal",
        description="Light oat-milk minimalist column focused on calm readability and effortless tapping.",
        layout_variant="minimal_zen", header_style="left_minimal", rating_style="pill_scale",
        topic_style="pill_tags", button_style="soft", button_shape="pill",
        card_density="normal", image_placement="crest_avatar",
        primary_color="#3F6212", secondary_color="#A16207", background_color="#FCFBF7",
        card_surface_color="#FFFFFF", text_color="#292524", button_color="#292524",
        border_color="#E7E5E4", heading_font_key="inter", body_font_key="inter",
        motif="coffee_pour", badge_text="Brew Bar",
    ),
    _make_template(
        template_id="cafe_modern_bakery", category_slug="cafe",
        name="Sunny Bakery & Cafe", direction="modern",
        description="Bright hero showcase with expressive emoji star cards, rounded stickers, and warm apricot CTA.",
        layout_variant="modern_hero", header_style="hero_banner", rating_style="emoji_cards",
        topic_style="grid_tiles", button_style="elevated", button_shape="pill",
        card_density="normal", image_placement="top_hero_banner",
        primary_color="#EA580C", secondary_color="#F59E0B", background_color="#FFFBF2",
        card_surface_color="#FFFFFF", text_color="#2D2118", button_color="#EA580C",
        border_color="#FED7AA", heading_font_key="nunito", body_font_key="nunito",
        motif="cafe_bakery", badge_text="Freshly Brewed",
    ),

    # 3. BARBER SHOP
    _make_template(
        template_id="barber_classic_gentleman", category_slug="barber_shop",
        name="Gentleman's Classic Lounge", direction="classic",
        description="Traditional barbershop heritage crest with deep mahogany, vintage parchment, and gold trim.",
        layout_variant="editorial_split", header_style="centered_crest", rating_style="classic_stars",
        topic_style="editorial_rows", button_style="solid", button_shape="sharp",
        card_density="spacious", image_placement="crest_avatar",
        primary_color="#451A03", secondary_color="#B45309", background_color="#F5F2EB",
        card_surface_color="#FFFFFF", text_color="#1C1917", button_color="#451A03",
        border_color="#D6CEC0", heading_font_key="playfair_display", body_font_key="lato",
        motif="barber_heritage", badge_text="Master Barber",
    ),
    _make_template(
        template_id="barber_minimal_clipper", category_slug="barber_shop",
        name="Crisp Grooming Studio", direction="minimal",
        description="Monochrome slate minimal layout with crisp lines, geometric stars, and sharp rectangular pills.",
        layout_variant="minimal_zen", header_style="left_minimal", rating_style="constellation_stars",
        topic_style="outlined_chips", button_style="outline", button_shape="sharp",
        card_density="compact", image_placement="inline_header_strip",
        primary_color="#0F172A", secondary_color="#475569", background_color="#F8FAFC",
        card_surface_color="#FFFFFF", text_color="#0F172A", button_color="#0F172A",
        border_color="#CBD5E1", heading_font_key="space_grotesk", body_font_key="inter",
        motif="barber_minimal", badge_text="Precision Cuts",
    ),
    _make_template(
        template_id="barber_modern_blade", category_slug="barber_shop",
        name="Carbon & Bourbon Blade", direction="modern",
        description="Matte carbon dark theme with bourbon amber accents, bold hero banner, and segmented score bar.",
        layout_variant="modern_hero", header_style="hero_banner", rating_style="segmented_score",
        topic_style="grid_tiles", button_style="elevated", button_shape="sharp",
        card_density="normal", image_placement="top_hero_banner",
        primary_color="#D97706", secondary_color="#9CA3AF", background_color="#121212",
        card_surface_color="#1E1E1E", text_color="#F5F5F5", button_color="#D97706",
        border_color="#383838", heading_font_key="space_grotesk", body_font_key="dm_sans",
        motif="barber_blade", badge_text="Grooming Lounge",
    ),

    # 4. GYM & FITNESS
    _make_template(
        template_id="gym_classic_athletic", category_slug="gym_fitness",
        name="Prestige Athletic Club", direction="classic",
        description="Classic athletic club split showcase in deep navy, sandstone, and championship bronze.",
        layout_variant="editorial_split", header_style="split_showcase", rating_style="classic_stars",
        topic_style="editorial_rows", button_style="solid", button_shape="rounded",
        card_density="spacious", image_placement="split_side_cover",
        primary_color="#1E3A8A", secondary_color="#B45309", background_color="#F3F4F6",
        card_surface_color="#FFFFFF", text_color="#111827", button_color="#1E3A8A",
        border_color="#D1D5DB", heading_font_key="playfair_display", body_font_key="dm_sans",
        motif="fitness_club", badge_text="Athletic Club",
    ),
    _make_template(
        template_id="gym_minimal_zen", category_slug="gym_fitness",
        name="Mindful Movement Studio", direction="minimal",
        description="Serene eucalyptus & sage centered layout tailored for yoga, pilates, and wellness studios.",
        layout_variant="minimal_zen", header_style="centered_crest", rating_style="pill_scale",
        topic_style="pill_tags", button_style="soft", button_shape="pill",
        card_density="spacious", image_placement="crest_avatar",
        primary_color="#15803D", secondary_color="#65A30D", background_color="#F2F7F4",
        card_surface_color="#FFFFFF", text_color="#14532D", button_color="#15803D",
        border_color="#D1E4D7", heading_font_key="dm_sans", body_font_key="inter",
        motif="fitness_zen", badge_text="Movement & Balance",
    ),
    _make_template(
        template_id="gym_modern_forge", category_slug="gym_fitness",
        name="Iron Forge High-Voltage", direction="modern",
        description="High-intensity dark charcoal hero layout with electric volt-lime accents and numeric intensity scale.",
        layout_variant="modern_hero", header_style="hero_banner", rating_style="segmented_score",
        topic_style="grid_tiles", button_style="solid", button_shape="sharp",
        card_density="compact", image_placement="top_hero_banner",
        primary_color="#84CC16", secondary_color="#22D3EE", background_color="#09090B",
        card_surface_color="#18181B", text_color="#FAFAFA", button_color="#84CC16",
        border_color="#27272A", heading_font_key="space_grotesk", body_font_key="inter",
        motif="fitness_iron", badge_text="Strength & Conditioning",
    ),

    # 5. SHOPPING CENTER / MALL
    _make_template(
        template_id="mall_classic_atrium", category_slug="shopping_mall",
        name="Grand Atrium Concierge", direction="classic",
        description="Luxury galleria split card with marble cream canvas, royal plum, and gold accents.",
        layout_variant="editorial_split", header_style="centered_crest", rating_style="constellation_stars",
        topic_style="outlined_chips", button_style="elevated", button_shape="pill",
        card_density="spacious", image_placement="crest_avatar",
        primary_color="#581C87", secondary_color="#D97706", background_color="#FAF8F5",
        card_surface_color="#FFFFFF", text_color="#1F2937", button_color="#581C87",
        border_color="#E9D5FF", heading_font_key="cormorant_garamond", body_font_key="lato",
        motif="mall_atrium", badge_text="Visitor Concierge",
    ),
    _make_template(
        template_id="mall_minimal_wayfinder", category_slug="shopping_mall",
        name="Clean Plaza Wayfinder", direction="minimal",
        description="Bright architectural directory style with ultra-clear typography and quick pill tags.",
        layout_variant="minimal_zen", header_style="left_minimal", rating_style="pill_scale",
        topic_style="pill_tags", button_style="solid", button_shape="rounded",
        card_density="normal", image_placement="inline_header_strip",
        primary_color="#1D4ED8", secondary_color="#64748B", background_color="#F8FAFC",
        card_surface_color="#FFFFFF", text_color="#0F172A", button_color="#1D4ED8",
        border_color="#E2E8F0", heading_font_key="inter", body_font_key="dm_sans",
        motif="mall_wayfinder", badge_text="Shopping Plaza",
    ),
    _make_template(
        template_id="mall_modern_metro", category_slug="shopping_mall",
        name="Metro Flagship Promenade", direction="modern",
        description="Vibrant dark-mode hero cover showcase with coral rose CTA and tiled highlights.",
        layout_variant="modern_hero", header_style="hero_banner", rating_style="emoji_cards",
        topic_style="grid_tiles", button_style="elevated", button_shape="pill",
        card_density="normal", image_placement="top_hero_banner",
        primary_color="#F43F5E", secondary_color="#F59E0B", background_color="#0F172A",
        card_surface_color="#1E293B", text_color="#F8FAFC", button_color="#F43F5E",
        border_color="#334155", heading_font_key="space_grotesk", body_font_key="inter",
        motif="mall_metro", badge_text="Lifestyle Hub",
    ),

    # 6. CLOTHING STORE
    _make_template(
        template_id="clothing_classic_atelier", category_slug="clothing_store",
        name="Haute Couture Atelier", direction="classic",
        description="Editorial fashion lookbook layout with silk ivory surfaces, onyx typography, and rose gold trim.",
        layout_variant="editorial_split", header_style="split_showcase", rating_style="constellation_stars",
        topic_style="editorial_rows", button_style="outline", button_shape="sharp",
        card_density="spacious", image_placement="split_side_cover",
        primary_color="#27272A", secondary_color="#B76E79", background_color="#FAF6F0",
        card_surface_color="#FFFFFF", text_color="#18181B", button_color="#27272A",
        border_color="#E5DDD5", heading_font_key="cormorant_garamond", body_font_key="dm_sans",
        motif="clothing_atelier", badge_text="Atelier Collection",
    ),
    _make_template(
        template_id="clothing_minimal_capsule", category_slug="clothing_store",
        name="Scandinavian Capsule Edit", direction="minimal",
        description="High-whitespace monochrome boutique layout focusing on fabric craft and clean ratings.",
        layout_variant="minimal_zen", header_style="centered_crest", rating_style="pill_scale",
        topic_style="outlined_chips", button_style="solid", button_shape="sharp",
        card_density="spacious", image_placement="crest_avatar",
        primary_color="#111827", secondary_color="#6B7280", background_color="#F9FAFB",
        card_surface_color="#FFFFFF", text_color="#111827", button_color="#111827",
        border_color="#E5E7EB", heading_font_key="dm_sans", body_font_key="inter",
        motif="clothing_capsule", badge_text="Curated Apparel",
    ),
    _make_template(
        template_id="clothing_modern_streetwear", category_slug="clothing_store",
        name="Streetwear Seasonal Drop", direction="modern",
        description="Bold streetwear hero banner in matte charcoal, electric violet, and segmented drop scale.",
        layout_variant="modern_hero", header_style="hero_banner", rating_style="segmented_score",
        topic_style="grid_tiles", button_style="solid", button_shape="sharp",
        card_density="compact", image_placement="top_hero_banner",
        primary_color="#8B5CF6", secondary_color="#34D399", background_color="#111113",
        card_surface_color="#1C1C21", text_color="#FAFAFA", button_color="#8B5CF6",
        border_color="#2E2E36", heading_font_key="space_grotesk", body_font_key="inter",
        motif="clothing_drop", badge_text="Limited Edition",
    ),

    # 7. SHOE STORE
    _make_template(
        template_id="shoe_classic_cobbler", category_slug="shoe_store",
        name="Bespoke Footwear Craft", direction="classic",
        description="Warm heritage leather palette in saddle brown & tan suede with classic serif craftsmanship.",
        layout_variant="editorial_split", header_style="centered_crest", rating_style="classic_stars",
        topic_style="editorial_rows", button_style="solid", button_shape="rounded",
        card_density="spacious", image_placement="crest_avatar",
        primary_color="#78350F", secondary_color="#14532D", background_color="#FBF8F3",
        card_surface_color="#FFFFFF", text_color="#292524", button_color="#78350F",
        border_color="#E7D9C6", heading_font_key="playfair_display", body_font_key="lato",
        motif="shoe_craft", badge_text="Heritage Footwear",
    ),
    _make_template(
        template_id="shoe_minimal_gallery", category_slug="shoe_store",
        name="Minimalist Sneaker Gallery", direction="minimal",
        description="Crisp gallery wall presentation with crimson accent, clean alignment, and pill selectors.",
        layout_variant="minimal_zen", header_style="left_minimal", rating_style="constellation_stars",
        topic_style="pill_tags", button_style="outline", button_shape="pill",
        card_density="normal", image_placement="inline_header_strip",
        primary_color="#DC2626", secondary_color="#475569", background_color="#F8FAFC",
        card_surface_color="#FFFFFF", text_color="#0F172A", button_color="#0F172A",
        border_color="#E2E8F0", heading_font_key="inter", body_font_key="dm_sans",
        motif="shoe_gallery", badge_text="Footwear Gallery",
    ),
    _make_template(
        template_id="shoe_modern_vault", category_slug="shoe_store",
        name="Velocity Runner Vault", direction="modern",
        description="Dynamic asphalt-dark sneaker vault with hyper-orange CTA and bold velocity tile cards.",
        layout_variant="modern_hero", header_style="hero_banner", rating_style="segmented_score",
        topic_style="grid_tiles", button_style="elevated", button_shape="sharp",
        card_density="compact", image_placement="top_hero_banner",
        primary_color="#F97316", secondary_color="#38BDF8", background_color="#0B0F19",
        card_surface_color="#151C2C", text_color="#F8FAFC", button_color="#F97316",
        border_color="#273248", heading_font_key="space_grotesk", body_font_key="inter",
        motif="shoe_vault", badge_text="Performance Vault",
    ),

    # 8. DENTAL CARE
    _make_template(
        template_id="dental_classic_family", category_slug="dental_care",
        name="Gentle Family Dental", direction="classic",
        description="Warm reassuring seafoam-mint split layout designed to put patients immediately at ease.",
        layout_variant="editorial_split", header_style="centered_crest", rating_style="classic_stars",
        topic_style="outlined_chips", button_style="elevated", button_shape="pill",
        card_density="spacious", image_placement="crest_avatar",
        primary_color="#0F766E", secondary_color="#14B8A6", background_color="#F0FDFA",
        card_surface_color="#FFFFFF", text_color="#134E4A", button_color="#0D9488",
        border_color="#99F6E4", heading_font_key="playfair_display", body_font_key="dm_sans",
        motif="dental_gentle", badge_text="Gentle Oral Care",
    ),
    _make_template(
        template_id="dental_minimal_pure", category_slug="dental_care",
        name="Pure Clinical Orthodontics", direction="minimal",
        description="Spotless ice-white single-column clinic card with high-legibility clinical blue controls.",
        layout_variant="minimal_zen", header_style="left_minimal", rating_style="pill_scale",
        topic_style="pill_tags", button_style="solid", button_shape="rounded",
        card_density="normal", image_placement="inline_header_strip",
        primary_color="#0369A1", secondary_color="#0D9488", background_color="#F8FAFC",
        card_surface_color="#FFFFFF", text_color="#0F172A", button_color="#0369A1",
        border_color="#BAE6FD", heading_font_key="inter", body_font_key="inter",
        motif="dental_pure", badge_text="Dental Studio",
    ),
    _make_template(
        template_id="dental_modern_smile", category_slug="dental_care",
        name="Bright Smile Studio", direction="modern",
        description="Friendly soft-sky hero showcase with rounded emoji rating cards and gentle indigo accents.",
        layout_variant="modern_hero", header_style="split_showcase", rating_style="emoji_cards",
        topic_style="grid_tiles", button_style="elevated", button_shape="pill",
        card_density="normal", image_placement="split_side_cover",
        primary_color="#0891B2", secondary_color="#4F46E5", background_color="#EFF6FF",
        card_surface_color="#FFFFFF", text_color="#1E293B", button_color="#0891B2",
        border_color="#BFDBFE", heading_font_key="nunito", body_font_key="nunito",
        motif="dental_smile", badge_text="Cosmetic Dentistry",
    ),

    # 9. SALON & SPA
    _make_template(
        template_id="salon_classic_sanctuary", category_slug="salon_spa",
        name="Botanical Spa Sanctuary", direction="classic",
        description="Organic warm sand & deep botanical olive split layout for serene wellness spas.",
        layout_variant="editorial_split", header_style="centered_crest", rating_style="constellation_stars",
        topic_style="editorial_rows", button_style="soft", button_shape="pill",
        card_density="spacious", image_placement="crest_avatar",
        primary_color="#3F6212", secondary_color="#CA8A04", background_color="#FAF5EF",
        card_surface_color="#FFFFFF", text_color="#292524", button_color="#3F6212",
        border_color="#E5DEC9", heading_font_key="cormorant_garamond", body_font_key="lato",
        motif="salon_botanical", badge_text="Wellness Sanctuary",
    ),
    _make_template(
        template_id="salon_minimal_glow", category_slug="salon_spa",
        name="Pure Aesthetic Minimal", direction="minimal",
        description="Soft blush pearl minimalist card with sleek plum typography and refined pill tags.",
        layout_variant="minimal_zen", header_style="left_minimal", rating_style="pill_scale",
        topic_style="pill_tags", button_style="outline", button_shape="pill",
        card_density="normal", image_placement="crest_avatar",
        primary_color="#6B21A8", secondary_color="#DB2777", background_color="#FDF7F8",
        card_surface_color="#FFFFFF", text_color="#3B0764", button_color="#6B21A8",
        border_color="#FBCFE8", heading_font_key="dm_sans", body_font_key="inter",
        motif="salon_aesthetic", badge_text="Aesthetic Studio",
    ),
    _make_template(
        template_id="salon_modern_glam", category_slug="salon_spa",
        name="Editorial Glam Lounge", direction="modern",
        description="Velvet plum hero showcase with radiant rose-gold CTA, emoji cards, and bold grid highlights.",
        layout_variant="modern_hero", header_style="hero_banner", rating_style="emoji_cards",
        topic_style="grid_tiles", button_style="elevated", button_shape="pill",
        card_density="normal", image_placement="top_hero_banner",
        primary_color="#F472B6", secondary_color="#FBBF24", background_color="#1A0E22",
        card_surface_color="#281634", text_color="#FDF2F8", button_color="#EC4899",
        border_color="#4C1D95", heading_font_key="space_grotesk", body_font_key="dm_sans",
        motif="salon_glam", badge_text="Hair & Beauty",
    ),

    # 10. HOTEL & HOSPITALITY
    _make_template(
        template_id="hotel_classic_heritage", category_slug="hotel_hospitality",
        name="Heritage Palace & Resort", direction="classic",
        description="Regal ivory & royal indigo hospitality folio with timeless serif elegance and brass detailing.",
        layout_variant="editorial_split", header_style="centered_crest", rating_style="constellation_stars",
        topic_style="editorial_rows", button_style="elevated", button_shape="rounded",
        card_density="spacious", image_placement="crest_avatar",
        primary_color="#1E3A8A", secondary_color="#D4AF37", background_color="#F9F6F0",
        card_surface_color="#FFFFFF", text_color="#1E293B", button_color="#1E3A8A",
        border_color="#E5DEC9", heading_font_key="cormorant_garamond", body_font_key="lato",
        motif="hotel_palace", badge_text="Guest Concierge",
    ),
    _make_template(
        template_id="hotel_minimal_boutique", category_slug="hotel_hospitality",
        name="Zen Boutique Retreat", direction="minimal",
        description="Calm warm-stone single-column stay card crafted for boutique hotels and peaceful eco-stays.",
        layout_variant="minimal_zen", header_style="left_minimal", rating_style="pill_scale",
        topic_style="pill_tags", button_style="solid", button_shape="rounded",
        card_density="spacious", image_placement="inline_header_strip",
        primary_color="#44403C", secondary_color="#15803D", background_color="#F5F5F4",
        card_surface_color="#FFFFFF", text_color="#1C1917", button_color="#44403C",
        border_color="#D6D3D1", heading_font_key="dm_sans", body_font_key="inter",
        motif="hotel_boutique", badge_text="Boutique Stay",
    ),
    _make_template(
        template_id="hotel_modern_skyline", category_slug="hotel_hospitality",
        name="Skyline Executive Suite", direction="modern",
        description="Midnight navy hero cover layout with crisp sky-cyan accents and executive segmented ratings.",
        layout_variant="modern_hero", header_style="hero_banner", rating_style="segmented_score",
        topic_style="grid_tiles", button_style="solid", button_shape="rounded",
        card_density="normal", image_placement="top_hero_banner",
        primary_color="#38BDF8", secondary_color="#818CF8", background_color="#0B132B",
        card_surface_color="#132144", text_color="#F8FAFC", button_color="#0284C7",
        border_color="#1E3A8A", heading_font_key="space_grotesk", body_font_key="inter",
        motif="hotel_skyline", badge_text="Executive Suite",
    ),

    # 11. HOSPITAL & HEALTHCARE
    _make_template(
        template_id="hospital_classic_trust", category_slug="hospital_healthcare",
        name="Trusted Care Medical Center", direction="classic",
        description="Reassuring medical navy & soft azure split layout built for clarity, dignity, and ease.",
        layout_variant="editorial_split", header_style="centered_crest", rating_style="classic_stars",
        topic_style="outlined_chips", button_style="solid", button_shape="rounded",
        card_density="spacious", image_placement="crest_avatar",
        primary_color="#0C4A6E", secondary_color="#059669", background_color="#F0F9FF",
        card_surface_color="#FFFFFF", text_color="#0F172A", button_color="#0C4A6E",
        border_color="#BAE6FD", heading_font_key="playfair_display", body_font_key="inter",
        motif="hospital_trust", badge_text="Patient Experience",
    ),
    _make_template(
        template_id="hospital_minimal_clinic", category_slug="hospital_healthcare",
        name="Calm Clinical Care", direction="minimal",
        description="Ultra-clean accessible white mist column with calming teal accents and simple rating pills.",
        layout_variant="minimal_zen", header_style="left_minimal", rating_style="pill_scale",
        topic_style="pill_tags", button_style="soft", button_shape="pill",
        card_density="normal", image_placement="inline_header_strip",
        primary_color="#0D9488", secondary_color="#0284C7", background_color="#F8FAFC",
        card_surface_color="#FFFFFF", text_color="#0F172A", button_color="#0D9488",
        border_color="#CBD5E1", heading_font_key="inter", body_font_key="dm_sans",
        motif="hospital_calm", badge_text="Care Feedback",
    ),
    _make_template(
        template_id="hospital_modern_medcenter", category_slug="hospital_healthcare",
        name="Modern Multi-Specialty Hub", direction="modern",
        description="High-contrast dark clinical slate showcase with bright medical cyan and emerald feedback blocks.",
        layout_variant="modern_hero", header_style="split_showcase", rating_style="segmented_score",
        topic_style="grid_tiles", button_style="elevated", button_shape="rounded",
        card_density="normal", image_placement="split_side_cover",
        primary_color="#0EA5E9", secondary_color="#10B981", background_color="#091422",
        card_surface_color="#102035", text_color="#F8FAFC", button_color="#0EA5E9",
        border_color="#1E3A5F", heading_font_key="space_grotesk", body_font_key="inter",
        motif="hospital_hub", badge_text="Multi-Specialty Care",
    ),

    # 12. AUTOMOBILE SHOWROOM
    _make_template(
        template_id="auto_classic_concierge", category_slug="automobile_showroom",
        name="Executive Motor Concierge", direction="classic",
        description="British racing green & brushed chrome split showcase tailored for flagship motor dealerships.",
        layout_variant="editorial_split", header_style="split_showcase", rating_style="classic_stars",
        topic_style="editorial_rows", button_style="solid", button_shape="sharp",
        card_density="spacious", image_placement="split_side_cover",
        primary_color="#064E3B", secondary_color="#64748B", background_color="#F1F5F9",
        card_surface_color="#FFFFFF", text_color="#0F172A", button_color="#064E3B",
        border_color="#CBD5E1", heading_font_key="playfair_display", body_font_key="dm_sans",
        motif="auto_concierge", badge_text="Motor Concierge",
    ),
    _make_template(
        template_id="auto_minimal_studio", category_slug="automobile_showroom",
        name="Pure Electric Showroom", direction="minimal",
        description="Futuristic white-room minimalism with precision electric-blue accents and crisp pill selectors.",
        layout_variant="minimal_zen", header_style="left_minimal", rating_style="pill_scale",
        topic_style="outlined_chips", button_style="solid", button_shape="rounded",
        card_density="normal", image_placement="inline_header_strip",
        primary_color="#2563EB", secondary_color="#475569", background_color="#FAFAFA",
        card_surface_color="#FFFFFF", text_color="#18181B", button_color="#2563EB",
        border_color="#E4E4E7", heading_font_key="inter", body_font_key="dm_sans",
        motif="auto_ev", badge_text="Showroom Experience",
    ),
    _make_template(
        template_id="auto_modern_track", category_slug="automobile_showroom",
        name="Performance Track Flagship", direction="modern",
        description="Carbon black hero cover showcase with racing crimson CTA and segmented tachometer scale.",
        layout_variant="modern_hero", header_style="hero_banner", rating_style="segmented_score",
        topic_style="grid_tiles", button_style="elevated", button_shape="sharp",
        card_density="compact", image_placement="top_hero_banner",
        primary_color="#EF4444", secondary_color="#F59E0B", background_color="#09090B",
        card_surface_color="#18181B", text_color="#FAFAFA", button_color="#EF4444",
        border_color="#27272A", heading_font_key="space_grotesk", body_font_key="inter",
        motif="auto_track", badge_text="Performance Motors",
    ),

    # 13. COACHING CLASSES
    _make_template(
        template_id="coaching_classic_academy", category_slug="coaching_classes",
        name="Academic Honor Academy", direction="classic",
        description="Oxford navy & warm parchment editorial crest built for trusted institutes and academies.",
        layout_variant="editorial_split", header_style="centered_crest", rating_style="classic_stars",
        topic_style="outlined_chips", button_style="solid", button_shape="rounded",
        card_density="spacious", image_placement="crest_avatar",
        primary_color="#1E3A8A", secondary_color="#B45309", background_color="#FEFCE8",
        card_surface_color="#FFFFFF", text_color="#1E293B", button_color="#1E3A8A",
        border_color="#FDE68A", heading_font_key="playfair_display", body_font_key="lato",
        motif="coaching_honor", badge_text="Academic Excellence",
    ),
    _make_template(
        template_id="coaching_minimal_study", category_slug="coaching_classes",
        name="Focused Study Hall", direction="minimal",
        description="Distraction-free clean paper layout with emerald highlights for student & parent feedback.",
        layout_variant="minimal_zen", header_style="left_minimal", rating_style="pill_scale",
        topic_style="pill_tags", button_style="outline", button_shape="rounded",
        card_density="normal", image_placement="inline_header_strip",
        primary_color="#059669", secondary_color="#0F172A", background_color="#F8FAFC",
        card_surface_color="#FFFFFF", text_color="#0F172A", button_color="#059669",
        border_color="#E2E8F0", heading_font_key="dm_sans", body_font_key="inter",
        motif="coaching_study", badge_text="Student Feedback",
    ),
    _make_template(
        template_id="coaching_modern_campus", category_slug="coaching_classes",
        name="NextGen Career Campus", direction="modern",
        description="Energetic indigo-violet showcase with rounded emoji rating cards and dynamic topic grid.",
        layout_variant="modern_hero", header_style="split_showcase", rating_style="emoji_cards",
        topic_style="grid_tiles", button_style="elevated", button_shape="pill",
        card_density="normal", image_placement="split_side_cover",
        primary_color="#6D28D9", secondary_color="#F59E0B", background_color="#EEF2FF",
        card_surface_color="#FFFFFF", text_color="#1E1B4B", button_color="#6D28D9",
        border_color="#C7D2FE", heading_font_key="space_grotesk", body_font_key="nunito",
        motif="coaching_campus", badge_text="NextGen Learning",
    ),

    # 14. ELECTRONICS STORE
    _make_template(
        template_id="electronics_classic_audio", category_slug="electronics_store",
        name="Precision Hi-Fi & Tech", direction="classic",
        description="Brushed titanium & warm copper split showcase crafted for premium electronics & audio.",
        layout_variant="editorial_split", header_style="split_showcase", rating_style="constellation_stars",
        topic_style="editorial_rows", button_style="solid", button_shape="rounded",
        card_density="spacious", image_placement="split_side_cover",
        primary_color="#1F2937", secondary_color="#B45309", background_color="#F3F4F6",
        card_surface_color="#FFFFFF", text_color="#111827", button_color="#1F2937",
        border_color="#D1D5DB", heading_font_key="space_grotesk", body_font_key="dm_sans",
        motif="electronics_hifi", badge_text="Audio & Tech Studio",
    ),
    _make_template(
        template_id="electronics_minimal_spec", category_slug="electronics_store",
        name="Pure Spec Experience Store", direction="minimal",
        description="Clean flagship retail minimalism with crisp sapphire accents and streamlined specs grid.",
        layout_variant="minimal_zen", header_style="centered_crest", rating_style="pill_scale",
        topic_style="pill_tags", button_style="solid", button_shape="pill",
        card_density="normal", image_placement="crest_avatar",
        primary_color="#2563EB", secondary_color="#475569", background_color="#FFFFFF",
        card_surface_color="#F8FAFC", text_color="#0F172A", button_color="#2563EB",
        border_color="#E2E8F0", heading_font_key="inter", body_font_key="dm_sans",
        motif="electronics_spec", badge_text="Authorized Retail",
    ),
    _make_template(
        template_id="electronics_modern_cyber", category_slug="electronics_store",
        name="Cyber Flagship Arena", direction="modern",
        description="Dark matrix hero cover experience with glowing cyan CTA, violet highlights, and score blocks.",
        layout_variant="modern_hero", header_style="hero_banner", rating_style="segmented_score",
        topic_style="grid_tiles", button_style="elevated", button_shape="sharp",
        card_density="compact", image_placement="top_hero_banner",
        primary_color="#06B6D4", secondary_color="#8B5CF6", background_color="#070B14",
        card_surface_color="#111827", text_color="#F8FAFC", button_color="#06B6D4",
        border_color="#1E293B", heading_font_key="space_grotesk", body_font_key="inter",
        motif="electronics_cyber", badge_text="Flagship Tech",
    ),

    # 15. GROCERY STORE
    _make_template(
        template_id="grocery_classic_market", category_slug="grocery_store",
        name="Artisan Harvest Market", direction="classic",
        description="Warm harvest linen & market forest green split layout celebrating fresh local produce.",
        layout_variant="editorial_split", header_style="centered_crest", rating_style="classic_stars",
        topic_style="outlined_chips", button_style="elevated", button_shape="pill",
        card_density="spacious", image_placement="crest_avatar",
        primary_color="#166534", secondary_color="#C2410C", background_color="#FAF7F0",
        card_surface_color="#FFFFFF", text_color="#14532D", button_color="#166534",
        border_color="#DCFCE7", heading_font_key="playfair_display", body_font_key="lato",
        motif="grocery_harvest", badge_text="Fresh Market",
    ),
    _make_template(
        template_id="grocery_minimal_pantry", category_slug="grocery_store",
        name="Fresh Pantry & Organics", direction="minimal",
        description="Clean mint-linen minimal column with friendly rounded typography and effortless chips.",
        layout_variant="minimal_zen", header_style="left_minimal", rating_style="pill_scale",
        topic_style="pill_tags", button_style="soft", button_shape="pill",
        card_density="normal", image_placement="inline_header_strip",
        primary_color="#15803D", secondary_color="#65A30D", background_color="#F2FBF5",
        card_surface_color="#FFFFFF", text_color="#14532D", button_color="#15803D",
        border_color="#BBF7D0", heading_font_key="nunito", body_font_key="nunito",
        motif="grocery_organic", badge_text="Organic Pantry",
    ),
    _make_template(
        template_id="grocery_modern_express", category_slug="grocery_store",
        name="Express Neighborhood Mart", direction="modern",
        description="Bright citrus & emerald hero layout with cheerful emoji star cards and fast tap tiles.",
        layout_variant="modern_hero", header_style="hero_banner", rating_style="emoji_cards",
        topic_style="grid_tiles", button_style="solid", button_shape="pill",
        card_density="compact", image_placement="top_hero_banner",
        primary_color="#059669", secondary_color="#EA580C", background_color="#FFFBEB",
        card_surface_color="#FFFFFF", text_color="#1F2937", button_color="#059669",
        border_color="#FDE68A", heading_font_key="space_grotesk", body_font_key="inter",
        motif="grocery_express", badge_text="Daily Essentials",
    ),
]

_TPL_BY_ID = {t["id"]: t for t in STUDIO_TEMPLATES}


def get_studio_category(category_slug: Optional[str]) -> Optional[Dict[str, Any]]:
    if not category_slug:
        return None
    return _CAT_BY_SLUG.get(category_slug.strip().lower())


def get_studio_template(template_id: Optional[str]) -> Optional[Dict[str, Any]]:
    if not template_id:
        return None
    return _TPL_BY_ID.get(template_id.strip().lower())


def resolve_default_category_for_tenant(tenant: Optional[Dict[str, Any]]) -> str:
    if not tenant:
        return "restaurant"
    cat_raw = (tenant.get("category") or "").strip().lower()
    ind_raw = (tenant.get("industry_id") or "").strip().lower()
    combined = f"{ind_raw} {cat_raw}".strip()

    keyword_order = [
        ("cafe", "cafe"), ("coffee", "cafe"), ("bakery", "cafe"), ("tea", "cafe"),
        ("barber", "barber_shop"), ("grooming", "barber_shop"),
        ("dental", "dental_care"), ("orthodont", "dental_care"),
        ("hospital", "hospital_healthcare"), ("clinic", "hospital_healthcare"), ("medical", "hospital_healthcare"),
        ("gym", "gym_fitness"), ("fitness", "gym_fitness"), ("yoga", "gym_fitness"), ("crossfit", "gym_fitness"),
        ("mall", "shopping_mall"), ("shopping center", "shopping_mall"), ("plaza", "shopping_mall"),
        ("shoe", "shoe_store"), ("sneaker", "shoe_store"), ("footwear", "shoe_store"),
        ("cloth", "clothing_store"), ("apparel", "clothing_store"), ("fashion", "clothing_store"), ("boutique", "clothing_store"),
        ("salon", "salon_spa"), ("spa", "salon_spa"), ("beauty", "salon_spa"),
        ("hotel", "hotel_hospitality"), ("resort", "hotel_hospitality"), ("hospitality", "hotel_hospitality"), ("inn", "hotel_hospitality"),
        ("auto", "automobile_showroom"), ("car", "automobile_showroom"), ("motor", "automobile_showroom"), ("vehicle", "automobile_showroom"),
        ("coach", "coaching_classes"), ("education", "coaching_classes"), ("academy", "coaching_classes"), ("tuition", "coaching_classes"),
        ("electronic", "electronics_store"), ("tech", "electronics_store"), ("gadget", "electronics_store"), ("mobile", "electronics_store"),
        ("grocery", "grocery_store"), ("supermarket", "grocery_store"), ("pantry", "grocery_store"), ("mart", "grocery_store"),
        ("restaurant", "restaurant"), ("dining", "restaurant"), ("bistro", "restaurant"), ("food", "restaurant"), ("breakfast", "restaurant"),
    ]
    for kw, slug in keyword_order:
        if kw in combined:
            return slug
    return "restaurant"


def get_default_template_for_category(category_slug: str) -> Dict[str, Any]:
    for tpl in STUDIO_TEMPLATES:
        if tpl["category_slug"] == category_slug:
            return deepcopy(tpl)
    return deepcopy(STUDIO_TEMPLATES[0])


def build_default_studio_config(
    template_id: Optional[str] = None,
    tenant: Optional[Dict[str, Any]] = None,
    shared_logo_url: str = "",
    preserve_tenant_accent: bool = True,
) -> Dict[str, Any]:
    tpl = get_studio_template(template_id)
    if not tpl:
        cat_slug = resolve_default_category_for_tenant(tenant)
        tpl = get_default_template_for_category(cat_slug)
    cfg = deepcopy(tpl["config"])
    t = tenant or {}

    biz_name = (t.get("business_name") or "").strip() or "My Business"
    accent = (t.get("primary_accent") or "").strip()
    google_url = (t.get("review_url") or "").strip()

    cfg["business_name"] = biz_name
    cfg["google_review_url"] = google_url
    cfg["branding"]["logo_url"] = shared_logo_url or ""
    if preserve_tenant_accent and accent and accent.startswith("#") and len(accent) in (7, 9):
        # Preserve tenant color only during unconfigured initial onboarding unless reset/explicitly changed
        if t.get("id") != "default_business":
            cfg["theme"]["primary_color"] = accent.lower()
            cfg["theme"]["primary_accent"] = accent.lower()
            cfg["theme"]["button_color"] = accent.lower()

    tenant_topics = t.get("topics")
    if isinstance(tenant_topics, list) and len(tenant_topics) > 0:
        formatted = []
        cat_icons = {x["label"].lower(): x["icon"] for x in cfg.get("topics", [])}
        for item in tenant_topics:
            if isinstance(item, dict) and item.get("label"):
                formatted.append({"label": str(item["label"]), "icon": item.get("icon") or "✨"})
            elif isinstance(item, str) and item.strip():
                lbl = item.strip()
                formatted.append({"label": lbl, "icon": cat_icons.get(lbl.lower(), "✨")})
        if formatted:
            cfg["topics"] = formatted

    return {
        "category_slug": tpl["category_slug"],
        "template_id": tpl["id"],
        "config": cfg,
    }
