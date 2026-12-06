"""
Immutable Structured Dictionary Assets for Product A (AHRE).

Loaded once in memory with zero per-request disk reads and zero per-tenant bloat.
Covers all canonical industries from `industry_registry.py`, major subcategories,
ratings 1..5, and natural English, Romanized Hindi, and Romanized Gujarati phrasing
using Latin script exclusively (strictly no Devanagari or Gujarati Unicode script).
"""

from __future__ import annotations

from typing import Dict, Tuple

# Industry-level experience framing in English / Romanized Hindi / Romanized Gujarati
# (strictly zero food/dish leakage across non-food industries)
INDUSTRY_CONTEXT: Dict[str, Dict[str, Tuple[str, str, str]]] = {
    "restaurant": {
        "english": ("visit", "food and service", "dining experience"),
        "hindi": ("visit", "khana aur service", "dining visit"),
        "gujarati": ("visit", "khavanu ane service", "dining visit"),
    },
    "hotel": {
        "english": ("stay", "room comfort and hospitality", "hotel stay"),
        "hindi": ("stay", "room comfort aur hospitality", "hotel stay"),
        "gujarati": ("stay", "room comfort ane hospitality", "hotel stay"),
    },
    "fitness": {
        "english": ("workout session", "equipment and guidance", "fitness visit"),
        "hindi": ("workout session", "equipment aur guidance", "gym visit"),
        "gujarati": ("workout session", "equipment ane guidance", "gym visit"),
    },
    "salon": {
        "english": ("appointment", "grooming service and hygiene", "salon visit"),
        "hindi": ("appointment", "service aur safai", "salon visit"),
        "gujarati": ("appointment", "service ane swachhta", "salon visit"),
    },
    "retail": {
        "english": ("shopping visit", "product selection and assistance", "store visit"),
        "hindi": ("shopping visit", "products aur madad", "store visit"),
        "gujarati": ("shopping visit", "products ane madad", "store visit"),
    },
    "automotive": {
        "english": ("service visit", "workmanship and turnaround", "workshop visit"),
        "hindi": ("service visit", "kaam ki quality aur timing", "workshop visit"),
        "gujarati": ("service visit", "kaam ni quality ane samay", "workshop visit"),
    },
    "education": {
        "english": ("learning experience", "teaching and faculty support", "academy visit"),
        "hindi": ("learning anubhav", "padhai aur faculty support", "academy visit"),
        "gujarati": ("learning anubhav", "bhanavanu ane faculty support", "academy visit"),
    },
    "events": {
        "english": ("event experience", "venue arrangements and coordination", "event visit"),
        "hindi": ("event anubhav", "venue aur management", "event visit"),
        "gujarati": ("event anubhav", "venue ane management", "event visit"),
    },
    "travel": {
        "english": ("trip experience", "planning and travel support", "tour experience"),
        "hindi": ("trip anubhav", "planning aur travel support", "tour anubhav"),
        "gujarati": ("trip anubhav", "planning ane travel support", "tour anubhav"),
    },
    "healthcare": {
        "english": ("clinic visit", "appointment coordination and cleanliness", "clinic experience"),
        "hindi": ("clinic visit", "appointment aur safai", "clinic anubhav"),
        "gujarati": ("clinic visit", "appointment ane swachhta", "clinic anubhav"),
    },
    "unclassified": {
        "english": ("visit", "service and support", "overall visit"),
        "hindi": ("visit", "service aur support", "overall visit"),
        "gujarati": ("visit", "service ane support", "overall visit"),
    },
}

