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

# Canonical topic localizations across all supported industries (English -> Hindi Devanagari / Gujarati Unicode).
# Prevents mixed-language topic labels or Roman transliteration leaks.
TOPIC_LOCALIZATIONS: Dict[str, Dict[str, str]] = {
    # Restaurant / Cafe / Food Service
    "breakfast": {"hindi": "नाश्ता", "gujarati": "નાસ્તો"},
    "chai & tea": {"hindi": "चाय और पेय", "gujarati": "ચા અને પીણાં"},
    "chai & beverages": {"hindi": "चाय और पेय", "gujarati": "ચા અને પીણાં"},
    "chai / coffee": {"hindi": "चाय और कॉफ़ी", "gujarati": "ચા અને કૉફી"},
    "coffee": {"hindi": "कॉफ़ी", "gujarati": "કૉફી"},
    "chai": {"hindi": "चाय", "gujarati": "ચા"},
    "tea": {"hindi": "चाय", "gujarati": "ચા"},
    "snacks": {"hindi": "स्नैक्स", "gujarati": "ફરસાણ અને સ્નેક્સ"},
    "food quality": {"hindi": "भोजन की गुणवत्ता", "gujarati": "ભોજનની ગુણવત્તા"},
    "food & taste": {"hindi": "भोजन और स्वाद", "gujarati": "ભોજન અને સ્વાદ"},
    "taste & flavour": {"hindi": "स्वाद और गुणवत्ता", "gujarati": "સ્વાદ અને ગુણવત્તા"},
    "taste": {"hindi": "स्वाद", "gujarati": "સ્વાદ"},
    "freshness": {"hindi": "ताज़गी", "gujarati": "તાજગી"},
    "service": {"hindi": "सर्विस", "gujarati": "સર્વિસ"},
    "service speed": {"hindi": "तेज़ सर्विस", "gujarati": "ઝડપી સર્વિસ"},
    "quick service": {"hindi": "तेज़ सर्विस", "gujarati": "ઝડપી સર્વિસ"},
    "staff hospitality": {"hindi": "स्टाफ का व्यवहार", "gujarati": "સ્ટાફનો વ્યવહાર"},
    "friendly staff": {"hindi": "मिलनसार स्टाफ", "gujarati": "સ્ટાફનો વ્યવહાર"},
    "cleanliness": {"hindi": "साफ़-सफ़ाई", "gujarati": "સ્વચ્છતા"},
    "ambiance & seating": {"hindi": "माहौल और बैठक व्यवस्था", "gujarati": "વાતાવરણ અને બેઠક વ્યવસ્થા"},
    "ambience & seating": {"hindi": "माहौल और बैठक व्यवस्था", "gujarati": "વાતાવરણ અને બેઠક વ્યવસ્થા"},
    "ambience": {"hindi": "माहौल", "gujarati": "વાતાવરણ"},
    "ambiance": {"hindi": "माहौल", "gujarati": "વાતાવરણ"},
    "sitting area": {"hindi": "बैठक व्यवस्था", "gujarati": "બેઠક વ્યવસ્થા"},
    "value for money": {"hindi": "किफ़ायती दाम", "gujarati": "વાજબી ભાવ"},
    # Hotel
    "room cleanliness": {"hindi": "कमरे की साफ़-सफ़ाई", "gujarati": "રૂમની સ્વચ્છતા"},
    "check-in experience": {"hindi": "चेक-इन अनुभव", "gujarati": "ચેક-ઇન અનુભવ"},
    "bed comfort": {"hindi": "बिस्तर का आराम", "gujarati": "બેડની આરામદાયકતા"},
    "breakfast & dining": {"hindi": "नाश्ता और डाइनिंग", "gujarati": "નાસ્તો અને ડાઇનિંગ"},
    "amenities & wi-fi": {"hindi": "सुविधाएँ और वाई-फ़ाई", "gujarati": "સુવિધાઓ અને વાઇ-ફાઇ"},
    "quiet & restful stay": {"hindi": "शांत और आरामदायक स्टे", "gujarati": "શાંત અને આરામદાયક રોકાણ"},
    # Fitness
    "equipment variety & quality": {"hindi": "उपकरण की विविधता और गुणवत्ता", "gujarati": "સાધનોની વિવિધતા અને ગુણવત્તા"},
    "trainer guidance": {"hindi": "ट्रेनर का मार्गदर्शन", "gujarati": "ટ્રેનરનું માર્ગદર્શન"},
    "gym cleanliness": {"hindi": "जिम की साफ़-सफ़ाई", "gujarati": "જિમની સ્વચ્છતા"},
    "locker rooms & showers": {"hindi": "लॉकर रूम और शावर", "gujarati": "લૉકર રૂમ અને શૉવર"},
    "atmosphere & music": {"hindi": "माहौल और संगीत", "gujarati": "વાતાવરણ અને સંગીત"},
    "crowd management": {"hindi": "भीड़ प्रबंधन", "gujarati": "ભીડ વ્યવસ્થાપન"},
    "membership value": {"hindi": "मेंबरशिप का मूल्य", "gujarati": "મેમ્બરશિપનું મૂલ્ય"},
    # Salon
    "stylist & therapist skill": {"hindi": "स्टाइलिस्ट और थेरेपिस्ट कौशल", "gujarati": "સ્ટાઇલિસ્ટ અને થેરાપિસ્ટની કુશળતા"},
    "hygiene & sanitization": {"hindi": "स्वच्छता और सैनिटाइज़ेशन", "gujarati": "સ્વચ્છતા અને સેનિટાઇઝેશન"},
    "relaxing ambience": {"hindi": "सुकून भरा माहौल", "gujarati": "આરામદાયક વાતાવરણ"},
    "service timeliness": {"hindi": "समय पर सर्विस", "gujarati": "સમયસર સર્વિસ"},
    "product quality": {"hindi": "उत्पाद की गुणवत्ता", "gujarati": "પ્રોડક્ટની ગુણવત્તા"},
    "personal consultation": {"hindi": "व्यक्तिगत परामर्श", "gujarati": "વ્યક્તિગત પરામર્શ"},
    # Retail
    "product selection & variety": {"hindi": "उत्पाद चयन और विविधता", "gujarati": "પ્રોડક્ટ પસંદગી અને વિવિધતા"},
    "staff helpfulness": {"hindi": "स्टाफ की मदद", "gujarati": "સ્ટાફની મદદ"},
    "store cleanliness & layout": {"hindi": "स्टोर की सफ़ाई और व्यवस्था", "gujarati": "સ્ટોરની સ્વચ્છતા અને ગોઠવણ"},
    "billing speed & checkout": {"hindi": "तेज़ बिलिंग और चेकआउट", "gujarati": "ઝડપી બિલિંગ અને ચેકઆઉટ"},
    "fair pricing & offers": {"hindi": "उचित मूल्य और ऑफ़र", "gujarati": "વાજબી કિંમત અને ઑફર્સ"},
    "return & exchange ease": {"hindi": "रिटर्न और एक्सचेंज की सुविधा", "gujarati": "રિટર્ન અને એક્સચેન્જની સરળતા"},
    # Automotive
    "repair & workmanship quality": {"hindi": "मरम्मत और कार्य की गुणवत्ता", "gujarati": "રિપેર અને કામની ગુણવત્તા"},
    "turnaround time": {"hindi": "समय पर डिलीवरी", "gujarati": "સમયસર કામ પૂર્ણ થવું"},
    "transparent estimate & billing": {"hindi": "पारदर्शी अनुमान और बिलिंग", "gujarati": "પારદર્શક અંદાજ અને બિલિંગ"},
    "advisor professionalism": {"hindi": "सलाहकार की पेशेवर कार्यशैली", "gujarati": "સલાહકારની વ્યાવસાયિકતા"},
    "facility cleanliness & lounge": {"hindi": "सुविधा की सफ़ाई और लाउंज", "gujarati": "સુવિધાની સ્વચ્છતા અને લાઉન્જ"},
    "vehicle handover inspection": {"hindi": "वाहन हैंडओवर जांच", "gujarati": "વાહન હેન્ડઓવર તપાસ"},
    # Education
    "faculty expertise & teaching": {"hindi": "फैकल्टी विशेषज्ञता और शिक्षण", "gujarati": "ફેકલ્ટીની નિપુણતા અને શિક્ષણ"},
    "doubt resolution support": {"hindi": "संदेह समाधान सहायता", "gujarati": "શંકા નિવારણ સહાય"},
    "study material quality": {"hindi": "अध्ययन सामग्री की गुणवत्ता", "gujarati": "અભ્યાસ સામગ્રીની ગુણવત્તા"},
    "classroom infrastructure": {"hindi": "क्लासरूम सुविधाएँ", "gujarati": "ક્લાસરૂમની સુવિધા"},
    "student progress tracking": {"hindi": "छात्र प्रगति समीक्षा", "gujarati": "વિદ્યાર્થી પ્રગતિ ટ્રેકિંગ"},
    "administrative courtesy": {"hindi": "प्रशासनिक सहयोग", "gujarati": "વહીવટી સૌજન્ય"},
    # Events
    "venue ambience & decor": {"hindi": "वेन्यू माहौल और सजावट", "gujarati": "વેન્યુ વાતાવરણ અને સજાવટ"},
    "event coordination & management": {"hindi": "इवेंट समन्वय और प्रबंधन", "gujarati": "ઇવેન્ટ સંચાલન અને વ્યવસ્થા"},
    "catering & food quality": {"hindi": "कैटरिंग और भोजन गुणवत्ता", "gujarati": "કેટરિંગ અને ભોજનની ગુણવત્તા"},
    "sound, lighting & av setup": {"hindi": "साउंड, लाइटिंग और एवी सेटअप", "gujarati": "સાઉન્ડ, લાઇટિંગ અને એવી સેટઅપ"},
    "valet & parking convenience": {"hindi": "वैले और पार्किंग सुविधा", "gujarati": "વેલે અને પાર્કિંગ સુવિધા"},
    "cleanliness & restrooms": {"hindi": "साफ़-सफ़ाई और वॉशरूम", "gujarati": "સ્વચ્છતા અને વૉશરૂમ"},
    # Travel
    "itinerary execution & planning": {"hindi": "यात्रा कार्यक्रम और योजना", "gujarati": "પ્રવાસ આયોજન અને અમલ"},
    "tour guide knowledge": {"hindi": "टूर गाइड की जानकारी", "gujarati": "ટૂર ગાઇડનું જ્ઞાન"},
    "vehicle & transport comfort": {"hindi": "वाहन और यात्रा आराम", "gujarati": "વાહન અને મુસાફરીનો આરામ"},
    "hotel & stay arrangements": {"hindi": "होटल और ठहरने की व्यवस्था", "gujarati": "હોટેલ અને રોકાણની વ્યવસ્થા"},
    "communication & promptness": {"hindi": "संवाद और तत्परता", "gujarati": "સંવાદ અને સમયસરતા"},
    "safety & care": {"hindi": "सुरक्षा और देखभाल", "gujarati": "સલામતી અને સંભાળ"},
    # Healthcare (admin / hospitality aspects)
    "doctor demeanor & empathy": {"hindi": "डॉक्टर का व्यवहार और संवेदनशीलता", "gujarati": "ડૉક્ટરનો વ્યવહાર અને સહાનુભૂતિ"},
    "waiting time management": {"hindi": "प्रतीक्षा समय प्रबंधन", "gujarati": "પ્રતીક્ષા સમય વ્યવસ્થાપન"},
    "clinic cleanliness & hygiene": {"hindi": "क्लिनिक की साफ़-सफ़ाई और स्वच्छता", "gujarati": "ક્લિનિકની સ્વચ્છતા"},
    "staff courteousness": {"hindi": "स्टाफ का विनम्र व्यवहार", "gujarati": "સ્ટાફનું વિનમ્ર વર્તન"},
    "appointment booking ease": {"hindi": "अपॉइंटमेंट बुकिंग की आसानी", "gujarati": "અપોઇન્ટમેન્ટ બુકિંગની સરળતા"},
    "clear explanations": {"hindi": "स्पष्ट जानकारी", "gujarati": "સ્પષ્ટ સમજૂતી"},
    # Unclassified / Generic
    "service quality": {"hindi": "सर्विस की गुणवत्ता", "gujarati": "સર્વિસની ગુણવત્તા"},
    "promptness & timeliness": {"hindi": "तत्परता और समयबद्धता", "gujarati": "ઝડપ અને સમયસરતા"},
    "cleanliness & organization": {"hindi": "साफ़-सफ़ाई और व्यवस्था", "gujarati": "સ્વચ્છતા અને વ્યવસ્થા"},
    "overall experience": {"hindi": "कुल अनुभव", "gujarati": "એકંદર અનુભવ"},
}

