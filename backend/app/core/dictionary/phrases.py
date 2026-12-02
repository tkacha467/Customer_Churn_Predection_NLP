"""
Immutable Structured Dictionary Assets for Product A (AHRE).

Loaded once in memory with zero per-request disk reads and zero per-tenant bloat.
Covers all canonical industries from `industry_registry.py`, major subcategories,
ratings 1..5, and native English / Hindi (Devanagari) / Gujarati (Unicode) phrasing.
"""

from __future__ import annotations

from typing import Dict, Tuple

# Industry-level experience framing in EN / HI / GU (strictly zero food/dish leakage across industries)
INDUSTRY_CONTEXT: Dict[str, Dict[str, Tuple[str, str, str]]] = {
    "restaurant": {
        "english": ("visit", "food and service", "dining experience"),
        "hindi": ("विज़िट", "भोजन और सर्विस", "डाइनिंग अनुभव"),
        "gujarati": ("મુલાકાત", "ભોજન અને સર્વિસ", "ડાઇનિંગ અનુભવ"),
    },
    "hotel": {
        "english": ("stay", "room comfort and hospitality", "hotel stay"),
        "hindi": ("स्टे", "कमरे की सुविधा और आतिथ्य", "होटल स्टे"),
        "gujarati": ("રોકાણ", "રૂમની સગવડ અને આતિથ્ય", "હોટેલ રોકાણ"),
    },
    "fitness": {
        "english": ("workout session", "equipment and guidance", "fitness visit"),
        "hindi": ("वर्कआउट सेशन", "उपकरण और मार्गदर्शन", "फ़िटनेस विज़िट"),
        "gujarati": ("વર્કઆઉટ સેશન", "સાધનો અને માર્ગદર્શન", "ફિટનેસ મુલાકાત"),
    },
    "salon": {
        "english": ("appointment", "grooming service and hygiene", "salon visit"),
        "hindi": ("अपॉइंटमेंट", "सर्विस और स्वच्छता", "सैलून विज़िट"),
    "gujarati": ("અપોઇન્ટમેન્ટ", "સર્વિસ અને સ્વચ્છતા", "સલૂન મુલાકાત"),
    },
    "retail": {
        "english": ("shopping visit", "product selection and assistance", "store visit"),
        "hindi": ("शॉपिंग विज़िट", "उत्पाद विकल्प और सहायता", "स्टोर विज़िट"),
        "gujarati": ("ખરીદીની મુલાકાત", "પ્રોડક્ટ વિકલ્પો અને મદદ", "સ્ટોર મુલાકાત"),
    },
    "automotive": {
        "english": ("service visit", "workmanship and turnaround", "workshop visit"),
        "hindi": ("सर्विस विज़िट", "कार्य गुणवत्ता और समयबद्धता", "वर्कशॉप विज़िट"),
        "gujarati": ("સર્વિસ મુલાકાત", "કામની ગુણવત્તા અને સમયસરતા", "વર્કશોપ મુલાકાત"),
    },
    "education": {
        "english": ("learning experience", "teaching and faculty support", "academy visit"),
        "hindi": ("सीखने का अनुभव", "शिक्षण और फैकल्टी सहयोग", "अकादमी अनुभव"),
        "gujarati": ("શીખવાનો અનુભવ", "શિક્ષણ અને ફેકલ્ટી સહયોગ", "અકાદમી અનુભવ"),
    },
    "events": {
        "english": ("event experience", "venue arrangements and coordination", "event visit"),
        "hindi": ("इवेंट अनुभव", "वेन्यू व्यवस्था और समन्वय", "इवेंट विज़िट"),
        "gujarati": ("ઇવેન્ટ અનુભવ", "વેન્યુ વ્યવસ્થા અને સંચાલન", "ઇવેન્ટ મુલાકાત"),
    },
    "travel": {
        "english": ("trip experience", "planning and travel support", "tour experience"),
        "hindi": ("यात्रा अनुभव", "योजना और ट्रैवल सहयोग", "टूर अनुभव"),
        "gujarati": ("પ્રવાસ અનુભવ", "આયોજન અને ટ્રાવેલ સહયોગ", "ટૂર અનુભવ"),
    },
    "healthcare": {
        "english": ("clinic visit", "appointment coordination and cleanliness", "clinic experience"),
        "hindi": ("क्लिनिक विज़िट", "अपॉइंटमेंट व्यवस्था और स्वच्छता", "क्लिनिक अनुभव"),
        "gujarati": ("ક્લિનિક મુલાકાત", "અપોઇન્ટમેન્ટ વ્યવસ્થા અને સ્વચ્છતા", "ક્લિનિક અનુભવ"),
    },
    "unclassified": {
        "english": ("visit", "service and support", "overall visit"),
        "hindi": ("विज़िट", "सर्विस और सहयोग", "समग्र विज़िट"),
        "gujarati": ("મુલાકાત", "સર્વિસ અને સહયોગ", "એકંદરે મુલાકાત"),
    },
}