# Subcategory-specific neutral framing refinements (never invents items or outcomes)
SUBCATEGORY_CONTEXT: Dict[str, Dict[str, str]] = {
    "cafe & coffee house": {"english": "cafe visit", "hindi": "cafe visit", "gujarati": "cafe visit"},
    "cafe": {"english": "cafe visit", "hindi": "cafe visit", "gujarati": "cafe visit"},
    "breakfast & snacks": {"english": "morning visit", "hindi": "nashta visit", "gujarati": "nashta ni visit"},
    "bakery & desserts": {"english": "bakery visit", "hindi": "bakery visit", "gujarati": "bakery visit"},
    "fine dining": {"english": "dining visit", "hindi": "dining visit", "gujarati": "dining visit"},
    "bar & lounge": {"english": "evening visit", "hindi": "lounge visit", "gujarati": "lounge visit"},
    "boutique hotel": {"english": "boutique stay", "hindi": "boutique stay", "gujarati": "boutique stay"},
    "luxury resort": {"english": "resort stay", "hindi": "resort stay", "gujarati": "resort stay"},
    "yoga & pilates studio": {"english": "studio session", "hindi": "studio session", "gujarati": "studio session"},
    "barber shop & grooming": {"english": "grooming session", "hindi": "grooming session", "gujarati": "grooming session"},
    "dental clinic": {"english": "dental appointment", "hindi": "dental appointment", "gujarati": "dental appointment"},
    "competitive exam coaching": {"english": "coaching experience", "hindi": "coaching anubhav", "gujarati": "coaching anubhav"},
}

# Structural openings per (rating, language), parameterized ONLY by {biz}, {visit}.
RATING_OPENINGS: Dict[int, Dict[str, Tuple[str, ...]]] = {
    5: {
        "english": (
            "Had a wonderful {visit} at {biz}.",
            "Really enjoyed my {visit} at {biz}!",
            "Very pleased with my recent {visit} at {biz}.",
            "Great experience during my {visit} at {biz}.",
        ),
        "hindi": (
            "{biz} me mera {visit} bahut hi shandar raha!",
            "Mujhe {biz} ka {visit} bahut pasand aaya.",
            "{biz} par is {visit} ka anubhav sach me bahut achha tha.",
        ),
        "gujarati": (
            "{biz} ma maro {visit} khub j saras rahyo!",
            "Mane {biz} no {visit} khub pasand aavyo.",
            "{biz} par aa {visit} no anubhav kharekhar saras hato.",
        ),
    },
    4: {
        "english": (
            "Had a good {visit} at {biz}.",
            "Very pleasant {visit} at {biz} overall.",
            "Enjoyed a solid {visit} at {biz}.",
            "Pleased with the overall {visit} at {biz}.",
        ),
        "hindi": (
            "{biz} me {visit} kaafi achha raha.",
            "{biz} ka {visit} ek sukhad anubhav raha.",
            "Kul milakar {biz} me mera {visit} achha tha.",
        ),
        "gujarati": (
            "{biz} ma {visit} ghanu saru rahyu.",
            "{biz} par maro {visit} ekandare saras rahyo.",
            "Ekandare {biz} ma saru {visit} anubhav thayo.",
        ),
    },
    3: {
        "english": (
            "Had an average {visit} at {biz}.",
            "Decent {visit} overall at {biz}.",
            "My {visit} at {biz} was fair overall.",
        ),
        "hindi": (
            "{biz} me {visit} thik-thak raha.",
            "{biz} ka {visit} kul milakar average raha.",
            "Mere liye {biz} me {visit} samanya tha.",
        ),
        "gujarati": (
            "{biz} ma {visit} thik-thak rahyu.",
            "{biz} par {visit} ekandare average rahyu.",
            "Mara mate {biz} ma {visit} samanya rahyu.",
        ),
    },
    2: {
        "english": (
            "The {visit} at {biz} fell below expectations.",
            "Somewhat disappointed with my {visit} at {biz}.",
            "Expected a better {visit} at {biz} today.",
        ),
        "hindi": (
            "{biz} me {visit} ummeed ke mutabik nahi raha.",
            "{biz} ke is {visit} se thodi nirasha hui.",
            "{biz} me isse behtar {visit} ki ummeed thi.",
        ),
        "gujarati": (
            "{biz} ma {visit} apeksha karta ocho rahyo.",
            "{biz} na aa {visit} thi thodi nirasha thai.",
            "{biz} ma aana thi sara {visit} ni apeksha hati.",
        ),
    },
    1: {
        "english": (
            "Very disappointing {visit} at {biz}.",
            "Unsatisfied with today's {visit} at {biz}.",
            "Had a poor and disappointing {visit} at {biz}.",
        ),
        "hindi": (
            "{biz} me {visit} ka anubhav kaafi kharab raha.",
            "{biz} par aaj ke {visit} se bilkul santusht nahi hua.",
            "{biz} me yeh {visit} bahut nirashajanak tha.",
        ),
        "gujarati": (
            "{biz} ma {visit} no anubhav ghano kharab rahyo.",
            "{biz} par aaj na {visit} thi bilkul santosh nathi thayo.",
            "{biz} ma aa {visit} khub j nirashajanak rahyu.",
        ),
    },
}