# Component token fallback translations for dynamic tenant-specific custom categories.
TOPIC_TOKEN_TRANSLATIONS: Dict[str, Dict[str, str]] = {
    "food": {"hindi": "भोजन", "gujarati": "ભોજન"},
    "quality": {"hindi": "गुणवत्ता", "gujarati": "ગુણવત્તા"},
    "taste": {"hindi": "स्वाद", "gujarati": "સ્વાદ"},
    "flavour": {"hindi": "स्वाद", "gujarati": "સ્વાદ"},
    "flavor": {"hindi": "स्वाद", "gujarati": "સ્વાદ"},
    "coffee": {"hindi": "कॉफ़ी", "gujarati": "કૉફી"},
    "espresso": {"hindi": "एस्प्रेसो", "gujarati": "એસ્પ્રેસો"},
    "chai": {"hindi": "चाय", "gujarati": "ચા"},
    "tea": {"hindi": "चाय", "gujarati": "ચા"},
    "beverages": {"hindi": "पेय", "gujarati": "પીણાં"},
    "drinks": {"hindi": "पेय", "gujarati": "પીણાં"},
    "breakfast": {"hindi": "नाश्ता", "gujarati": "નાસ્તો"},
    "snacks": {"hindi": "स्नैक्स", "gujarati": "સ્નેક્સ"},
    "bakery": {"hindi": "बेकरी", "gujarati": "બેકરી"},
    "desserts": {"hindi": "मिठाइयाँ", "gujarati": "મીઠાઈ"},
    "service": {"hindi": "सर्विस", "gujarati": "સર્વિસ"},
    "speed": {"hindi": "गति", "gujarati": "ઝડપ"},
    "quick": {"hindi": "तेज़", "gujarati": "ઝડપી"},
    "fast": {"hindi": "तेज़", "gujarati": "ઝડપી"},
    "staff": {"hindi": "स्टाफ", "gujarati": "સ્ટાફ"},
    "friendly": {"hindi": "मिलनसार", "gujarati": "મિલનસાર"},
    "hospitality": {"hindi": "आतिथ्य", "gujarati": "આતિથ્ય"},
    "cleanliness": {"hindi": "साफ़-सफ़ाई", "gujarati": "સ્વચ્છતા"},
    "hygiene": {"hindi": "स्वच्छता", "gujarati": "સ્વચ્છતા"},
    "ambience": {"hindi": "माहौल", "gujarati": "વાતાવરણ"},
    "ambiance": {"hindi": "माहौल", "gujarati": "વાતાવરણ"},
    "atmosphere": {"hindi": "माहौल", "gujarati": "વાતાવરણ"},
    "seating": {"hindi": "बैठक व्यवस्था", "gujarati": "બેઠક વ્યવસ્થા"},
    "sitting": {"hindi": "बैठक", "gujarati": "બેઠક"},
    "parking": {"hindi": "पार्किंग", "gujarati": "પાર્કિંગ"},
    "valet": {"hindi": "वैले", "gujarati": "વેલે"},
    "room": {"hindi": "कमरा", "gujarati": "રૂમ"},
    "rooms": {"hindi": "कमरे", "gujarati": "રૂમ્સ"},
    "stay": {"hindi": "रोकाण", "gujarati": "રોકાણ"},
    "bed": {"hindi": "बिस्तर", "gujarati": "બેડ"},
    "comfort": {"hindi": "आराम", "gujarati": "આરામ"},
    "pricing": {"hindi": "मूल्य", "gujarati": "ભાવ"},
    "price": {"hindi": "मूल्य", "gujarati": "ભાવ"},
    "value": {"hindi": "किफ़ायत", "gujarati": "વાજબીપણું"},
    "dining": {"hindi": "डाइनिंग", "gujarati": "ડાઇનિંગ"},
    "poolside": {"hindi": "पूलसाइड", "gujarati": "પૂલસાઇડ"},
    "outdoor": {"hindi": "आउटडोर", "gujarati": "આઉટડોર"},
    "billing": {"hindi": "बिलिंग", "gujarati": "બિલિંગ"},
    "packaging": {"hindi": "पैकेजिंग", "gujarati": "પેકેજિંગ"},
    "delivery": {"hindi": "डिलीवरी", "gujarati": "ડિલિવરી"},
    "music": {"hindi": "संगीत", "gujarati": "સંગીત"},
    "wifi": {"hindi": "वाई-फ़ाई", "gujarati": "વાઇ-ફાઇ"},
    "wi-fi": {"hindi": "वाई-फ़ाई", "gujarati": "વાઇ-ફાઇ"},
    "freshness": {"hindi": "ताज़गी", "gujarati": "તાજગી"},
    "fresh": {"hindi": "ताज़ा", "gujarati": "તાજું"},
    "support": {"hindi": "सहयोग", "gujarati": "સહયોગ"},
    "booking": {"hindi": "बुकिंग", "gujarati": "બુકિંગ"},
    "consultation": {"hindi": "परामर्श", "gujarati": "પરામર્શ"},
    "safety": {"hindi": "सुरक्षा", "gujarati": "સલામતી"},
    "care": {"hindi": "देखभाल", "gujarati": "સંભાળ"},
    "equipment": {"hindi": "उपकरण", "gujarati": "સાધનો"},
    "trainer": {"hindi": "ट्रेनर", "gujarati": "ટ્રેનર"},
    "faculty": {"hindi": "फैकल्टी", "gujarati": "ફેકલ્ટી"},
    "teaching": {"hindi": "शिक्षण", "gujarati": "શિક્ષણ"},
    "experience": {"hindi": "अनुभव", "gujarati": "અનુભવ"},
}