# Subcategory-specific neutral framing refinements (never invents items or outcomes)
SUBCATEGORY_CONTEXT: Dict[str, Dict[str, str]] = {
    "cafe & coffee house": {"english": "cafe visit", "hindi": "कैफ़े विज़िट", "gujarati": "કાફે મુલાકાત"},
    "cafe": {"english": "cafe visit", "hindi": "कैफ़े विज़िट", "gujarati": "કાફે મુલાકાત"},
    "breakfast & snacks": {"english": "morning visit", "hindi": "नाश्ता विज़िट", "gujarati": "નાસ્તાની મુલાકાત"},
    "bakery & desserts": {"english": "bakery visit", "hindi": "बेकरी विज़िट", "gujarati": "બેકરી મુલાકાત"},
    "fine dining": {"english": "dining visit", "hindi": "डाइनिंग विज़िट", "gujarati": "ડાઇનિંગ મુલાકાત"},
    "bar & lounge": {"english": "evening visit", "hindi": "लाउंज विज़िट", "gujarati": "લાઉન્જ મુલાકાત"},
    "boutique hotel": {"english": "boutique stay", "hindi": "बुटीक स्टे", "gujarati": "બુટિક રોકાણ"},
    "luxury resort": {"english": "resort stay", "hindi": "रिसॉर्ट स्टे", "gujarati": "રિસોર્ટ રોકાણ"},
    "yoga & pilates studio": {"english": "studio session", "hindi": "स्टूडियो सेशन", "gujarati": "સ્ટુડિયો સેશન"},
    "barber shop & grooming": {"english": "grooming session", "hindi": "ग्रूमिंग सेशन", "gujarati": "ગ્રૂમિંગ સેશન"},
    "dental clinic": {"english": "dental appointment", "hindi": "डेंटल अपॉइंटमेंट", "gujarati": "ડેન્ટલ અપોઇન્ટમેન્ટ"},
    "competitive exam coaching": {"english": "coaching experience", "hindi": "कोचिंग अनुभव", "gujarati": "કોચિંગ અનુભવ"},
}