# Topic clauses strictly reflecting ONLY customer-selected aspects ({topic}).
TOPIC_CLAUSES: Dict[int, Dict[str, Tuple[str, ...]]] = {
    5: {
        "english": (
            "The {topic} stood out cleanly and everything felt well handled.",
            "Really appreciated the {topic} throughout.",
            "The {topic} left a great impression.",
        ),
        "hindi": (
            "Yahan ka {topic} bahut achha laga aur sab kuch badhiya tha.",
            "{topic} ke maamle me anubhav sach me lajawab raha.",
        ),
        "gujarati": (
            "Ahi nu {topic} khub saras lagyu ane badhu vyavasthit hatu.",
            "{topic} babte anubhav kharekhar khub j saras rahyo.",
        ),
    },
    4: {
        "english": (
            "The {topic} was handled nicely.",
            "Appreciated the {topic} and attentive approach.",
            "Good attention to {topic} during the visit.",
        ),
        "hindi": (
            "{topic} kaafi achha tha aur dhyan se sambhala gaya.",
            "{topic} se juda anubhav santoshjanak raha.",
        ),
        "gujarati": (
            "{topic} saru hatu ane dhyan thi sachvayu.",
            "{topic} vishe no anubhav santoshkarak rahyo.",
        ),
    },
    3: {
        "english": (
            "The {topic} was satisfactory, though there is room for improvement.",
            "Parts of the {topic} were fine, while some areas felt average.",
        ),
        "hindi": (
            "{topic} samanya tha, par thode sudhar ki gunjaish hai.",
            "{topic} thik raha, halanki isse aur behtar kiya ja sakta hai.",
        ),
        "gujarati": (
            "{topic} samanya rahyu, pan thoda sudhara ni jagya che.",
            "{topic} thik hatu, pan vadhare saru thai shake tem che.",
        ),
    },
    2: {
        "english": (
            "The {topic} needed noticeably better care and attention.",
            "Not satisfied with how the {topic} went today.",
        ),
        "hindi": (
            "{topic} par aur zyada dhyan dene ki zaroorat mahsoos hui.",
            "{topic} ummeed ke hisaab se nahi raha.",
        ),
        "gujarati": (
            "{topic} par vadhare dhyan aapvani jarur lagi.",
            "{topic} apeksha mujab rahyu nahi.",
        ),
    },
    1: {
        "english": (
            "Major improvements are needed in the {topic}.",
            "Very unhappy with the {topic} during this visit.",
        ),
        "hindi": (
            "{topic} me bade sudhar ki sakht zaroorat hai.",
            "{topic} ko lekar anubhav bilkul achha nahi raha.",
        ),
        "gujarati": (
            "{topic} ma mota sudhara ni jarur che.",
            "{topic} vishe no anubhav bilkul saro rahyo nahi.",
        ),
    },
}