# Secondary multi-category clauses so 4+ selected categories weave naturally across two sentences.
ADDITIONAL_TOPIC_CLAUSES: Dict[int, Dict[str, Tuple[str, ...]]] = {
    5: {
        "english": (
            "The {topic} were also consistently impressive.",
            "Also really appreciated the {topic}.",
        ),
        "hindi": (
            "साथ ही {topic} भी काफी प्रभावशाली रहे।",
            "इसके अलावा {topic} ने भी अनुभव को और बेहतर बनाया।",
        ),
        "gujarati": (
            "સાથે જ {topic} પણ ઘણા પ્રભાવશાળી રહ્યા.",
            "આ ઉપરાંત {topic}થી પણ મુલાકાત વધુ યાદગાર બની.",
        ),
    },
    4: {
        "english": (
            "The {topic} also added nicely to the visit.",
            "Good attention to {topic} as well.",
        ),
        "hindi": (
            "साथ ही {topic} का स्तर भी अच्छा रहा।",
            "इसके अलावा {topic} भी संतोषजनक रहे।",
        ),
        "gujarati": (
            "સાથે જ {topic} પણ સારા રહ્યા.",
            "આ ઉપરાંત {topic} અંગે પણ સંતોષ રહ્યો.",
        ),
    },
    3: {
        "english": (
            "The {topic} were fairly balanced as well.",
            "As for {topic}, those parts felt average too.",
        ),
        "hindi": (
            "साथ ही {topic} का अनुभव भी सामान्य रहा।",
            "इसके अलावा {topic} भी ठीक-ठाक रहे।",
        ),
        "gujarati": (
            "સાથે જ {topic}નો અનુભવ પણ સામાન્ય રહ્યો.",
            "આ ઉપરાંત {topic} પણ ઠીક-ઠાક રહ્યા.",
        ),
    },
    2: {
        "english": (
            "The {topic} also needed closer attention.",
            "Expectations around {topic} were not met either.",
        ),
        "hindi": (
            "साथ ही {topic} पर भी बेहतर ध्यान देने की ज़रूरत रही।",
            "इसके अलावा {topic} भी उम्मीद के अनुसार नहीं रहे।",
        ),
        "gujarati": (
            "સાથે જ {topic} પર પણ વધુ ધ્યાન આપવાની જરૂર રહી.",
            "આ ઉપરાંત {topic} પણ અપેક્ષા મુજબ રહ્યા નહીં.",
        ),
    },
    1: {
        "english": (
            "The {topic} also require urgent improvement.",
            "Very dissatisfied with the {topic} as well.",
        ),
        "hindi": (
            "साथ ही {topic} में भी तुरंत सुधार की ज़रूरत है।",
            "इसके अलावा {topic} का स्तर भी निराशाजनक रहा।",
        ),
        "gujarati": (
            "સાથે જ {topic}માં પણ તાત્કાલિક સુધારો જરૂરી છે.",
            "આ ઉપરાંત {topic} અંગે પણ નિરાશાજનક અનુભવ રહ્યો.",
        ),
    },
}