# Multiple structural openings per (rating, language), parameterized ONLY by {biz}, {visit}, {topic}.
# Never fabricates specific dishes, products, staff names, prices, or timings.
RATING_OPENINGS: Dict[int, Dict[str, Tuple[str, ...]]] = {
    5: {
        "english": (
            "Had a wonderful {visit} at {biz}.",
            "Really enjoyed my {visit} at {biz}!",
            "Very pleased with my recent {visit} at {biz}.",
            "Great experience during my {visit} at {biz}.",
        ),
        "hindi": (
            "{biz} में {visit} बहुत ही शानदार रहा!",
            "{biz} का {visit} वास्तव में बहुत पसंद आया।",
            "{biz} में इस {visit} से बहुत अच्छा अनुभव मिला।",
        ),
        "gujarati": (
            "{biz}માં {visit} ખરેખર ખૂબ જ સરસ રહ્યો!",
            "{biz} ખાતેની આ {visit} ખૂબ જ ગમી.",
            "{biz}માં મળેલો {visit} ખૂબ સંતોષકારક રહ્યો.",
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
            "{biz} में {visit} काफी अच्छा रहा।",
            "{biz} का {visit} एक अच्छा अनुभव रहा।",
            "कुल मिलाकर {biz} में {visit} सुखद रहा।",
        ),
        "gujarati": (
            "{biz}માં {visit} ઘણો સારો રહ્યો.",
            "{biz} ખાતેની {visit} એકંદરે સરસ રહી.",
            "એકંદરે {biz}માં સારો {visit} અનુભવ થયો.",
        ),
    },
    3: {
        "english": (
            "Had an average {visit} at {biz}.",
            "Decent {visit} overall at {biz}.",
            "My {visit} at {biz} was fair overall.",
        ),
        "hindi": (
            "{biz} में {visit} ठीक-ठाक रहा।",
            "{biz} का {visit} कुल मिलाकर औसत रहा।",
            "मेरे लिए {biz} में {visit} सामान्य रहा।",
        ),
        "gujarati": (
            "{biz}માં {visit} ઠીક-ઠાક રહ્યો.",
            "{biz} ખાતેની {visit} એકંદરે સરેરાશ રહી.",
            "મારા માટે {biz}માં {visit} સામાન્ય રહ્યો.",
        ),
    },
    2: {
        "english": (
            "The {visit} at {biz} fell below expectations.",
            "Somewhat disappointed with my {visit} at {biz}.",
            "Expected a better {visit} at {biz} today.",
        ),
        "hindi": (
            "{biz} में {visit} उम्मीद के मुताबिक नहीं रहा।",
            "{biz} के इस {visit} से थोड़ी निराशा हुई।",
            "{biz} में इससे बेहतर {visit} की उम्मीद थी।",
        ),
        "gujarati": (
            "{biz}માં {visit} અપેક્ષા કરતાં ઓછો રહ્યો.",
            "{biz}ની આ {visit}થી થોડી નિરાશા થઈ.",
            "{biz}માં આનાથી વધુ સારા {visit}ની અપેક્ષા હતી.",
        ),
    },
    1: {
        "english": (
            "Very disappointing {visit} at {biz}.",
            "Unsatisfied with today's {visit} at {biz}.",
            "Had a poor and disappointing {visit} at {biz}.",
        ),
        "hindi": (
            "{biz} में {visit} का अनुभव काफी खराब रहा।",
            "{biz} के आज के {visit} से बिल्कुल संतुष्ट नहीं हुए।",
            "{biz} में यह {visit} बहुत निराशाजनक रहा।",
        ),
        "gujarati": (
            "{biz}માં {visit}નો અનુભવ ઘણો ખરાબ રહ્યો.",
            "{biz} ખાતે આજની {visit}થી બિલકુલ સંતોષ ન થયો.",
            "{biz}માં આ {visit} ખૂબ જ નિરાશાજનક રહી.",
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
            "{topic} बहुत अच्छा लगा और व्यवस्था भी अच्छी रही।",
            "{topic} के मामले में अनुभव काफी बढ़िया रहा।",
        ),
        "gujarati": (
            "{topic} ખૂબ સરસ લાગ્યું અને વ્યવસ્થા પણ સારી હતી.",
            "{topic} બાબતે અનુભવ ખરેખર ઉત્તમ રહ્યો.",
        ),
    },
    4: {
        "english": (
            "The {topic} was handled nicely.",
            "Appreciated the {topic} and attentive approach.",
            "Good attention to {topic} during the visit.",
        ),
        "hindi": (
            "{topic} अच्छा था और सब कुछ ठीक से संभाला गया।",
            "{topic} से जुड़ा अनुभव संतोषजनक रहा।",
        ),
        "gujarati": (
            "{topic} સારું હતું અને બધું સરસ રીતે સચવાયું.",
            "{topic} અંગેનો અનુભવ સંતોષકારક રહ્યો.",
        ),
    },
    3: {
        "english": (
            "The {topic} was satisfactory, though there is room for improvement.",
            "Parts of the {topic} were fine, while some areas felt average.",
        ),
        "hindi": (
            "{topic} सामान्य रहा, पर थोड़े सुधार की गुंजाइश है।",
            "{topic} ठीक था, हालांकि इसे और बेहतर बनाया जा सकता है।",
        ),
        "gujarati": (
            "{topic} સામાન્ય રહ્યું, પણ થોડા સુધારાની જરૂર જણાય છે.",
            "{topic} ઠીક હતું, છતાં વધુ સારું થઈ શકે તેમ છે.",
        ),
    },
    2: {
        "english": (
            "The {topic} needed noticeably better care and attention.",
            "Not satisfied with how the {topic} went today.",
        ),
        "hindi": (
            "{topic} पर अधिक ध्यान देने की ज़रूरत महसूस हुई।",
            "{topic} उम्मीद के अनुसार नहीं रहा।",
        ),
        "gujarati": (
            "{topic} પર વધુ ધ્યાન આપવાની જરૂર જણાઈ.",
            "{topic} અપેક્ષા મુજબ રહ્યું નહીં.",
        ),
    },
    1: {
        "english": (
            "Major improvements are needed in the {topic}.",
            "Very unhappy with the {topic} during this visit.",
        ),
        "hindi": (
            "{topic} में बड़े सुधार की सख्त ज़रूरत है।",
            "{topic} को लेकर अनुभव बिल्कुल अच्छा नहीं रहा।",
        ),
        "gujarati": (
            "{topic}માં મોટા સુધારાની તાતી જરૂર છે.",
            "{topic} અંગેનો અનુભવ બિલકુલ સારો રહ્યો નહીં.",
        ),
    },
}