# Neutral editable closings calibrated strictly to star rating.
RATING_CLOSINGS: Dict[int, Dict[str, Tuple[str, ...]]] = {
    5: {
        "english": ("Would happily recommend.", "Great experience overall.", "Enjoyed every part of the visit."),
        "hindi": ("Dubara zaroor aana chahunga.", "Sabhi ko yahan aane ki salah dunga."),
        "gujarati": ("Fari thi zarur mulakat laish.", "Badhane ahi aavva ni bhalaman che."),
    },
    4: {
        "english": ("Happy with the experience overall.", "A dependable spot worth visiting.", "Smooth visit overall."),
        "hindi": ("Kul milakar kaafi badhiya anubhav raha.", "Yahan aakar achha laga."),
        "gujarati": ("Ekandare saro samay pasar thayo.", "Santoshkarak anubhav rahyo."),
    },
    3: {
        "english": ("A fair experience overall.", "Worth another try if minor areas improve."),
        "hindi": ("Kul milakar thik visit rahi.", "Thode sudhar se anubhav aur achha ho sakta hai."),
        "gujarati": ("Ekandare samanya mulakat rahi.", "Thoda sudhara thi anubhav vadhu saro bani shake."),
    },
    2: {
        "english": ("Hope to see improvements next time.", "Needs stronger consistency and attention."),
        "hindi": ("Ummeed hai agli baar isme sudhar dikhega.", "Is par dhyan dene ki zaroorat hai."),
        "gujarati": ("Aagal jata sudharo jova male tevi asha.", "Vadhare dhyan aapvu jaruri che."),
    },
    1: {
        "english": ("Significant improvements are needed.", "Below basic standards today."),
        "hindi": ("Gambhir sudhar ki zaroorat hai.", "Is par turant dhyan diya jana chahiye."),
        "gujarati": ("Tatkalik sudhara ni jarur che.", "Quality ma moto sudharo jaruri che."),
    },
}

# Neutral editable starter when both topics AND customer note are empty.
NEUTRAL_EMPTY_INFO_PROMPTS: Dict[str, Tuple[str, ...]] = {
    "english": (
        "Add a quick note about your {visit} at {biz}.",
        "Feel free to mention what stood out during your {visit} at {biz}.",
    ),
    "hindi": (
        "{biz} me apne {visit} ke baare me yahan kuch likhen.",
        "{biz} ki {visit} me jo khaas laga use yahan likhen.",
    ),
    "gujarati": (
        "{biz} par tamara {visit} vishe ahi thodu lakho.",
        "{biz} ni {visit} ma je khas lagyu te ahi lakho.",
    ),
}

NEGATIVE_NOTE_CUES: Tuple[str, ...] = (
    "worst", "terrible", "awful", "horrible", "bad", "poor", "rude", "dirty",
    "cold", "stale", "slow", "overpriced", "disappointed", "disappointing",
    "unhappy", "broken", "delayed", "delay", "never again", "waste",
    "kharab", "bekar", "ganda", "dhimi", "thanda", "bakwas", "niras",
)

POSITIVE_NOTE_CUES: Tuple[str, ...] = (
    "excellent", "amazing", "wonderful", "awesome", "fantastic", "great",
    "best", "loved", "delicious", "friendly", "helpful", "superb",
    "shandar", "lajawab", "badhiya", "saras", "uttam", "mazza", "gamyo",
)

NEGATION_CUES: Tuple[str, ...] = (
    "not ", "no ", "never ", "wasn't", "weren't", "didn't", "don't", "isn't", "aren't",
    "nahi", "na ", "nathi",
)

# Canonical topic localizations in clean Romanized Hindi & Romanized Gujarati (Latin script).
# Natural spoken wording preserves recognizability without machine-translated stiffness.
TOPIC_LOCALIZATIONS: Dict[str, Dict[str, str]] = {
    "breakfast": {"hindi": "nashta", "gujarati": "nashto"},
    "chai & tea": {"hindi": "chai", "gujarati": "cha"},
    "chai & beverages": {"hindi": "chai aur beverages", "gujarati": "cha ane beverages"},
    "chai / coffee": {"hindi": "chai aur coffee", "gujarati": "cha ane coffee"},
    "coffee": {"hindi": "coffee", "gujarati": "coffee"},
    "coffee & beverages": {"hindi": "coffee aur beverages", "gujarati": "coffee ane beverages"},
    "fresh bakes & snacks": {"hindi": "fresh bakes aur snacks", "gujarati": "fresh bakes ane snacks"},
    "chai": {"hindi": "chai", "gujarati": "cha"},
    "tea": {"hindi": "chai", "gujarati": "cha"},
    "snacks": {"hindi": "snacks", "gujarati": "snacks"},
    "food quality": {"hindi": "khane ki quality", "gujarati": "khavani quality"},
    "food & taste": {"hindi": "khana aur taste", "gujarati": "khavanu ane taste"},
    "taste & flavour": {"hindi": "taste aur flavour", "gujarati": "taste ane flavour"},
    "taste": {"hindi": "taste", "gujarati": "swad"},
    "freshness": {"hindi": "tazgi", "gujarati": "tazgi"},
    "service": {"hindi": "service", "gujarati": "service"},
    "service speed": {"hindi": "tez service", "gujarati": "jadpi service"},
    "quick service": {"hindi": "tez service", "gujarati": "jadpi service"},
    "table service": {"hindi": "table service", "gujarati": "table service"},
    "barista friendliness": {"hindi": "barista ka vyavhar", "gujarati": "barista no vyavhar"},
    "staff hospitality": {"hindi": "staff ka vyavhar", "gujarati": "staff no vyavhar"},
    "friendly staff": {"hindi": "friendly staff", "gujarati": "friendly staff"},
    "cleanliness": {"hindi": "saf-safai", "gujarati": "swachhta"},
    "ambiance & seating": {"hindi": "ambience aur seating", "gujarati": "ambience ane seating"},
    "ambience & seating": {"hindi": "ambience aur seating", "gujarati": "ambience ane seating"},
    "cozy ambience": {"hindi": "cozy ambience", "gujarati": "cozy ambience"},
    "ambience": {"hindi": "ambience", "gujarati": "ambience"},
    "ambiance": {"hindi": "ambience", "gujarati": "ambience"},
    "sitting area": {"hindi": "seating area", "gujarati": "seating area"},
    "wi-fi & seating": {"hindi": "Wi-Fi aur seating", "gujarati": "Wi-Fi ane seating"},
    "value for money": {"hindi": "kifayati daam", "gujarati": "vajbi bhav"},
    # Hotel
    "room cleanliness": {"hindi": "room ki saf-safai", "gujarati": "room ni swachhta"},
    "rooms & comfort": {"hindi": "rooms aur comfort", "gujarati": "rooms ane comfort"},
    "check-in experience": {"hindi": "check-in anubhav", "gujarati": "check-in anubhav"},
    "bed comfort": {"hindi": "bed comfort", "gujarati": "bed comfort"},
    "breakfast & dining": {"hindi": "nashta aur dining", "gujarati": "nashto ane dining"},
    "amenities & wi-fi": {"hindi": "amenities aur Wi-Fi", "gujarati": "amenities ane Wi-Fi"},
    "quiet & restful stay": {"hindi": "shant aur aaramdayak stay", "gujarati": "shant ane aaramdayak stay"},
    "hospitality": {"hindi": "hospitality", "gujarati": "hospitality"},
    "food & dining": {"hindi": "khana aur dining", "gujarati": "khavanu ane dining"},
    "staff service": {"hindi": "staff service", "gujarati": "staff service"},
    # Fitness
    "equipment variety & quality": {"hindi": "equipment aur quality", "gujarati": "equipment ane quality"},
    "equipment": {"hindi": "equipment", "gujarati": "equipment"},
    "trainers": {"hindi": "trainers", "gujarati": "trainers"},
    "trainer guidance": {"hindi": "trainer ka guidance", "gujarati": "trainer nu guidance"},
    "gym cleanliness": {"hindi": "gym ki saf-safai", "gujarati": "gym ni swachhta"},
    "facilities": {"hindi": "facilities", "gujarati": "facilities"},
    "membership": {"hindi": "membership", "gujarati": "membership"},
    "locker rooms & showers": {"hindi": "locker room aur shower", "gujarati": "locker room ane shower"},
    "atmosphere & music": {"hindi": "mahol aur music", "gujarati": "mahol ane music"},
    "crowd management": {"hindi": "crowd management", "gujarati": "crowd management"},
    "membership value": {"hindi": "membership value", "gujarati": "membership value"},
    # Salon / Barber
    "stylist & therapist skill": {"hindi": "stylist aur therapist skill", "gujarati": "stylist ane therapist skill"},
    "hygiene & sanitization": {"hindi": "hygiene aur safai", "gujarati": "hygiene ane swachhta"},
    "relaxing ambience": {"hindi": "relaxing ambience", "gujarati": "relaxing ambience"},
    "service timeliness": {"hindi": "samay par service", "gujarati": "samay par service"},
    "product quality": {"hindi": "product quality", "gujarati": "product quality"},
    "personal consultation": {"hindi": "personal consultation", "gujarati": "personal consultation"},
    # Retail / Clothing / Shoes / Electronics / Grocery
    "product selection & variety": {"hindi": "product variety", "gujarati": "product variety"},
    "products": {"hindi": "products", "gujarati": "products"},
    "fabric quality": {"hindi": "fabric quality", "gujarati": "kapda ni quality"},
    "collections": {"hindi": "collections", "gujarati": "collections"},
    "fit and comfort": {"hindi": "fitting aur comfort", "gujarati": "fitting ane comfort"},
    "staff assistance": {"hindi": "staff ki madad", "gujarati": "staff ni madad"},
    "staff helpfulness": {"hindi": "staff ki madad", "gujarati": "staff ni madad"},
    "store cleanliness & layout": {"hindi": "store ki safai aur layout", "gujarati": "store ni swachhta ane layout"},
    "billing speed & checkout": {"hindi": "tez billing aur checkout", "gujarati": "jadpi billing ane checkout"},
    "fair pricing & offers": {"hindi": "sahi daam aur offers", "gujarati": "sacha bhav ane offers"},
    "return & exchange ease": {"hindi": "return aur exchange suvidha", "gujarati": "return ane exchange suvidha"},
    # Dental / Healthcare
    "treatments": {"hindi": "treatment", "gujarati": "treatment"},
    "doctor experience": {"hindi": "doctor ka anubhav", "gujarati": "doctor no anubhav"},
    "hygiene": {"hindi": "hygiene", "gujarati": "swachhta"},
    "staff": {"hindi": "staff", "gujarati": "staff"},
    "appointment experience": {"hindi": "appointment anubhav", "gujarati": "appointment anubhav"},
    "doctor demeanor & empathy": {"hindi": "doctor ka vyavhar", "gujarati": "doctor no vyavhar"},
    "waiting time management": {"hindi": "waiting time", "gujarati": "waiting time"},
    "clinic cleanliness & hygiene": {"hindi": "clinic ki safai aur hygiene", "gujarati": "clinic ni swachhta ane hygiene"},
    "staff courteousness": {"hindi": "staff ka vyavhar", "gujarati": "staff no vyavhar"},
    "appointment booking ease": {"hindi": "appointment booking", "gujarati": "appointment booking"},
    "clear explanations": {"hindi": "saaf jankari", "gujarati": "spasht samjan"},
    # Automotive / Education / Events / Travel / Generic
    "repair & workmanship quality": {"hindi": "repair aur kaam ki quality", "gujarati": "repair ane kaam ni quality"},
    "turnaround time": {"hindi": "samay par delivery", "gujarati": "samay par delivery"},
    "transparent estimate & billing": {"hindi": "saaf estimate aur billing", "gujarati": "spasht estimate ane billing"},
    "advisor professionalism": {"hindi": "advisor ka vyavhar", "gujarati": "advisor nu vyavhar"},
    "facility cleanliness & lounge": {"hindi": "lounge aur safai", "gujarati": "lounge ane swachhta"},
    "vehicle handover inspection": {"hindi": "vehicle handover check", "gujarati": "vehicle handover check"},
    "faculty expertise & teaching": {"hindi": "faculty aur teaching", "gujarati": "faculty ane teaching"},
    "doubt resolution support": {"hindi": "doubt solving madad", "gujarati": "doubt solving madad"},
    "study material quality": {"hindi": "study material quality", "gujarati": "study material quality"},
    "classroom infrastructure": {"hindi": "classroom facilities", "gujarati": "classroom facilities"},
    "student progress tracking": {"hindi": "progress tracking", "gujarati": "progress tracking"},
    "administrative courtesy": {"hindi": "management support", "gujarati": "management support"},
    "venue ambience & decor": {"hindi": "venue ambience aur decor", "gujarati": "venue ambience ane decor"},
    "event coordination & management": {"hindi": "event management", "gujarati": "event management"},
    "catering & food quality": {"hindi": "catering aur khana", "gujarati": "catering ane khavanu"},
    "sound, lighting & av setup": {"hindi": "sound aur lighting setup", "gujarati": "sound ane lighting setup"},
    "valet & parking convenience": {"hindi": "valet aur parking", "gujarati": "valet ane parking"},
    "cleanliness & restrooms": {"hindi": "saf-safai", "gujarati": "swachhta"},
    "itinerary execution & planning": {"hindi": "trip planning", "gujarati": "trip planning"},
    "tour guide knowledge": {"hindi": "guide ki jankari", "gujarati": "guide ni mahiti"},
    "vehicle & transport comfort": {"hindi": "transport comfort", "gujarati": "transport comfort"},
    "hotel & stay arrangements": {"hindi": "hotel stay vyavastha", "gujarati": "hotel stay vyavastha"},
    "communication & promptness": {"hindi": "samvad aur tez response", "gujarati": "samvad ane jadpi jawab"},
    "safety & care": {"hindi": "suraksha aur dekhbhal", "gujarati": "salamati ane sambhal"},
    "service quality": {"hindi": "service quality", "gujarati": "service quality"},
    "promptness & timeliness": {"hindi": "samay par service", "gujarati": "samay par service"},
    "cleanliness & organization": {"hindi": "saf-safai aur vyavastha", "gujarati": "swachhta ane vyavastha"},
    "overall experience": {"hindi": "overall anubhav", "gujarati": "ekandare anubhav"},
}