# Neutral editable closings calibrated strictly to star rating (never suppresses low ratings).
RATING_CLOSINGS: Dict[int, Dict[str, Tuple[str, ...]]] = {
    5: {
        "english": ("Would happily recommend.", "Great experience overall.", "Enjoyed every part of the visit."),
        "hindi": ("ज़रूर दोबारा आना चाहेंगे।", "सभी को इसकी सलाह देंगे।"),
        "gujarati": ("ફરીથી જરૂર મુલાકાત લઈશું.", "બધાને મુલાકાત લેવાની ભલામણ છે."),
    },
    4: {
        "english": ("Happy with the experience overall.", "A dependable spot worth visiting.", "Smooth visit overall."),
        "hindi": ("कुल मिलाकर बढ़िया अनुभव रहा।", "एक अच्छा अनुभव रहा।"),
        "gujarati": ("એકંદરે સારો સમય પસાર થયો.", "સંતોષકારક અનુભવ રહ્યો."),
    },
    3: {
        "english": ("A fair experience overall.", "Worth another try if minor areas improve."),
        "hindi": ("कुल मिलाकर सामान्य विज़िट रही।", "थोड़े सुधार से अनुभव और बेहतर हो सकता है।"),
        "gujarati": ("એકંદરે સામાન્ય મુલાકાત રહી.", "થોડા સુધારાથી અનુભવ વધુ સારો બની શકે."),
    },
    2: {
        "english": ("Hope to see improvements next time.", "Needs stronger consistency and attention."),
        "hindi": ("उम्मीद है आगे इसमें सुधार दिखेगा।", "ध्यान देने की ज़रूरत है।"),
        "gujarati": ("આગળ જતાં સુધારો જોવા મળે તેવી આશા.", "વધુ ધ્યાન આપવું જરૂરી છે."),
    },
    1: {
        "english": ("Significant improvements are needed.", "Below basic standards today."),
        "hindi": ("गंभीर सुधार की आवश्यकता है।", "इस पर तुरंत ध्यान दिया जाना चाहिए।"),
        "gujarati": ("તાત્કાલિક સુધારાની જરૂર છે.", "ગુણવત્તામાં મોટો સુધારો જરૂરી છે."),
    },
}

# Neutral editable starter when both topics AND customer note are empty (Section 13 genuine experience).
NEUTRAL_EMPTY_INFO_PROMPTS: Dict[str, Tuple[str, ...]] = {
    "english": (
        "Add a quick note about your {visit} at {biz}.",
        "Feel free to mention what stood out during your {visit} at {biz}.",
    ),
    "hindi": (
        "{biz} में अपने {visit} के बारे में यहाँ कुछ शब्द जोड़ें।",
        "{biz} की {visit} में आपको जो खास लगा उसे यहाँ लिखें।",
    ),
    "gujarati": (
        "{biz} ખાતેના તમારા {visit} વિશે અહીં થોડા શબ્દો ઉમેરો.",
        "{biz}ની {visit}માં જે ખાસ લાગ્યું તે અહીં લખો.",
    ),
}

# Deterministic cue lexicons strictly used for rating-vs-note conflict warnings (never overwrites note).
NEGATIVE_NOTE_CUES: Tuple[str, ...] = (
    "worst", "terrible", "awful", "horrible", "bad", "poor", "rude", "dirty",
    "cold", "stale", "slow", "overpriced", "disappointed", "disappointing",
    "unhappy", "broken", "delayed", "delay", "never again", "waste",
    "खराब", "बेकार", "निराशा", "धीमी", "ठंडा",
    "ખરાબ", "બકવાસ", "નિરાશા", "ધીમી", "ઠંડુ",
)

POSITIVE_NOTE_CUES: Tuple[str, ...] = (
    "excellent", "amazing", "wonderful", "awesome", "fantastic", "great",
    "best", "loved", "delicious", "friendly", "helpful", "superb",
    "शानदार", "लाजवाब", "बढ़िया", "उत्तम",
    "શાનદાર", "લાજવાબ", "સરસ", "ઉત્તમ",
)

NEGATION_CUES: Tuple[str, ...] = (
    "not ", "no ", "never ", "wasn't", "weren't", "didn't", "don't", "isn't", "aren't",
    "नहीं", "नही", "નહીં", "ન",
)