TOPIC_TOKEN_TRANSLATIONS: Dict[str, Dict[str, str]] = {
    "food": {"hindi": "khana", "gujarati": "khavanu"},
    "quality": {"hindi": "quality", "gujarati": "quality"},
    "taste": {"hindi": "taste", "gujarati": "swad"},
    "flavour": {"hindi": "flavour", "gujarati": "flavour"},
    "flavor": {"hindi": "flavour", "gujarati": "flavour"},
    "coffee": {"hindi": "coffee", "gujarati": "coffee"},
    "espresso": {"hindi": "espresso", "gujarati": "espresso"},
    "chai": {"hindi": "chai", "gujarati": "cha"},
    "tea": {"hindi": "chai", "gujarati": "cha"},
    "beverages": {"hindi": "beverages", "gujarati": "beverages"},
    "drinks": {"hindi": "drinks", "gujarati": "drinks"},
    "breakfast": {"hindi": "nashta", "gujarati": "nashto"},
    "snacks": {"hindi": "snacks", "gujarati": "snacks"},
    "bakery": {"hindi": "bakery", "gujarati": "bakery"},
    "desserts": {"hindi": "desserts", "gujarati": "desserts"},
    "service": {"hindi": "service", "gujarati": "service"},
    "speed": {"hindi": "speed", "gujarati": "speed"},
    "quick": {"hindi": "tez", "gujarati": "jadpi"},
    "fast": {"hindi": "tez", "gujarati": "jadpi"},
    "staff": {"hindi": "staff", "gujarati": "staff"},
    "friendly": {"hindi": "friendly", "gujarati": "friendly"},
    "hospitality": {"hindi": "hospitality", "gujarati": "hospitality"},
    "cleanliness": {"hindi": "saf-safai", "gujarati": "swachhta"},
    "hygiene": {"hindi": "hygiene", "gujarati": "swachhta"},
    "ambience": {"hindi": "ambience", "gujarati": "ambience"},
    "ambiance": {"hindi": "ambience", "gujarati": "ambience"},
    "atmosphere": {"hindi": "mahol", "gujarati": "mahol"},
    "seating": {"hindi": "seating", "gujarati": "seating"},
    "sitting": {"hindi": "seating", "gujarati": "seating"},
    "parking": {"hindi": "parking", "gujarati": "parking"},
    "valet": {"hindi": "valet", "gujarati": "valet"},
    "room": {"hindi": "room", "gujarati": "room"},
    "rooms": {"hindi": "rooms", "gujarati": "rooms"},
    "stay": {"hindi": "stay", "gujarati": "stay"},
    "bed": {"hindi": "bed", "gujarati": "bed"},
    "comfort": {"hindi": "comfort", "gujarati": "aaram"},
    "pricing": {"hindi": "pricing", "gujarati": "bhav"},
    "price": {"hindi": "price", "gujarati": "bhav"},
    "value": {"hindi": "value", "gujarati": "value"},
    "dining": {"hindi": "dining", "gujarati": "dining"},
    "billing": {"hindi": "billing", "gujarati": "billing"},
    "packaging": {"hindi": "packaging", "gujarati": "packaging"},
    "delivery": {"hindi": "delivery", "gujarati": "delivery"},
    "music": {"hindi": "music", "gujarati": "music"},
    "wifi": {"hindi": "Wi-Fi", "gujarati": "Wi-Fi"},
    "wi-fi": {"hindi": "Wi-Fi", "gujarati": "Wi-Fi"},
    "freshness": {"hindi": "tazgi", "gujarati": "tazgi"},
    "fresh": {"hindi": "fresh", "gujarati": "fresh"},
    "support": {"hindi": "madad", "gujarati": "madad"},
    "booking": {"hindi": "booking", "gujarati": "booking"},
    "consultation": {"hindi": "consultation", "gujarati": "consultation"},
    "safety": {"hindi": "safety", "gujarati": "safety"},
    "care": {"hindi": "dekhbhal", "gujarati": "sambhal"},
    "equipment": {"hindi": "equipment", "gujarati": "equipment"},
    "trainer": {"hindi": "trainer", "gujarati": "trainer"},
    "faculty": {"hindi": "faculty", "gujarati": "faculty"},
    "teaching": {"hindi": "teaching", "gujarati": "teaching"},
    "experience": {"hindi": "anubhav", "gujarati": "anubhav"},
}

ADDITIONAL_TOPIC_CLAUSES: Dict[int, Dict[str, Tuple[str, ...]]] = {
    5: {
        "english": (
            "The {topic} were also consistently impressive.",
            "Also really appreciated the {topic}.",
        ),
        "hindi": (
            "Saath hi {topic} bhi kaafi badhiya rahe.",
            "Iske alawa {topic} ne bhi anubhav ko aur achha banaya.",
        ),
        "gujarati": (
            "Sathe j {topic} pan ghana sara hata.",
            "Aa uparant {topic} thi pan mulakat vadhu sari bani.",
        ),
    },
    4: {
        "english": (
            "The {topic} also added nicely to the visit.",
            "Good attention to {topic} as well.",
        ),
        "hindi": (
            "Saath hi {topic} ka star bhi achha raha.",
            "Iske alawa {topic} bhi santoshjanak rahe.",
        ),
        "gujarati": (
            "Sathe j {topic} pan sara hata.",
            "Aa uparant {topic} vishe pan santosh rahyo.",
        ),
    },
    3: {
        "english": (
            "The {topic} were fairly balanced as well.",
            "As for {topic}, those parts felt average too.",
        ),
        "hindi": (
            "Saath hi {topic} ka anubhav bhi samanya raha.",
            "Iske alawa {topic} bhi thik-thak rahe.",
        ),
        "gujarati": (
            "Sathe j {topic} no anubhav pan samanya rahyo.",
            "Aa uparant {topic} pan thik-thak hata.",
        ),
    },
    2: {
        "english": (
            "The {topic} also needed closer attention.",
            "Expectations around {topic} were not met either.",
        ),
        "hindi": (
            "Saath hi {topic} par bhi behtar dhyan dene ki zaroorat rahi.",
            "Iske alawa {topic} bhi ummeed ke hisaab se nahi rahe.",
        ),
        "gujarati": (
            "Sathe j {topic} par pan vadhare dhyan aapvani jarur rahi.",
            "Aa uparant {topic} pan apeksha mujab na hata.",
        ),
    },
    1: {
        "english": (
            "The {topic} also require urgent improvement.",
            "Very dissatisfied with the {topic} as well.",
        ),
        "hindi": (
            "Saath hi {topic} me bhi turant sudhar ki zaroorat hai.",
            "Iske alawa {topic} ka anubhav bhi nirashajanak raha.",
        ),
        "gujarati": (
            "Sathe j {topic} ma pan tatkalik sudharo jaruri che.",
            "Aa uparant {topic} vishe pan nirashajanak anubhav rahyo.",
        ),
    },
}
