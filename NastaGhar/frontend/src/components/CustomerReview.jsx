import { useState, useEffect, useRef } from 'react';
import RestaurantWorld from './RestaurantWorld';
import TemplateRenderer from '../templates/TemplateRenderer';
import { apiFetch } from '../lib/api';

// ─── NASTA GHAR BRAND CONSTANTS ──────────────────────────────────────────────
const BRAND = {
  name: 'Nasta Ghar',
  googleMapUrl:
    'https://search.google.com/local/writereview?placeid=ChIJZeK7NwDLWTkR1pOxt51jLro',
};

const DEFAULT_TOPICS = [
  { label: 'Breakfast', icon: '🍳' },
  { label: 'Chai & Tea', icon: '☕' },
  { label: 'Snacks', icon: '🥪' },
  { label: 'Taste & Flavour', icon: '😋' },
  { label: 'Friendly Staff', icon: '😊' },
  { label: 'Cleanliness', icon: '✨' },
  { label: 'Value for Money', icon: '💰' },
  { label: 'Quick Service', icon: '⚡' },
];

const detectBrowserLanguage = () => {
  try {
    const browserLangs = Array.isArray(navigator?.languages) && navigator.languages.length > 0
      ? navigator.languages
      : [navigator?.language || ''];
    for (const lang of browserLangs) {
      if (!lang) continue;
      const l = String(lang).toLowerCase().trim();
      if (l.startsWith('gu')) return 'gujarati';
      if (l.startsWith('hi')) return 'hindi';
      if (l.startsWith('en')) return 'english';
    }
  } catch {
    // Restricted environment fallback
  }
  return 'english';
};

const getLanguageLabel = (l) => {
  if (l === 'hindi') return 'हिन्दी';
  if (l === 'gujarati') return 'ગુજરાતી';
  return 'English';
};

const APPROVED_GOOGLE_HOSTS = [
  'search.google.com',
  'maps.google.com',
  'www.google.com',
  'google.com',
  'g.page',
  'maps.app.goo.gl',
  'goo.gl',
];

export const isSafeGoogleUrl = (url) => {
  if (!url || typeof url !== 'string') return false;
  try {
    const parsed = new URL(url.trim());
    if (parsed.protocol !== 'https:') return false;
    if (parsed.username || parsed.password) return false;
    if (parsed.port && parsed.port !== '443') return false;
    return APPROVED_GOOGLE_HOSTS.includes(parsed.hostname.toLowerCase());
  } catch {
    return false;
  }
};

export const getStyleLabel = (focus, lang) => {
  const f = String(focus || '').toLowerCase();
  const l = (lang || 'english').toLowerCase();
  if (l.includes('guj')) {
    if (f.includes('short') || f.includes('ટૂંકું')) return 'ટૂંકું અને સ્વાભાવિક';
    if (f.includes('detail') || f.includes('વિગતવાર')) return 'વિગતવાર અને અભિવ્યક્તિપૂર્ણ';
    if (f.includes('simple') || f.includes('person') || f.includes('સરળ')) return 'સરળ અને વ્યક્તિગત';
    return focus || 'વિકલ્પ';
  }
  if (l.includes('hin')) {
    if (f.includes('short') || f.includes('छोटा')) return 'छोटा और स्वाभाविक';
    if (f.includes('detail') || f.includes('विस्तृत')) return 'विस्तृत और स्पष्ट';
    if (f.includes('simple') || f.includes('person') || f.includes('सरल')) return 'सरल और व्यक्तिगत';
    return focus || 'विकल्प';
  }
  if (f.includes('short')) return 'Short & Natural';
  if (f.includes('detail')) return 'Detailed & Expressive';
  if (f.includes('simple') || f.includes('person')) return 'Simple & Personal';
  return focus || 'Option';
};

export const TOPIC_TRANSLATIONS = {
  gujarati: {
    'Breakfast': 'નાસ્તો',
    'Chai & Tea': 'ચા અને પીણાં',
    'Chai & Beverages': 'ચા અને પીણાં',
    'Snacks': 'ફરસાણ અને સ્નેક્સ',
    'Taste & Flavour': 'સ્વાદ અને ગુણવત્તા',
    'Friendly Staff': 'સ્ટાફનો વ્યવહાર',
    'Cleanliness': 'સ્વચ્છતા',
    'Value for Money': 'વાજબી ભાવ',
    'Quick Service': 'ઝડપી સર્વિસ',
    'Service Speed': 'ઝડપી સર્વિસ',
    'Staff Hospitality': 'સ્ટાફનો વ્યવહાર',
    'Food Quality': 'ભોજનની ગુણવત્તા',
    'Ambiance & Seating': 'વાતાવરણ અને બેઠક વ્યવસ્થા',
    'Ambience & Seating': 'વાતાવરણ અને બેઠક વ્યવસ્થા',
    'Chai / Coffee': 'ચા અને કૉફી',
    'Coffee': 'કૉફી',
    'Tea': 'ચા',
    'Chai': 'ચા',
    'Freshness': 'તાજગી',
    'Taste': 'સ્વાદ',
    'Service': 'સર્વિસ',
    'Food & Taste': 'ભોજન અને સ્વાદ',
    'Ambience': 'વાતાવરણ',
    'Ambiance': 'વાતાવરણ',
    'Sitting Area': 'બેઠક વ્યવસ્થા',
    'Room Cleanliness': 'રૂમની સ્વચ્છતા',
    'Check-in Experience': 'ચેક-ઇન અનુભવ',
    'Bed Comfort': 'બેડની આરામદાયકતા',
    'Breakfast & Dining': 'નાસ્તો અને ડાઇનિંગ',
    'Amenities & Wi-Fi': 'સુવિધાઓ અને વાઇ-ફાઇ',
    'Quiet & Restful Stay': 'શાંત અને આરામદાયક રોકાણ',
    'Equipment Variety & Quality': 'સાધનોની વિવિધતા અને ગુણવત્તા',
    'Trainer Guidance': 'ટ્રેનરનું માર્ગદર્શન',
    'Gym Cleanliness': 'જિમની સ્વચ્છતા',
    'Locker Rooms & Showers': 'લૉકર રૂમ અને શૉવર',
    'Atmosphere & Music': 'વાતાવરણ અને સંગીત',
    'Crowd Management': 'ભીડ વ્યવસ્થાપન',
    'Membership Value': 'મેમ્બરશિપનું મૂલ્ય',
    'Stylist & Therapist Skill': 'સ્ટાઇલિસ્ટ અને થેરાપિસ્ટની કુશળતા',
    'Hygiene & Sanitization': 'સ્વચ્છતા અને સેનિટાઇઝેશન',
    'Relaxing Ambience': 'આરામદાયક વાતાવરણ',
    'Service Timeliness': 'સમયસર સર્વિસ',
    'Product Quality': 'પ્રોડક્ટની ગુણવત્તા',
    'Personal Consultation': 'વ્યક્તિગત પરામર્શ',
    'Product Selection & Variety': 'પ્રોડક્ટ પસંદગી અને વિવિધતા',
    'Staff Helpfulness': 'સ્ટાફની મદદ',
    'Store Cleanliness & Layout': 'સ્ટોરની સ્વચ્છતા અને ગોઠવણ',
    'Billing Speed & Checkout': 'ઝડપી બિલિંગ અને ચેકઆઉટ',
    'Fair Pricing & Offers': 'વાજબી કિંમત અને ઑફર્સ',
    'Return & Exchange Ease': 'રિટર્ન અને એક્સચેન્જની સરળતા',
    'Repair & Workmanship Quality': 'રિપેર અને કામની ગુણવત્તા',
    'Turnaround Time': 'સમયસર કામ પૂર્ણ થવું',
    'Transparent Estimate & Billing': 'પારદર્શક અંદાજ અને બિલિંગ',
    'Advisor Professionalism': 'સલાહકારની વ્યાવસાયિકતા',
    'Facility Cleanliness & Lounge': 'સુવિધાની સ્વચ્છતા અને લાઉન્જ',
    'Vehicle Handover Inspection': 'વાહન હેન્ડઓવર તપાસ',
    'Faculty Expertise & Teaching': 'ફેકલ્ટીની નિપુણતા અને શિક્ષણ',
    'Doubt Resolution Support': 'શંકા નિવારણ સહાય',
    'Study Material Quality': 'અભ્યાસ સામગ્રીની ગુણવત્તા',
    'Classroom Infrastructure': 'ક્લાસરૂમની સુવિધા',
    'Student Progress Tracking': 'વિદ્યાર્થી પ્રગતિ ટ્રેકિંગ',
    'Administrative Courtesy': 'વહીવટી સૌજન્ય',
    'Venue Ambience & Decor': 'વેન્યુ વાતાવરણ અને સજાવટ',
    'Event Coordination & Management': 'ઇવેન્ટ સંચાલન અને વ્યવસ્થા',
    'Catering & Food Quality': 'કેટરિંગ અને ભોજનની ગુણવત્તા',
    'Sound, Lighting & AV Setup': 'સાઉન્ડ, લાઇટિંગ અને એવી સેટઅપ',
    'Valet & Parking Convenience': 'વેલે અને પાર્કિંગ સુવિધા',
    'Cleanliness & Restrooms': 'સ્વચ્છતા અને વૉશરૂમ',
    'Itinerary Execution & Planning': 'પ્રવાસ આયોજન અને અમલ',
    'Tour Guide Knowledge': 'ટૂર ગાઇડનું જ્ઞાન',
    'Vehicle & Transport Comfort': 'વાહન અને મુસાફરીનો આરામ',
    'Hotel & Stay Arrangements': 'હોટેલ અને રોકાણની વ્યવસ્થા',
    'Communication & Promptness': 'સંવાદ અને સમયસરતા',
    'Safety & Care': 'સલામતી અને સંભાળ',
    'Doctor Demeanor & Empathy': 'ડૉક્ટરનો વ્યવહાર અને સહાનુભૂતિ',
    'Waiting Time Management': 'પ્રતીક્ષા સમય વ્યવસ્થાપન',
    'Clinic Cleanliness & Hygiene': 'ક્લિનિકની સ્વચ્છતા',
    'Staff Courteousness': 'સ્ટાફનું વિનમ્ર વર્તન',
    'Appointment Booking Ease': 'અપોઇન્ટમેન્ટ બુકિંગની સરળતા',
    'Clear Explanations': 'સ્પષ્ટ સમજૂતી',
    'Service Quality': 'સર્વિસની ગુણવત્તા',
    'Promptness & Timeliness': 'ઝડપ અને સમયસરતા',
    'Cleanliness & Organization': 'સ્વચ્છતા અને વ્યવસ્થા',
    'Overall Experience': 'એકંદર અનુભવ',
  },
  hindi: {
    'Breakfast': 'नाश्ता',
    'Chai & Tea': 'चाय और पेय',
    'Chai & Beverages': 'चाय और पेय',
    'Snacks': 'नाश्ता और स्नैक्स',
    'Taste & Flavour': 'स्वाद और गुणवत्ता',
    'Friendly Staff': 'मिलनसार स्टाफ',
    'Cleanliness': 'साफ़-सफ़ाई',
    'Value for Money': 'किफ़ायती दाम',
    'Quick Service': 'तेज़ सर्विस',
    'Service Speed': 'तेज़ सर्विस',
    'Staff Hospitality': 'स्टाफ का व्यवहार',
    'Food Quality': 'भोजन की गुणवत्ता',
    'Ambiance & Seating': 'माहौल और बैठक व्यवस्था',
    'Ambience & Seating': 'माहौल और बैठक व्यवस्था',
    'Chai / Coffee': 'चाय और कॉफ़ी',
    'Coffee': 'कॉफ़ी',
    'Tea': 'चाय',
    'Chai': 'चाय',
    'Freshness': 'ताज़गी',
    'Taste': 'स्वाद',
    'Service': 'सर्विस',
    'Food & Taste': 'खाना और स्वाद',
    'Ambience': 'माहौल',
    'Ambiance': 'माहौल',
    'Sitting Area': 'बैठक व्यवस्था',
    'Room Cleanliness': 'कमरे की साफ़-सफ़ाई',
    'Check-in Experience': 'चेक-इन अनुभव',
    'Bed Comfort': 'बिस्तर का आराम',
    'Breakfast & Dining': 'नाश्ता और डाइनिंग',
    'Amenities & Wi-Fi': 'सुविधाएँ और वाई-फ़ाई',
    'Quiet & Restful Stay': 'शांत और आरामदायक स्टे',
    'Equipment Variety & Quality': 'उपकरण की विविधता और गुणवत्ता',
    'Trainer Guidance': 'ट्रेनर का मार्गदर्शन',
    'Gym Cleanliness': 'जिम की साफ़-सफ़ाई',
    'Locker Rooms & Showers': 'लॉकर रूम और शावर',
    'Atmosphere & Music': 'माहौल और संगीत',
    'Crowd Management': 'भीड़ प्रबंधन',
    'Membership Value': 'मेंबरशिप का मूल्य',
    'Stylist & Therapist Skill': 'स्टाइलिस्ट और थेरेपिस्ट कौशल',
    'Hygiene & Sanitization': 'स्वच्छता और सैनिटाइज़ेशन',
    'Relaxing Ambience': 'सुकून भरा माहौल',
    'Service Timeliness': 'समय पर सर्विस',
    'Product Quality': 'उत्पाद की गुणवत्ता',
    'Personal Consultation': 'व्यक्तिगत परामर्श',
    'Product Selection & Variety': 'उत्पाद चयन और विविधता',
    'Staff Helpfulness': 'स्टाफ की मदद',
    'Store Cleanliness & Layout': 'स्टोर की सफ़ाई और व्यवस्था',
    'Billing Speed & Checkout': 'तेज़ बिलिंग और चेकआउट',
    'Fair Pricing & Offers': 'उचित मूल्य और ऑफ़र',
    'Return & Exchange Ease': 'रिटर्न और एक्सचेंज की सुविधा',
    'Repair & Workmanship Quality': 'मरम्मत और कार्य की गुणवत्ता',
    'Turnaround Time': 'समय पर डिलीवरी',
    'Transparent Estimate & Billing': 'पारदर्शी अनुमान और बिलिंग',
    'Advisor Professionalism': 'सलाहकार की पेशेवर कार्यशैली',
    'Facility Cleanliness & Lounge': 'सुविधा की सफ़ाई और लाउंज',
    'Vehicle Handover Inspection': 'वाहन हैंडओवर जांच',
    'Faculty Expertise & Teaching': 'फैकल्टी विशेषज्ञता और शिक्षण',
    'Doubt Resolution Support': 'संदेह समाधान सहायता',
    'Study Material Quality': 'अध्ययन सामग्री की गुणवत्ता',
    'Classroom Infrastructure': 'क्लासरूम सुविधाएँ',
    'Student Progress Tracking': 'छात्र प्रगति समीक्षा',
    'Administrative Courtesy': 'प्रशासनिक सहयोग',
    'Venue Ambience & Decor': 'वेन्यू माहौल और सजावट',
    'Event Coordination & Management': 'इवेंट समन्वय और प्रबंधन',
    'Catering & Food Quality': 'कैटरिंग और भोजन गुणवत्ता',
    'Sound, Lighting & AV Setup': 'साउंड, लाइटिंग और एवी सेटअप',
    'Valet & Parking Convenience': 'वैले और पार्किंग सुविधा',
    'Cleanliness & Restrooms': 'साफ़-सफ़ाई और वॉशरूम',
    'Itinerary Execution & Planning': 'यात्रा कार्यक्रम और योजना',
    'Tour Guide Knowledge': 'टूर गाइड की जानकारी',
    'Vehicle & Transport Comfort': 'वाहन और यात्रा आराम',
    'Hotel & Stay Arrangements': 'होटल और ठहरने की व्यवस्था',
    'Communication & Promptness': 'संवाद और तत्परता',
    'Safety & Care': 'सुरक्षा और देखभाल',
    'Doctor Demeanor & Empathy': 'डॉक्टर का व्यवहार और संवेदनशीलता',
    'Waiting Time Management': 'प्रतीक्षा समय प्रबंधन',
    'Clinic Cleanliness & Hygiene': 'क्लिनिक की साफ़-सफ़ाई और स्वच्छता',
    'Staff Courteousness': 'स्टाफ का विनम्र व्यवहार',
    'Appointment Booking Ease': 'अपॉइंटमेंट बुकिंग की आसानी',
    'Clear Explanations': 'स्पष्ट जानकारी',
    'Service Quality': 'सर्विस की गुणवत्ता',
    'Promptness & Timeliness': 'तत्परता और समयबद्धता',
    'Cleanliness & Organization': 'साफ़-सफ़ाई और व्यवस्था',
    'Overall Experience': 'कुल अनुभव',
  },
};

const TOPIC_TOKEN_GLOSSARY = {
  hindi: {
    food: 'भोजन', quality: 'गुणवत्ता', taste: 'स्वाद', coffee: 'कॉफ़ी', chai: 'चाय', tea: 'चाय',
    breakfast: 'नाश्ता', snacks: 'स्नैक्स', service: 'सर्विस', staff: 'स्टाफ', friendliness: 'व्यवहार',
    cleanliness: 'साफ़-सफ़ाई', hygiene: 'स्वच्छता', ambience: 'माहौल', ambiance: 'माहौल',
    seating: 'बैठक व्यवस्था', sitting: 'बैठक', value: 'किफ़ायत', price: 'मूल्य', parking: 'पार्किंग',
    room: 'कमरा', stay: 'स्टे', comfort: 'आराम', wifi: 'वाई-फ़ाई', 'wi-fi': 'वाई-फ़ाई',
    freshness: 'ताज़गी', billing: 'बिलिंग', speed: 'गति', quick: 'तेज़', poolside: 'पूलसाइड', dining: 'डाइनिंग',
  },
  gujarati: {
    food: 'ભોજન', quality: 'ગુણવત્તા', taste: 'સ્વાદ', coffee: 'કૉફી', chai: 'ચા', tea: 'ચા',
    breakfast: 'નાસ્તો', snacks: 'સ્નેક્સ', service: 'સર્વિસ', staff: 'સ્ટાફ',
    cleanliness: 'સ્વચ્છતા', hygiene: 'સ્વચ્છતા', ambience: 'વાતાવરણ', ambiance: 'વાતાવરણ',
    seating: 'બેઠક વ્યવસ્થા', sitting: 'બેઠક', value: 'વાજબીપણું', price: 'ભાવ', parking: 'પાર્કિંગ',
    room: 'રૂમ', stay: 'રોકાણ', comfort: 'આરામ', wifi: 'વાઇ-ફાઇ', 'wi-fi': 'વાઇ-ફાઇ',
    freshness: 'તાજગી', billing: 'બિલિંગ', speed: 'ઝડપ', quick: 'ઝડપી', poolside: 'પૂલસાઇડ', dining: 'ડાઇનિંગ',
  },
};

export const getLocalizedTopic = (label, lang) => {
  const clean = String(label || '').replace(/\s+/g, ' ').trim();
  if (!clean) return '';
  const l = (lang || 'english').toLowerCase();
  const normLang = l.includes('guj') ? 'gujarati' : (l.includes('hin') ? 'hindi' : 'english');
  if (normLang === 'english') {
    return clean
      .split(' ')
      .map((w) => (w.toLowerCase() === 'wi-fi' || w.toLowerCase() === 'wifi' ? 'Wi-Fi' : ((w === w.toUpperCase() && w.length <= 4) || w === '&' || w === '/' ? w : w.toLowerCase())))
      .join(' ');
  }
  const exactMap = TOPIC_TRANSLATIONS[normLang];
  if (exactMap[clean]) return exactMap[clean];
  const low = clean.toLowerCase();
  const matchedEntry = Object.entries(exactMap).find(([k]) => k.toLowerCase() === low);
  if (matchedEntry) return matchedEntry[1];

  const conj = normLang === 'hindi' ? ' और ' : ' અને ';
  if (clean.includes('&') || clean.includes('/')) {
    const parts = clean.split(/\s*(?:&|\/)\s*/).filter(Boolean);
    if (parts.length > 1) {
      return parts.map((p) => getLocalizedTopic(p, normLang)).join(conj);
    }
  }
  const glossary = TOPIC_TOKEN_GLOSSARY[normLang];
  let translatedAny = false;
  const toks = clean.split(/\s+/).map((tok) => {
    const tLow = tok.toLowerCase();
    if (tLow === 'and' || tLow === '&') return conj.trim();
    if (['for', 'of', 'the', 'with', 'in', 'area'].includes(tLow)) return '';
    if (glossary[tLow]) {
      translatedAny = true;
      return glossary[tLow];
    }
    return tok;
  }).filter(Boolean);
  return translatedAny ? toks.join(' ') : clean;
};

// ─── COMPREHENSIVE UI LOCALIZATION DICTIONARY ─────────────────────────────────
export const UI_STRINGS = {
  english: {
    howWasVisit: 'How was your visit?',
    tapStar: 'Tap a star to rate your experience',
    continueBtn: 'Continue →',
    ratings: {
      5: { text: 'Loved it!', emoji: '🤩' },
      4: { text: 'Really good', emoji: '😊' },
      3: { text: 'It was okay', emoji: '🙂' },
      2: { text: 'Disappointed', emoji: '😕' },
      1: { text: 'Not good', emoji: '😞' },
    },
    whatStoodOut: 'What stood out?',
    pickMatched: 'Pick anything that matched your visit',
    nothingSpecific: 'Nothing specific',
    personalNote: 'Personal note',
    optional: 'optional',
    notePlaceholder: 'e.g. The poha was absolutely perfect! 😋',
    reviewIdeas: 'Review ideas',
    tapFavourite: 'Tap your favourite to copy & open Google Review',
    refiningIdeas: 'Refining ideas...',
    useThisReview: 'Use this review →',
    writeOwn: '✍️ Write my own review',
    writeTitle: 'Write your review',
    chars: 'chars',
    writeSub: "Edit anything before posting — it's your words!",
    makeNatural: '✨ Make it more natural',
    refiningNatural: '✨ Refining...',
    backToIdeas: '← Back to review ideas',
    googleNotice: "Your words, your review. Paste the copy into Google and post it yourself.",
    copyAndOpenGoogle: 'Copy & open Google Review',
    privatePromptGood: 'Want to tell us privately? ',
    privatePromptBad: 'Want to tell the team what could have been better? ',
    sendPrivateNote: 'Send private note',
    directNoteTo: 'Direct note to',
    sharePrivately: "Share anything you'd like our team to know privately.",
    feedbackPlaceholder: 'Share your thoughts, suggestions, or anything else...',
    contactPlaceholder: 'Your name or contact (optional)',
    sendToTeam: 'Send to Team',
    sending: 'Sending...',
    cancel: 'Cancel',
    close: 'Close',
    thankYou: 'Thank you!',
    feedbackSentMsg: 'Your message has been sent directly to the team.',
    errorRefresh: 'Could not refresh live suggestions. You can retry or write your own review.',
    preparingQueue: 'Preparing your review... This may take a moment.',
    overloadMsg: "We're receiving more requests than usual. Please try again.",
    retry: '🔄 Retry',
    retrying: 'Retrying...',
    cookieMsg: 'Your review is copied when you choose it. Paste it into Google and submit it yourself.',
    gotIt: 'Got it ✓',
  },
  hindi: {
    howWasVisit: 'आपका अनुभव कैसा रहा?',
    tapStar: 'अपने अनुभव के अनुसार स्टार चुनें',
    continueBtn: 'आगे बढ़ें →',
    ratings: {
      5: { text: 'बहुत पसंद आया!', emoji: '🤩' },
      4: { text: 'काफी अच्छा लगा', emoji: '😊' },
      3: { text: 'ठीक-ठाक रहा', emoji: '🙂' },
      2: { text: 'खास नहीं था', emoji: '😕' },
      1: { text: 'अच्छा नहीं लगा', emoji: '😞' },
    },
    whatStoodOut: 'क्या सबसे अच्छा लगा?',
    pickMatched: 'जो आपकी विज़िट में अच्छा रहा उसे चुनें',
    nothingSpecific: 'कुछ खास नहीं',
    personalNote: 'व्यक्तिगत नोट',
    optional: 'वैकल्पिक',
    notePlaceholder: 'जैसे कि: पोहा बहुत ही स्वादिष्ट था! 😋',
    reviewIdeas: 'समीक्षा के सुझाव',
    tapFavourite: 'पसंदीदा समीक्षा चुनें और गूगल रिव्यू खोलें',
    refiningIdeas: 'सुझाव तैयार हो रहे हैं...',
    useThisReview: 'यह समीक्षा इस्तेमाल करें →',
    writeOwn: '✍️ अपनी खुद की समीक्षा लिखें',
    writeTitle: 'अपनी समीक्षा लिखें',
    chars: 'अक्षर',
    writeSub: 'पोस्ट करने से पहले कुछ भी बदल सकते हैं — यह आपके अपने शब्द हैं!',
    makeNatural: '✨ और स्वाभाविक बनाएं',
    refiningNatural: '✨ सुधार जारी है...',
    backToIdeas: '← वापस सुझावों पर जाएं',
    googleNotice: 'आपकी समीक्षा, आपके शब्द। गूगल पर पेस्ट करके खुद पोस्ट करें।',
    copyAndOpenGoogle: 'कॉपी करें और गूगल रिव्यू खोलें',
    privatePromptGood: 'क्या हमें निजी तौर पर कुछ बताना चाहते हैं? ',
    privatePromptBad: 'क्या टीम को बताना चाहते हैं कि क्या बेहतर हो सकता था? ',
    sendPrivateNote: 'निजी नोट भेजें',
    directNoteTo: 'सीधा संदेश:',
    sharePrivately: 'आप हमारी टीम से निजी तौर पर कुछ भी साझा कर सकते हैं।',
    feedbackPlaceholder: 'अपने विचार, सुझाव या प्रतिक्रिया यहाँ लिखें...',
    contactPlaceholder: 'आपका नाम या संपर्क (वैकल्पिक)',
    sendToTeam: 'टीम को भेजें',
    sending: 'भेजा जा रहा है...',
    cancel: 'रद्द करें',
    close: 'बंद करें',
    thankYou: 'धन्यवाद!',
    feedbackSentMsg: 'आपका संदेश सीधे टीम तक पहुँच गया है।',
    errorRefresh: 'लाइव सुझाव लोड नहीं हो सके। दोबारा कोशिश करें या अपनी समीक्षा लिखें।',
    preparingQueue: 'आपकी समीक्षा तैयार हो रही है... कृपया थोड़ा इंतजार करें।',
    overloadMsg: 'अभी सामान्य से अधिक अनुरोध आ रहे हैं। कृपया पुनः प्रयास करें।',
    retry: '🔄 दोबारा कोशिश करें',
    retrying: 'प्रयास जारी है...',
    cookieMsg: 'समीक्षा चुनने पर क्लिपबोर्ड पर कॉपी हो जाएगी। गूगल पर पेस्ट करके सबमिट करें।',
    gotIt: 'समझ गया ✓',
  },
  gujarati: {
    howWasVisit: 'તમારો અનુભવ કેવો રહ્યો?',
    tapStar: 'તમારા અનુભવ મુજબ સ્ટાર પસંદ કરો',
    continueBtn: 'આગળ વધો →',
    ratings: {
      5: { text: 'ખૂબ જ સરસ!', emoji: '🤩' },
      4: { text: 'ખૂબ ગમ્યું', emoji: '😊' },
      3: { text: 'ઠીક-ઠાક રહ્યું', emoji: '🙂' },
      2: { text: 'ખાસ ન હતું', emoji: '😕' },
      1: { text: 'સંતોષ ન થયો', emoji: '😞' },
    },
    whatStoodOut: 'શું સૌથી વધુ ગમ્યું?',
    pickMatched: 'તમારી મુલાકાત સાથે મેળ ખાતી બાબતો પસંદ કરો',
    nothingSpecific: 'ખાસ કંઈ નહીં',
    personalNote: 'વ્યક્તિગત નોંધ',
    optional: 'વૈકલ્પિક',
    notePlaceholder: 'જેમ કે: પૌંઆ ખૂબ જ સ્વાદિષ્ટ હતા! 😋',
    reviewIdeas: 'સમીક્ષાના સૂચનો',
    tapFavourite: 'તમારા મનપસંદ રિવ્યુ પર ટૅપ કરીને ગૂગલ રિવ્યુ ખોલો',
    refiningIdeas: 'સૂચનો તૈયાર થઈ રહ્યા છે...',
    useThisReview: 'આ સમીક્ષા વાપરો →',
    writeOwn: '✍️ તમારી પોતાની સમીક્ષા લખો',
    writeTitle: 'તમારી સમીક્ષા લખો',
    chars: 'અક્ષરો',
    writeSub: 'પોસ્ટ કરતાં પહેલાં કંઈ પણ બદલી શકો છો — આ તમારા પોતાના શબ્દો છે!',
    makeNatural: '✨ વધુ સ્વાભાવિક બનાવો',
    refiningNatural: '✨ સુધારી રહ્યા છીએ...',
    backToIdeas: '← પાછા સૂચનો પર જાઓ',
    googleNotice: 'તમારી સમીક્ષા, તમારા શબ્દો. ગૂગલ પર પેસ્ટ કરીને જાતે પોસ્ટ કરો.',
    copyAndOpenGoogle: 'કૉપિ કરીને ગૂગલ રિવ્યુ ખોલો',
    privatePromptGood: 'શું અમને ખાનગીમાં કંઈ જણાવવા માંગો છો? ',
    privatePromptBad: 'શું ટીમ સાથે શેર કરવા માંગો છો કે શું વધુ સારું થઈ શક્યું હોત? ',
    sendPrivateNote: 'ખાનગી નોંધ મોકલો',
    directNoteTo: 'સીધી નોંધ:',
    sharePrivately: 'તમે અમારી ટીમ સાથે ખાનગીમાં કંઈ પણ શેર કરી શકો છો.',
    feedbackPlaceholder: 'તમારા વિચારો, સૂચનો કે અન્ય કોઈ બાબત અહીં લખો...',
    contactPlaceholder: 'તમારું નામ અથવા સંપર્ક (વૈકલ્પિક)',
    sendToTeam: 'ટીમને મોકલો',
    sending: 'મોકલાઈ રહ્યું છે...',
    cancel: 'રદ કરો',
    close: 'બંધ કરો',
    thankYou: 'આભાર!',
    feedbackSentMsg: 'તમારો સંદેશો સીધો ટીમ સુધી પહોંચી ગયો છે.',
    errorRefresh: 'લાઇવ સૂચનો લોડ થઈ શક્યા નથી. ફરી પ્રયાસ કરો અથવા તમારી પોતાની સમીક્ષા લખો.',
    preparingQueue: 'તમારી સમીક્ષા તૈયાર થઈ રહી છે... કૃપા કરીને થોડી રાહ જુઓ.',
    overloadMsg: 'હાલ સામાન્ય કરતાં વધુ વિનંતીઓ આવી રહી છે. કૃપા કરીને ફરી પ્રયાસ કરો.',
    retry: '🔄 ફરી પ્રયાસ કરો',
    retrying: 'પ્રયાસ ચાલુ છે...',
    cookieMsg: 'સમીક્ષા પસંદ કરતાં જ ક્લિપબોર્ડ પર કૉપિ થઈ જશે. ગૂગલ પર પેસ્ટ કરીને સબમિટ કરો.',
    gotIt: 'સમજી ગયા ✓',
  },
};

// ─── DRAFT RECOVERY UTILITIES (Session & Tenant Isolated) ────────────────────
const DRAFT_MAX_AGE_MS = 2 * 60 * 60 * 1000; // 2 hours

const getDraftStorageKey = (bId) => `nastaGhar_draft_${bId || 'default'}`;

const loadDraft = (bId) => {
  try {
    const raw = sessionStorage.getItem(getDraftStorageKey(bId));
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object') return null;
    if (parsed.savedAt && Date.now() - parsed.savedAt > DRAFT_MAX_AGE_MS) {
      sessionStorage.removeItem(getDraftStorageKey(bId));
      return null;
    }
    return parsed;
  } catch {
    return null;
  }
};

const saveDraft = (bId, updates) => {
  try {
    const current = loadDraft(bId) || {};
    const merged = { ...current, ...updates, savedAt: Date.now() };
    sessionStorage.setItem(getDraftStorageKey(bId), JSON.stringify(merged));
  } catch {}
};

const clearSessionDraft = (bId) => {
  try {
    sessionStorage.removeItem(getDraftStorageKey(bId));
    sessionStorage.removeItem('nastaGharSelectedReview');
    sessionStorage.removeItem('nastaGharSelectedReviewId');
    sessionStorage.removeItem('nastaGharDraftReview');
    sessionStorage.removeItem('nastaGharSelectedRating');
    sessionStorage.removeItem('nastaGharSelectedTopics');
    sessionStorage.removeItem('nastaGharNothingSpecific');
    sessionStorage.removeItem('nastaGharPersonalNote');
    sessionStorage.removeItem('nastaGharReviewStarted');
    sessionStorage.removeItem('nastaGharClipboardCopied');
  } catch {}
};

const dedupeTopicsList = (aspects = []) => {
  const seen = new Set();
  const out = [];
  for (const raw of Array.isArray(aspects) ? aspects : []) {
    const clean = String(raw || '').replace(/\s+/g, ' ').trim();
    if (!clean) continue;
    const key = clean.toLowerCase();
    if (!seen.has(key)) {
      seen.add(key);
      out.push(clean);
    }
  }
  return out;
};

const joinLocalizedTopics = (items, normLang) => {
  if (!items.length) return '';
  if (items.length === 1) return items[0];
  if (normLang === 'hindi') {
    if (items.length === 2) return `${items[0]} और ${items[1]}`;
    return `${items.slice(0, -1).join(', ')} और ${items[items.length - 1]}`;
  }
  if (normLang === 'gujarati') {
    if (items.length === 2) return `${items[0]} અને ${items[1]}`;
    return `${items.slice(0, -1).join(', ')} અને ${items[items.length - 1]}`;
  }
  if (items.length === 2) return `${items[0]} and ${items[1]}`;
  return `${items.slice(0, -1).join(', ')}, and ${items[items.length - 1]}`;
};

const getIndustryVisitNoun = (indId = '', normLang = 'english') => {
  const id = String(indId || '').toLowerCase();
  const nouns = {
    hotel: { english: 'stay', hindi: 'स्टे', gujarati: 'રોકાણ' },
    fitness: { english: 'workout session', hindi: 'वर्कआउट सेशन', gujarati: 'વર્કઆઉટ સેશન' },
    salon: { english: 'appointment', hindi: 'अपॉइंटमेंट', gujarati: 'અપોઇન્ટમેન્ટ' },
    retail: { english: 'shopping visit', hindi: 'शॉपिंग विज़िट', gujarati: 'ખરીદીની મુલાકાત' },
    automotive: { english: 'service visit', hindi: 'सर्विस विज़िट', gujarati: 'સર્વિસ મુલાકાત' },
    education: { english: 'learning session', hindi: 'सीखने का अनुभव', gujarati: 'શીખવાનો અનુભવ' },
    events: { english: 'event experience', hindi: 'इवेंट अनुभव', gujarati: 'ઇવેન્ટ અનુભવ' },
    travel: { english: 'trip experience', hindi: 'यात्रा अनुभव', gujarati: 'પ્રવાસ અનુભવ' },
    healthcare: { english: 'clinic visit', hindi: 'क्लिनिक विज़िट', gujarati: 'ક્લિનિક મુલાકાત' },
  };
  if (nouns[id]) return nouns[id][normLang] || nouns[id].english;
  return normLang === 'hindi' ? 'विज़िट' : (normLang === 'gujarati' ? 'મુલાકાત' : 'visit');
};

// ─── STRICT GROUNDED MULTI-CATEGORY FALLBACK SUGGESTIONS ────────────────────
export const getFallbackIdeas = (r, note = '', lang = 'english', bizName = '', aspects = [], indId = '') => {
  const cleanNote = note && note.trim() ? note.trim().replace(/[.!]+$/, '') : '';
  const noteFragment = cleanNote ? ` ${cleanNote}.` : '';
  const l = (lang || 'english').toLowerCase();
  const normLang = l.includes('guj') ? 'gujarati' : (l.includes('hin') ? 'hindi' : 'english');
  const ratingNum = Math.max(1, Math.min(5, Number(r) || 5));

  // Clean business name to never show raw default_business placeholder
  let name = (bizName || '').trim();
  if (!name || name === 'default_business' || name === 'default' || name === 'nasta_ghar' || name === 'nasta-ghar') {
    if (normLang === 'gujarati') name = 'નાસ્તા ઘર';
    else if (normLang === 'hindi') name = 'नाश्ता घर';
    else name = BRAND.name;
  } else if (name === 'Nasta Ghar' || name === 'NastaGhar') {
    if (normLang === 'gujarati') name = 'નાસ્તા ઘર';
    else if (normLang === 'hindi') name = 'नाश्ता घर';
  }

  const visit = getIndustryVisitNoun(indId, normLang);
  const deduped = dedupeTopicsList(aspects);
  const localized = deduped.map((a) => getLocalizedTopic(a, normLang));
  const mid = localized.length >= 4 ? Math.ceil(localized.length / 2) : localized.length;
  const primaryTopics = joinLocalizedTopics(localized.slice(0, mid), normLang);
  const secondaryTopics = localized.length >= 4 ? joinLocalizedTopics(localized.slice(mid), normLang) : '';

  const emojiOpt1 = ratingNum >= 4 ? ' 😊' : (ratingNum === 3 ? ' 🙂' : '');
  const emojiOpt2 = ratingNum === 5 ? ' ✨' : (ratingNum === 4 ? ' 👍' : '');

  let shortText = '';
  let detailedText = '';
  let personalText = '';

  if (normLang === 'gujarati') {
    const secClause = secondaryTopics
      ? (ratingNum >= 4
        ? ` સાથે જ ${secondaryTopics} પણ સારા રહ્યા.`
        : (ratingNum === 3 ? ` સાથે જ ${secondaryTopics} પણ સામાન્ય રહ્યા.` : ` સાથે જ ${secondaryTopics} પર પણ વધુ ધ્યાન આપવાની જરૂર રહી.`))
      : '';
    if (ratingNum === 5) {
      shortText = primaryTopics
        ? `${name}માં ${visit} ખૂબ જ સરસ રહ્યો! ${primaryTopics} ખરેખર ગમ્યા.${secClause}${noteFragment}${emojiOpt1}`
        : `${name}માં ${visit} ખરેખર ખૂબ જ સરસ રહ્યો!${noteFragment}${emojiOpt1}`;
      detailedText = primaryTopics
        ? `${name} ખાતેની ${visit} ખૂબ સંતોષકારક રહી. ${primaryTopics} બાબતે અનુભવ ઉત્તમ રહ્યો.${secClause}${noteFragment} ફરીથી જરૂર મુલાકાત લઈશું.${emojiOpt2}`
        : `${name} ખાતેની ${visit} એકંદરે ખૂબ સારી રહી.${noteFragment} ફરીથી જરૂર મુલાકાત લઈશું.${emojiOpt2}`;
      personalText = primaryTopics
        ? `મને ${name}માં ${primaryTopics} ખાસ ગમ્યા.${secClause}${noteFragment} એકંદરે સરસ અનુભવ રહ્યો.${emojiOpt1}`
        : `મને ${name}ની ${visit} ખૂબ ગમી.${noteFragment} એકંદરે સરસ અનુભવ રહ્યો.${emojiOpt1}`;
    } else if (ratingNum === 4) {
      shortText = primaryTopics
        ? `${name}માં ${visit} સારો રહ્યો. ${primaryTopics} સરસ હતા.${secClause}${noteFragment}${emojiOpt2}`
        : `${name}માં ${visit} એકંદરે સારો રહ્યો.${noteFragment}${emojiOpt2}`;
      detailedText = primaryTopics
        ? `${name} ખાતે સારો અનુભવ થયો. ${primaryTopics} સારા રીતે સચવાયા.${secClause}${noteFragment} સંતોષકારક મુલાકાત રહી.${emojiOpt1}`
        : `${name} ખાતે એકંદરે સંતોષકારક ${visit} રહી.${noteFragment} સારો અનુભવ રહ્યો.${emojiOpt1}`;
      personalText = primaryTopics
        ? `મારી ${name}ની ${visit} સારી રહી. ${primaryTopics} પસંદ આવ્યા.${secClause}${noteFragment}${emojiOpt2}`
        : `મારી ${name}ની ${visit} એકંદરે સારી રહી.${noteFragment}${emojiOpt2}`;
    } else if (ratingNum === 3) {
      shortText = primaryTopics
        ? `${name}માં ${visit} સામાન્ય રહ્યો. ${primaryTopics} ઠીક હતા.${secClause}${noteFragment}${emojiOpt1}`
        : `${name}માં આજની ${visit} ઠીક-ઠાક રહી.${noteFragment}${emojiOpt1}`;
      detailedText = primaryTopics
        ? `${name}માં ${visit} સરેરાશ રહ્યો. ${primaryTopics} અંગે અનુભવ સામાન્ય રહ્યો, પણ થોડા સુધારાની જગ્યા છે.${secClause}${noteFragment}`
        : `${name}માં એકંદરે સરેરાશ ${visit} રહી.${noteFragment} થોડા સુધારાથી અનુભવ વધુ સારો બની શકે.`;
      personalText = primaryTopics
        ? `મારા માટે ${name}માં ${primaryTopics}નો અનુભવ સામાન્ય રહ્યો.${secClause}${noteFragment} ઠીક મુલાકાત રહી.${emojiOpt1}`
        : `મારા માટે ${name}ની ${visit} સામાન્ય રહી.${noteFragment}${emojiOpt1}`;
    } else if (ratingNum === 2) {
      shortText = primaryTopics
        ? `${name}માં ${visit} અપેક્ષા કરતાં ઓછો રહ્યો. ${primaryTopics} વધુ સારા હોઈ શક્યા હોત.${secClause}${noteFragment}`
        : `${name}માં આજની ${visit} અપેક્ષા મુજબ ન રહી.${noteFragment}`;
      detailedText = primaryTopics
        ? `${name}માં ${primaryTopics}થી થોડી નિરાશા થઈ.${secClause}${noteFragment} આગળ જતાં સુધારો જોવા મળે તેવી આશા.`
        : `${name}ની ${visit}થી થોડી નિરાશા થઈ.${noteFragment} વધુ ધ્યાન આપવું જરૂરી છે.`;
      personalText = primaryTopics
        ? `મને ${name}માં ${primaryTopics} અંગે વધુ સારા અનુભવની અપેક્ષા હતી.${secClause}${noteFragment}`
        : `મને ${name}માં આનાથી વધુ સારી ${visit}ની અપેક્ષા હતી.${noteFragment}`;
    } else {
      shortText = primaryTopics
        ? `${name}માં ${visit}નો અનુભવ ખરાબ રહ્યો. ${primaryTopics}થી સંતોષ ન થયો.${secClause}${noteFragment}`
        : `${name}માં આજનો અનુભવ ઘણો નિરાશાજનક રહ્યો.${noteFragment}`;
      detailedText = primaryTopics
        ? `${name} ખાતે ${primaryTopics} બાબતે અનુભવ બિલકુલ સારો રહ્યો નહીં.${secClause}${noteFragment} મોટા સુધારાની તાતી જરૂર છે.`
        : `${name} ખાતે આજની ${visit}થી બિલકુલ સંતોષ ન થયો.${noteFragment} તાત્કાલિક સુધારાની જરૂર છે.`;
      personalText = primaryTopics
        ? `આજે ${name}માં ${primaryTopics}થી ખૂબ નિરાશા થઈ.${secClause}${noteFragment}`
        : `${name}ની આજની ${visit} બિલકુલ સંતોષકારક ન રહી.${noteFragment}`;
    }
  } else if (normLang === 'hindi') {
    const secClause = secondaryTopics
      ? (ratingNum >= 4
        ? ` साथ ही ${secondaryTopics} भी काफी अच्छे रहे।`
        : (ratingNum === 3 ? ` साथ ही ${secondaryTopics} भी ठीक-ठाक रहे।` : ` साथ ही ${secondaryTopics} पर भी बेहतर ध्यान देने की ज़रूरत रही।`))
      : '';
    if (ratingNum === 5) {
      shortText = primaryTopics
        ? `${name} में ${visit} बहुत ही शानदार रहा! ${primaryTopics} वाकई बहुत पसंद आए।${secClause}${noteFragment}${emojiOpt1}`
        : `${name} में ${visit} बहुत ही अच्छा रहा!${noteFragment}${emojiOpt1}`;
      detailedText = primaryTopics
        ? `${name} में ${visit} का अनुभव बहुत बढ़िया रहा। ${primaryTopics} का स्तर काफी अच्छा लगा।${secClause}${noteFragment} ज़रूर दोबारा आना चाहेंगे।${emojiOpt2}`
        : `${name} में यह ${visit} काफी शानदार रही।${noteFragment} ज़रूर दोबारा आना चाहेंगे।${emojiOpt2}`;
      personalText = primaryTopics
        ? `व्यक्तिगत रूप से ${name} में ${primaryTopics} बहुत अच्छे लगे।${secClause}${noteFragment} बहुत बढ़िया अनुभव रहा।${emojiOpt1}`
        : `मुझे ${name} की ${visit} बहुत पसंद आई।${noteFragment} बहुत अच्छा अनुभव रहा।${emojiOpt1}`;
    } else if (ratingNum === 4) {
      shortText = primaryTopics
        ? `${name} में ${visit} अच्छा रहा। ${primaryTopics} काफी पसंद आए।${secClause}${noteFragment}${emojiOpt2}`
        : `${name} में ${visit} कुल मिलाकर अच्छा रहा।${noteFragment}${emojiOpt2}`;
      detailedText = primaryTopics
        ? `${name} का ${visit} काफी सुखद रहा। ${primaryTopics} ठीक से संभाले गए।${secClause}${noteFragment} कुल मिलाकर बढ़िया अनुभव रहा।${emojiOpt1}`
        : `${name} में एक संतोषजनक ${visit} रही।${noteFragment} अच्छा अनुभव रहा।${emojiOpt1}`;
      personalText = primaryTopics
        ? `मुझे ${name} में ${primaryTopics} अच्छे लगे।${secClause}${noteFragment} एक अच्छी ${visit} रही।${emojiOpt2}`
        : `मेरे लिए ${name} की ${visit} अच्छी रही।${noteFragment}${emojiOpt2}`;
    } else if (ratingNum === 3) {
      shortText = primaryTopics
        ? `${name} में ${visit} ठीक-ठाक रहा। ${primaryTopics} सामान्य रहे।${secClause}${noteFragment}${emojiOpt1}`
        : `${name} में आज की ${visit} सामान्य रही।${noteFragment}${emojiOpt1}`;
      detailedText = primaryTopics
        ? `${name} का ${visit} औसत रहा। ${primaryTopics} ठीक थे, पर थोड़े सुधार की गुंजाइश है।${secClause}${noteFragment}`
        : `${name} में कुल मिलाकर औसत ${visit} रही।${noteFragment} थोड़े सुधार से अनुभव बेहतर हो सकता है।`;
      personalText = primaryTopics
        ? `मेरे लिए ${name} में ${primaryTopics} का अनुभव सामान्य रहा।${secClause}${noteFragment} साधारण ${visit} रही।${emojiOpt1}`
        : `मेरे लिए ${name} की ${visit} साधारण रही।${noteFragment}${emojiOpt1}`;
    } else if (ratingNum === 2) {
      shortText = primaryTopics
        ? `${name} में ${visit} उम्मीद के मुताबिक नहीं रहा। ${primaryTopics} पर ध्यान देने की ज़रूरत थी।${secClause}${noteFragment}`
        : `${name} में आज का अनुभव उम्मीद से कम रहा।${noteFragment}`;
      detailedText = primaryTopics
        ? `${name} में ${primaryTopics} से थोड़ी निराशा हुई।${secClause}${noteFragment} उम्मीद है आगे सुधार दिखेगा।`
        : `${name} की ${visit} से थोड़ी निराशा हुई।${noteFragment} सुधार की ज़रूरत है।`;
      personalText = primaryTopics
        ? `मुझे ${name} में ${primaryTopics} से बेहतर अनुभव की उम्मीद थी।${secClause}${noteFragment}`
        : `मुझे ${name} में इससे बेहतर ${visit} की उम्मीद थी।${noteFragment}`;
    } else {
      shortText = primaryTopics
        ? `${name} में ${visit} का अनुभव काफी खराब रहा। ${primaryTopics} से संतुष्ट नहीं हुए।${secClause}${noteFragment}`
        : `${name} में आज का अनुभव बहुत निराशाजनक रहा।${noteFragment}`;
      detailedText = primaryTopics
        ? `${name} में ${primaryTopics} का स्तर बिल्कुल संतोषजनक नहीं रहा।${secClause}${noteFragment} बड़े सुधार की सख्त ज़रूरत है।`
        : `${name} की आज की ${visit} से बिल्कुल संतुष्ट नहीं हुए।${noteFragment} तुरंत सुधार आवश्यक है।`;
      personalText = primaryTopics
        ? `आज ${name} में ${primaryTopics} को लेकर काफी निराशा हुई।${secClause}${noteFragment}`
        : `${name} में आज की ${visit} बिल्कुल अच्छी नहीं रही।${noteFragment}`;
    }
  } else {
    const secClause = secondaryTopics
      ? (ratingNum >= 4
        ? ` Also appreciated the ${secondaryTopics}.`
        : (ratingNum === 3 ? ` The ${secondaryTopics} were fairly average as well.` : ` The ${secondaryTopics} also needed better attention.`))
      : '';
    if (ratingNum === 5) {
      shortText = primaryTopics
        ? `Had a wonderful ${visit} at ${name}! The ${primaryTopics} stood out.${secClause}${noteFragment}${emojiOpt1}`
        : `Had a wonderful ${visit} at ${name}!${noteFragment}${emojiOpt1}`;
      detailedText = primaryTopics
        ? `Very pleased with my recent ${visit} at ${name}. Really appreciated the ${primaryTopics}.${secClause}${noteFragment} Would happily recommend.${emojiOpt2}`
        : `Very pleased with my recent ${visit} at ${name}.${noteFragment} Would happily recommend.${emojiOpt2}`;
      personalText = primaryTopics
        ? `Enjoyed my ${visit} at ${name}, especially the ${primaryTopics}.${secClause}${noteFragment} Great experience overall.${emojiOpt1}`
        : `Genuinely enjoyed my ${visit} at ${name}.${noteFragment} Great experience overall.${emojiOpt1}`;
    } else if (ratingNum === 4) {
      shortText = primaryTopics
        ? `Had a good ${visit} at ${name}. Pleased with the ${primaryTopics}.${secClause}${noteFragment}${emojiOpt2}`
        : `Had a good ${visit} at ${name} overall.${noteFragment}${emojiOpt2}`;
      detailedText = primaryTopics
        ? `A pleasant ${visit} at ${name}. The ${primaryTopics} were handled nicely.${secClause}${noteFragment} Happy with the experience overall.${emojiOpt1}`
        : `A pleasant and smooth ${visit} at ${name}.${noteFragment} Happy with the experience overall.${emojiOpt1}`;
      personalText = primaryTopics
        ? `My ${visit} at ${name} went well, and the ${primaryTopics} were good.${secClause}${noteFragment}${emojiOpt2}`
        : `My ${visit} at ${name} went smoothly overall.${noteFragment}${emojiOpt2}`;
    } else if (ratingNum === 3) {
      shortText = primaryTopics
        ? `Decent ${visit} at ${name}. The ${primaryTopics} felt fair overall.${secClause}${noteFragment}${emojiOpt1}`
        : `Decent ${visit} overall at ${name}.${noteFragment}${emojiOpt1}`;
      detailedText = primaryTopics
        ? `My ${visit} at ${name} was average. The ${primaryTopics} were fine, though there is room for improvement.${secClause}${noteFragment}`
        : `Overall a fair ${visit} at ${name}.${noteFragment} Worth another try if minor areas improve.`;
      personalText = primaryTopics
        ? `An okay ${visit} at ${name} across the ${primaryTopics}.${secClause}${noteFragment} Fair experience overall.${emojiOpt1}`
        : `It was a fairly average ${visit} for me at ${name}.${noteFragment}${emojiOpt1}`;
    } else if (ratingNum === 2) {
      shortText = primaryTopics
        ? `The ${visit} at ${name} fell below expectations regarding the ${primaryTopics}.${secClause}${noteFragment}`
        : `The ${visit} at ${name} fell below expectations today.${noteFragment}`;
      detailedText = primaryTopics
        ? `Somewhat disappointed with the ${primaryTopics} during my ${visit} at ${name}.${secClause}${noteFragment} Hope to see improvements next time.`
        : `Somewhat disappointed with my ${visit} at ${name}.${noteFragment} Hope to see improvements next time.`;
      personalText = primaryTopics
        ? `Expected better from the ${primaryTopics} at ${name} today.${secClause}${noteFragment}`
        : `Expected a better ${visit} at ${name} today.${noteFragment}`;
    } else {
      shortText = primaryTopics
        ? `Very disappointing ${visit} at ${name} across the ${primaryTopics}.${secClause}${noteFragment}`
        : `Very disappointing ${visit} at ${name} today.${noteFragment}`;
      detailedText = primaryTopics
        ? `Unsatisfied with the ${primaryTopics} during my ${visit} at ${name}.${secClause}${noteFragment} Significant improvements are needed.`
        : `Unsatisfied with today's ${visit} at ${name}.${noteFragment} Significant improvements are needed.`;
      personalText = primaryTopics
        ? `Really unhappy with how the ${primaryTopics} went at ${name}.${secClause}${noteFragment}`
        : `Really unhappy with today's ${visit} at ${name}.${noteFragment}`;
    }
  }

  return [
    { id: 'opt1', focus: getStyleLabel('Short & Natural', normLang), text: shortText.trim() },
    { id: 'opt2', focus: getStyleLabel('Detailed & Expressive', normLang), text: detailedText.trim() },
    { id: 'opt3', focus: getStyleLabel('Simple & Personal', normLang), text: personalText.trim() },
  ];
};

export default function CustomerReview({
  businessId = 'default_business',
  onSwitchToOwner = null,
  isPreview = false,
}) {
  const urlParams = new URLSearchParams(window.location.search);
  const tableParam = urlParams.get('table') || null;
  const isPreviewMode = isPreview || urlParams.get('preview') === 'true';

  // Automatic browser-side language detection ONLY (no manual UI, consistent across all components)
  const language = detectBrowserLanguage();
  const t = UI_STRINGS[language] || UI_STRINGS.english;

  // Custom editor view toggle (inline)
  const [showCustomEditor, setShowCustomEditor] = useState(false);
  const reviewCardRef = useRef(null);
  const editorRef = useRef(null);
  const topicsSectionRef = useRef(null);

  // Load existing session draft if valid and not expired
  const initialDraft = loadDraft(businessId);

  // Rating
  const [rating, setRating] = useState(() => (initialDraft?.rating >= 1 && initialDraft?.rating <= 5 ? initialDraft.rating : 5));
  const [hoverRating, setHoverRating] = useState(0);
  const [reviewStarted, setReviewStarted] = useState(() => Boolean(initialDraft?.reviewStarted));

  const isDefaultTenant = businessId === 'default_business' || businessId === 'nasta_ghar';
  const formatInitialName = (id) => {
    if (!id || id === 'default_business' || id === 'nasta_ghar') {
      return language === 'gujarati' ? 'નાસ્તા ઘર' : language === 'hindi' ? 'नाश्ता घर' : BRAND.name;
    }
    return id.replace(/[-_]/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
  };

  // Business Category & Dynamic Branding
  const [businessName, setBusinessName] = useState(() => (isDefaultTenant ? (language === 'gujarati' ? 'નાસ્તા ઘર' : language === 'hindi' ? 'नाश्ता घर' : BRAND.name) : formatInitialName(businessId)));
  const [primaryAccent, setPrimaryAccent] = useState('#f97316');
  const [businessDescription, setBusinessDescription] = useState('');
  const [businessCategory, setBusinessCategory] = useState(isDefaultTenant ? 'Breakfast & Snacks' : '');
  const [industryId, setIndustryId] = useState(isDefaultTenant ? 'restaurant' : '');
  const [terminology, setTerminology] = useState(null);
  const [isRestricted, setIsRestricted] = useState(false);
  const [restrictionMessage, setRestrictionMessage] = useState('');
  const [notFound, setNotFound] = useState(false);
  const [notFoundId, setNotFoundId] = useState('');
  const [templateData, setTemplateData] = useState(null);
  const [loadingConfig, setLoadingConfig] = useState(true);

  // Topics
  const [availableTopics, setAvailableTopics] = useState(isDefaultTenant ? DEFAULT_TOPICS : []);
  const [selectedTopics, setSelectedTopics] = useState(() => (Array.isArray(initialDraft?.selectedTopics) ? initialDraft.selectedTopics : (isDefaultTenant ? ['Breakfast', 'Chai & Tea'] : [])));
  const [nothingSpecific, setNothingSpecific] = useState(() => Boolean(initialDraft?.nothingSpecific));
  const [personalNote, setPersonalNote] = useState(() => initialDraft?.personalNote || '');

  // Keep Google Maps pointed at the restaurant's selected destination.
  const [googleReviewUrl, setGoogleReviewUrl] = useState(BRAND.googleMapUrl);

  // Ideas initialized with fallback ideas (no empty screen, instant feedback)
  const [ideas, setIdeas] = useState(() => getFallbackIdeas(
    rating,
    personalNote,
    language,
    isDefaultTenant ? BRAND.name : formatInitialName(businessId),
    nothingSpecific ? [] : (Array.isArray(initialDraft?.selectedTopics) ? initialDraft.selectedTopics : (isDefaultTenant ? ['Breakfast', 'Chai & Tea'] : [])),
    isDefaultTenant ? 'restaurant' : ''
  ));
  const [loadingIdeas, setLoadingIdeas] = useState(false);
  const [ideasError, setIdeasError] = useState(false);
  const [ideasOverloaded, setIdeasOverloaded] = useState(false);
  const isFetchingIdeasRef = useRef(false);
  const latestIdeasRequestIdRef = useRef(0);
  const latestGenerateRequestIdRef = useRef(0);
  const isDraftManuallyEditedRef = useRef(false);
  const [selectedIdeaId, setSelectedIdeaId] = useState(() => initialDraft?.selectedIdeaId || null);
  const fetchIdeasDebounceRef = useRef(null);

  // Editor
  const [draftReview, setDraftReview] = useState(() => initialDraft?.draftReview || '');
  const [draftWarnings, setDraftWarnings] = useState([]);
  const [isRegenerating, setIsRegenerating] = useState(false);
  const [generateOverloaded, setGenerateOverloaded] = useState(false);
  const [showQueueWaitBanner, setShowQueueWaitBanner] = useState(false);

  useEffect(() => {
    if (!loadingIdeas && !isRegenerating) {
      setShowQueueWaitBanner(false);
      return;
    }
    const timer = setTimeout(() => {
      if (!isSessionExpiredRef.current) setShowQueueWaitBanner(true);
    }, 220);
    return () => clearTimeout(timer);
  }, [loadingIdeas, isRegenerating]);

  // Customer Session & CSTO (240-second absolute TTL & in-memory token)
  const [isSessionExpired, setIsSessionExpired] = useState(false);
  const [sessionExpiresAt, setSessionExpiresAt] = useState(null);
  const [customerSessionToken, setCustomerSessionToken] = useState('');
  const sessionTimerRef = useRef(null);
  const sessionTimingRef = useRef(null); // { ttlSeconds, wallStartMs, perfStartMs }
  const isSessionExpiredRef = useRef(false);
  const bootstrapPromiseRef = useRef(null); // { key, promise } for React StrictMode deduplication
  const ideasAbortRef = useRef(null);
  const generateAbortRef = useRef(null);
  const feedbackAbortRef = useRef(null);
  const hasTriggeredReloadRef = useRef(false);

  const isDeadlineReached = () => {
    const t = sessionTimingRef.current;
    if (!t) return false;
    const wallElapsedSec = (Date.now() - t.wallStartMs) / 1000;
    const perfElapsedSec = typeof performance !== 'undefined' ? (performance.now() - t.perfStartMs) / 1000 : 0;
    return Math.max(wallElapsedSec, perfElapsedSec) >= t.ttlSeconds;
  };

  const extractSessionErrorCode = (errData) => {
    if (!errData || typeof errData !== 'object') return '';
    if (errData.detail && typeof errData.detail === 'object' && errData.detail.error_code) {
      return String(errData.detail.error_code);
    }
    if (typeof errData.detail === 'string') return errData.detail;
    if (typeof errData.code === 'string') return errData.code;
    return '';
  };

  const isAuthExpiryError = (code) => {
    const c = String(code || '').toUpperCase();
    return (
      c.includes('CUSTOMER_SESSION_EXPIRED') ||
      c.includes('CUSTOMER_SESSION_INVALID') ||
      c.includes('CUSTOMER_SESSION_REQUIRED') ||
      c.includes('SESSION EXPIRED')
    );
  };

  const triggerSessionExpiry = () => {
    isSessionExpiredRef.current = true;
    if (sessionTimerRef.current) {
      clearTimeout(sessionTimerRef.current);
      sessionTimerRef.current = null;
    }
    if (fetchIdeasDebounceRef.current) {
      clearTimeout(fetchIdeasDebounceRef.current);
      fetchIdeasDebounceRef.current = null;
    }
    if (ideasAbortRef.current) {
      ideasAbortRef.current.abort();
      ideasAbortRef.current = null;
    }
    if (generateAbortRef.current) {
      generateAbortRef.current.abort();
      generateAbortRef.current = null;
    }
    if (feedbackAbortRef.current) {
      feedbackAbortRef.current.abort();
      feedbackAbortRef.current = null;
    }
    setLoadingIdeas(false);
    setIdeasOverloaded(false);
    setIsRegenerating(false);
    setGenerateOverloaded(false);
    setIsSubmittingPrivate(false);
    setIsSessionExpired(true);
  };

  // Session & analytics
  const [sessionId, setSessionId] = useState('');
  const [previewToken, setPreviewToken] = useState(() => urlParams.get('preview_token') || '');
  const [trafficSource, setTrafficSource] = useState('customer');

  // Handoff
  const [handoffOpen, setHandoffOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const [copyingReview, setCopyingReview] = useState(false);
  const [showCopyToast, setShowCopyToast] = useState(false);
  const [copyAgainSuccess, setCopyAgainSuccess] = useState(false);

  // Private feedback
  const [showPrivate, setShowPrivate] = useState(false);
  const [privateNote, setPrivateNote] = useState('');
  const [privateContact, setPrivateContact] = useState('');
  const [privateSent, setPrivateSent] = useState(false);
  const [privateError, setPrivateError] = useState('');
  const [isSubmittingPrivate, setIsSubmittingPrivate] = useState(false);

  // Clean tenant storage isolation when switching between businesses
  useEffect(() => {
    try {
      const savedBusinessId = sessionStorage.getItem('nastaGharActiveBusinessId');
      if (savedBusinessId && savedBusinessId !== businessId) {
        clearSessionDraft(savedBusinessId);
        setDraftReview('');
        setSelectedIdeaId(null);
        setSelectedTopics(['Breakfast', 'Chai & Tea']);
        setNothingSpecific(false);
        setPersonalNote('');
        setReviewStarted(false);
        setCopied(false);
        setHandoffOpen(false);
      }
      sessionStorage.setItem('nastaGharActiveBusinessId', businessId);
      const activeDraft = loadDraft(businessId);
      if (activeDraft) {
        if (activeDraft.rating) setRating(activeDraft.rating);
        if (activeDraft.selectedTopics) setSelectedTopics(activeDraft.selectedTopics);
        if (activeDraft.personalNote) setPersonalNote(activeDraft.personalNote);
        if (activeDraft.draftReview) setDraftReview(activeDraft.draftReview);
        if (activeDraft.reviewStarted) setReviewStarted(true);
      }
    } catch {
      // Session storage can be unavailable in restricted contexts.
    }
  }, [businessId]);

  // CSTO Lifecycle checks: visibilitychange, pageshow (including bfcache persisted), focus, and silent timer
  useEffect(() => {
    const checkExpiration = () => {
      if (isSessionExpiredRef.current || isDeadlineReached()) {
        triggerSessionExpiry();
      }
    };

    const handlePageShow = (e) => {
      if (e?.persisted || isSessionExpiredRef.current || isDeadlineReached()) {
        checkExpiration();
      }
    };

    const handleVisibility = () => {
      if (document.visibilityState === 'visible') {
        checkExpiration();
      }
    };

    const handleOnline = () => {
      checkExpiration();
    };

    if (sessionTimingRef.current && !isSessionExpiredRef.current) {
      const t = sessionTimingRef.current;
      const elapsedMs = Math.max(
        Date.now() - t.wallStartMs,
        typeof performance !== 'undefined' ? performance.now() - t.perfStartMs : 0
      );
      const remainingMs = Math.max(0, (t.ttlSeconds * 1000) - elapsedMs);
      if (sessionTimerRef.current) clearTimeout(sessionTimerRef.current);
      if (remainingMs <= 0) {
        triggerSessionExpiry();
      } else {
        sessionTimerRef.current = setTimeout(() => {
          triggerSessionExpiry();
        }, remainingMs);
      }
    }

    document.addEventListener('visibilitychange', handleVisibility);
    window.addEventListener('pageshow', handlePageShow);
    window.addEventListener('focus', checkExpiration);
    window.addEventListener('online', handleOnline);

    return () => {
      document.removeEventListener('visibilitychange', handleVisibility);
      window.removeEventListener('pageshow', handlePageShow);
      window.removeEventListener('focus', checkExpiration);
      window.removeEventListener('online', handleOnline);
      if (sessionTimerRef.current) {
        clearTimeout(sessionTimerRef.current);
        sessionTimerRef.current = null;
      }
    };
  }, [sessionExpiresAt]);

  // Acknowledgement for clipboard handoff instructions
  const [cookieConsent, setCookieConsent] = useState(() => {
    try {
      return localStorage.getItem('ng_clipboard_notice_seen') === 'true';
    } catch {
      return false;
    }
  });

  const handleAcceptConsent = () => {
    try {
      localStorage.setItem('ng_clipboard_notice_seen', 'true');
    } catch {}
    setCookieConsent(true);
  };

  // ─── FETCH CONFIG (dynamic per business ID) ──────────────────────────────
  useEffect(() => {
    let active = true;
    setLoadingConfig(true);
    setNotFound(false);
    setIsRestricted(false);
    setRestrictionMessage('');

    apiFetch(`/api/public/businesses/${encodeURIComponent(businessId)}/config`)
      .then(async (r) => {
        if (r.ok) return r.json();
        // Fallback to legacy endpoint if public config not yet provisioned
        const legacy = await apiFetch(`/api/businesses/${encodeURIComponent(businessId)}/review-link`);
        if (!legacy.ok) {
          if (legacy.status === 404 || legacy.status === 422) {
            if (active) {
              setNotFound(true);
              setNotFoundId(businessId);
            }
            return null;
          }
          if (r.status === 403) {
            const errData = await r.json().catch(() => ({}));
            if (active) {
              setIsRestricted(true);
              setRestrictionMessage(errData?.detail || 'This review service is currently unavailable for this business category.');
            }
            return null;
          }
          throw new Error('Config load failed');
        }
        return legacy.json();
      })
      .then((d) => {
        if (!d || !active) return;
        setTemplateData(d);
        const rawName = (d.businessName || d.business_name || '').trim();
        const isSlugOrPlaceholder = !rawName || rawName === 'default_business' || rawName === 'default' || rawName === 'nasta_ghar';
        const resolvedName = !isSlugOrPlaceholder
          ? rawName
          : (businessId === 'default_business' || businessId === 'nasta_ghar'
              ? (language === 'gujarati' ? 'નાસ્તા ઘર' : language === 'hindi' ? 'नाश्ता घर' : BRAND.name)
              : (d.category ? (language === 'gujarati' ? `આ ${d.category}` : language === 'hindi' ? `इस ${d.category}` : `The ${d.category}`) : 'Review Assistant'));
        setBusinessName(resolvedName);
        const rUrl = d.googleReviewUrl || d.review_url;
        if (rUrl && isSafeGoogleUrl(rUrl)) {
          setGoogleReviewUrl(rUrl);
        } else if (rUrl) {
          setGoogleReviewUrl(BRAND.googleMapUrl);
        }
        if (d.category) setBusinessCategory(d.category);
        const resolvedIndSlug = d.industry?.slug || d.industry_id || 'restaurant';
        setIndustryId(resolvedIndSlug);
        if (d.terminology) setTerminology(d.terminology);
        const accent = d.theme?.primaryAccent || d.primary_accent;
        if (accent) setPrimaryAccent(accent);
        if (d.description) setBusinessDescription(d.description);
        if (d.topics && d.topics.length > 0) {
          const enriched = d.topics.map((item) => {
            if (typeof item === 'object' && item.label) {
              return { label: item.label, icon: item.icon || getTopicIcon(item.label, resolvedIndSlug) };
            }
            return { label: item, icon: getTopicIcon(item, resolvedIndSlug) };
          });
          setAvailableTopics(enriched);
          const currentDraft = loadDraft(businessId);
          if (!currentDraft?.selectedTopics) {
            const initialLabels = enriched.slice(0, 2).map((t) => t.label);
            setSelectedTopics(initialLabels);
            saveDraft(businessId, { selectedTopics: initialLabels });
          }
        }
        setIdeas(getFallbackIdeas(rating, personalNote, language, resolvedName, nothingSpecific ? [] : selectedTopics, resolvedIndSlug));
      })
      .catch(() => {
        if (businessId === 'default_business' || businessId === 'nasta_ghar') {
          if (active) setBusinessName(BRAND.name);
        }
      })
      .finally(() => {
        if (active) setLoadingConfig(false);
      });

    // Authoritative CSTO Bootstrap with React StrictMode Shared-Promise Deduplication
    if (isSessionExpiredRef.current) {
      return () => { active = false; };
    }

    const bootstrapKey = `${businessId}::${tableParam || 'Walk-in'}::${Boolean(isPreviewMode)}`;

    const applySessionResponse = (d) => {
      if (!active || isSessionExpiredRef.current || !d) return;
      setSessionId(d.session_id || '');
      if (d.traffic_source) setTrafficSource(d.traffic_source);
      if (d.preview_token && !previewToken) setPreviewToken(d.preview_token);
      if (d.customer_session_token) {
        setCustomerSessionToken(d.customer_session_token);
      }
      const ttlSec = Number(d.expires_in) > 0 ? Number(d.expires_in) : 240;
      const wallStartMs = Date.now();
      const perfStartMs = typeof performance !== 'undefined' ? performance.now() : 0;
      sessionTimingRef.current = { ttlSeconds: ttlSec, wallStartMs, perfStartMs };
      setSessionExpiresAt(d.expires_at || (wallStartMs / 1000) + ttlSec);
    };

    if (bootstrapPromiseRef.current && bootstrapPromiseRef.current.key === bootstrapKey) {
      bootstrapPromiseRef.current.promise.then(applySessionResponse).catch(() => {});
    } else {
      const bootstrapPromise = (async () => {
        let resolvedPreviewToken = previewToken || '';
        if (isPreviewMode && !resolvedPreviewToken) {
          try {
            const ptRes = await apiFetch(`/api/reviews/preview-token`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ business_id: businessId }),
            });
            if (ptRes.ok) {
              const ptData = await ptRes.json();
              if (ptData?.preview_token) {
                resolvedPreviewToken = ptData.preview_token;
              }
            }
          } catch {
            // Non-fatal fallback to standard session check
          }
        }

        const sessionHeaders = { 'Content-Type': 'application/json' };
        if (resolvedPreviewToken) {
          sessionHeaders['X-Preview-Token'] = resolvedPreviewToken;
        }

        const res = await apiFetch(`/api/reviews/session`, {
          method: 'POST',
          headers: sessionHeaders,
          body: JSON.stringify({
            business_id: businessId,
            table_number: tableParam || 'Walk-in',
            dining_type: 'dine_in',
            preview_token: resolvedPreviewToken || undefined,
            is_preview: isPreviewMode,
          }),
        });
        if (!res.ok) throw new Error(`Session bootstrap failed (${res.status})`);
        return res.json();
      })();

      bootstrapPromiseRef.current = { key: bootstrapKey, promise: bootstrapPromise };
      bootstrapPromise
        .then(applySessionResponse)
        .catch(() => {
          if (active) setSessionId(`local-${Date.now()}`);
        });
    }

    return () => { active = false; };
  }, [businessId, tableParam, isPreviewMode]);

  function getTopicIcon(label, currentIndustryId = 'restaurant') {
    const l = (label || '').toLowerCase();
    // Hospitality / Restaurant
    if (l.includes('breakfast') || l.includes('nasta')) return '🍳';
    if (l.includes('chai') || l.includes('tea') || l.includes('coffee') || l.includes('drink') || l.includes('beverage')) return '☕';
    if (l.includes('snack') || l.includes('sandwich')) return '🥪';
    if (l.includes('taste') || l.includes('flavour') || l.includes('flavor') || l.includes('food') || l.includes('meal')) return '😋';
    // Hotel & Accommodation
    if (l.includes('room comfort') || l.includes('room') || l.includes('bed') || l.includes('stay') || l.includes('sleep')) return '🛏️';
    if (l.includes('amenit') || l.includes('pool')) return '🏊';
    if (l.includes('check-in') || l.includes('check in') || l.includes('reception')) return '⚡';
    if (l.includes('location') || l.includes('view')) return '📍';
    // Fitness & Gym
    if (l.includes('equipment') || l.includes('workout') || l.includes('weights')) return '🏋️';
    if (l.includes('trainer') || l.includes('coach') || l.includes('training')) return '👟';
    if (l.includes('locker') || l.includes('shower')) return '🚿';
    if (l.includes('class') || l.includes('yoga') || l.includes('session')) return '🧘';
    // Salon & Personal Care
    if (l.includes('hair') || l.includes('styling') || l.includes('cut') || l.includes('barber')) return '✂️';
    if (l.includes('spa') || l.includes('facial') || l.includes('massage')) return '💆';
    // Retail & Shopping
    if (l.includes('product') || l.includes('shopping') || l.includes('store') || l.includes('collection') || l.includes('merchandise')) return '🛍️';
    if (l.includes('checkout') || l.includes('billing')) return '⚡';
    // Automotive
    if (l.includes('service quality') || l.includes('repair') || l.includes('mechanic') || l.includes('maintenance') || l.includes('workshop')) return '🔧';
    if (l.includes('turnaround') || l.includes('delivery time') || l.includes('wait time') || l.includes('promptness')) return '⏱️';
    if (l.includes('pricing') || l.includes('transparency')) return '💰';
    // Education
    if (l.includes('course') || l.includes('curriculum') || l.includes('syllabus') || l.includes('content') || l.includes('study')) return '📚';
    if (l.includes('instructor') || l.includes('faculty') || l.includes('teacher') || l.includes('mentor')) return '🎓';
    // Events
    if (l.includes('event') || l.includes('party') || l.includes('wedding') || l.includes('gathering')) return '🎉';
    if (l.includes('catering') || l.includes('refreshment') || l.includes('buffet')) return '🍽️';
    // Travel
    if (l.includes('flight') || l.includes('itinerary') || l.includes('tour') || l.includes('trip') || l.includes('travel')) return '✈️';
    if (l.includes('guide') || l.includes('sightseeing')) return '🧭';
    if (l.includes('transport') || l.includes('transit') || l.includes('cab') || l.includes('bus') || l.includes('driver')) return '🚐';
    // General
    if (l.includes('clean') || l.includes('hygiene') || l.includes('tidy')) return '✨';
    if (l.includes('staff') || l.includes('service') || l.includes('friendly') || l.includes('helpfulness') || l.includes('professionalism')) return '😊';
    if (l.includes('value') || l.includes('money') || l.includes('price') || l.includes('cost') || l.includes('affordable')) return '💰';
    if (l.includes('quick') || l.includes('fast') || l.includes('speed') || l.includes('prompt')) return '⚡';
    if (l.includes('atmosphere') || l.includes('vibe') || l.includes('ambience') || l.includes('environment')) return '🌟';
    return '⭐';
  }

  // ─── ANALYTICS (Enforces strict 3-way separation & deduplication) ───────────
  const logEvent = (name, meta = {}) => {
    if (!sessionId || !customerSessionToken) return;
    if (isSessionExpiredRef.current || isDeadlineReached()) {
      triggerSessionExpiry();
      return;
    }
    const eventHeaders = { 'Content-Type': 'application/json' };
    if (previewToken) {
      eventHeaders['X-Preview-Token'] = previewToken;
    }
    if (customerSessionToken) {
      eventHeaders['X-Customer-Session'] = customerSessionToken;
    }
    apiFetch(`/api/reviews/events`, {
      method: 'POST',
      headers: eventHeaders,
      keepalive: true,
      body: JSON.stringify({
        session_id: sessionId,
        event_name: name,
        preview_token: previewToken || undefined,
        idempotency_key: `${sessionId}-${name}-${meta?.rating || ''}`,
        metadata: {
          business_id: businessId,
          rating,
          is_preview: isPreviewMode,
          traffic_source: trafficSource,
          ...meta,
        },
      }),
    }).catch(() => {});
  };

  // ─── BULLETPROOF CLIPBOARD COPY ─────────────────────────────────────────────
  const copyTextToClipboard = async (text) => {
    if (!text) return false;
    let ok = false;
    if (navigator.clipboard && window.isSecureContext) {
      try {
        await navigator.clipboard.writeText(text);
        ok = true;
      } catch (e) {
        console.warn('navigator.clipboard failed:', e);
      }
    }
    if (!ok) {
      let ta;
      try {
        ta = document.createElement('textarea');
        ta.value = text;
        ta.style.position = 'fixed';
        ta.style.left = '-9999px';
        ta.style.top = '-9999px';
        document.body.appendChild(ta);
        ta.focus();
        ta.select();
        ok = document.execCommand('copy');
      } catch (e) {
        console.error('execCommand copy failed:', e);
      } finally {
        ta?.remove();
      }
    }
    return ok;
  };

  // ─── HANDLERS ───────────────────────────────────────────────────────────────
  const handleRating = (s) => {
    setRating(s);
    saveDraft(businessId, { rating: s });
    logEvent('rating_selected', { rating: s });
  };

  const handleContinueReview = () => {
    setReviewStarted(true);
    saveDraft(businessId, { reviewStarted: true });
    setTimeout(() => {
      topicsSectionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 60);
  };

  const invalidateStaleOnCategoryChange = (nextTopics, nextNothingSpecific) => {
    latestIdeasRequestIdRef.current += 1;
    latestGenerateRequestIdRef.current += 1;
    if (ideasAbortRef.current) {
      ideasAbortRef.current.abort();
      ideasAbortRef.current = null;
    }
    if (generateAbortRef.current) {
      generateAbortRef.current.abort();
      generateAbortRef.current = null;
    }
    isFetchingIdeasRef.current = false;
    setLoadingIdeas(false);
    setIdeasError(false);
    setIdeasOverloaded(false);
    setIsRegenerating(false);
    setGenerateOverloaded(false);
    setShowQueueWaitBanner(false);
    setDraftWarnings([]);

    if (!isDraftManuallyEditedRef.current) {
      setSelectedIdeaId(null);
      setDraftReview('');
      saveDraft(businessId, {
        selectedTopics: nextTopics,
        nothingSpecific: nextNothingSpecific,
        selectedIdeaId: null,
        draftReview: '',
      });
    } else {
      saveDraft(businessId, {
        selectedTopics: nextTopics,
        nothingSpecific: nextNothingSpecific,
      });
    }
  };

  const toggleTopic = (label) => {
    setNothingSpecific(false);
    setSelectedTopics((prev) => {
      const next = prev.includes(label) ? prev.filter((item) => item !== label) : [...prev, label];
      invalidateStaleOnCategoryChange(next, false);
      logEvent('aspects_selected', { aspects: next });
      return next;
    });
  };

  const handleNothingSpecific = () => {
    setNothingSpecific(true);
    setSelectedTopics([]);
    invalidateStaleOnCategoryChange([], true);
    logEvent('aspects_selected', { aspects: [] });
  };

  // Dedicated fetcher for candidate ideas with latest-request-ID protection and abort-on-change
  const fetchAiIdeas = async (isManualRetry = false) => {
    if (isSessionExpiredRef.current || isDeadlineReached()) {
      triggerSessionExpiry();
      return;
    }
    if (!customerSessionToken) return;

    if (ideasAbortRef.current) {
      ideasAbortRef.current.abort();
    }
    const reqId = ++latestIdeasRequestIdRef.current;
    const controller = new AbortController();
    ideasAbortRef.current = controller;

    isFetchingIdeasRef.current = true;
    setLoadingIdeas(true);
    setIdeasOverloaded(false);
    if (isManualRetry) setIdeasError(false);

    try {
      const ideaHeaders = {
        'Content-Type': 'application/json',
        'X-Customer-Session': customerSessionToken,
      };
      const res = await apiFetch('/api/reviews/ideas', {
        method: 'POST',
        headers: ideaHeaders,
        signal: controller.signal,
        body: JSON.stringify({
          business_id: businessId,
          business_name: businessName || undefined,
          rating,
          aspects: nothingSpecific ? [] : selectedTopics,
          user_note: personalNote.trim(),
          language,
          category: businessCategory,
          industry_id: industryId || undefined,
        }),
      });
      if (reqId !== latestIdeasRequestIdRef.current || controller.signal.aborted) {
        return;
      }
      if (isSessionExpiredRef.current || isDeadlineReached()) {
        triggerSessionExpiry();
        return;
      }
      if (res.ok) {
        const data = await res.json();
        if (reqId !== latestIdeasRequestIdRef.current || controller.signal.aborted) {
          return;
        }
        if (isSessionExpiredRef.current || isDeadlineReached()) {
          triggerSessionExpiry();
          return;
        }
        if (data.ideas && Array.isArray(data.ideas) && data.ideas.length > 0) {
          setShowQueueWaitBanner(false);
          setIdeas(data.ideas.slice(0, 3));
          setIdeasError(false);
          setIdeasOverloaded(false);
        } else {
          setIdeasError(true);
        }
      } else {
        if (res.status === 401) {
          const errData = await res.json().catch(() => ({}));
          if (reqId !== latestIdeasRequestIdRef.current) return;
          if (isAuthExpiryError(extractSessionErrorCode(errData))) {
            triggerSessionExpiry();
            return;
          }
        }
        if (res.status === 503) {
          setIdeasOverloaded(true);
        }
        setIdeasError(true);
      }
    } catch (err) {
      if (reqId !== latestIdeasRequestIdRef.current || controller.signal.aborted) {
        return;
      }
      if (err?.name !== 'AbortError' && !isSessionExpiredRef.current) {
        setIdeasError(true);
      }
    } finally {
      if (reqId === latestIdeasRequestIdRef.current) {
        isFetchingIdeasRef.current = false;
        if (!isSessionExpiredRef.current) {
          setLoadingIdeas(false);
        }
      }
    }
  };

  // Automatically keep ideas synchronized with rating, topics, and personal note
  useEffect(() => {
    if (isSessionExpiredRef.current || isDeadlineReached()) {
      triggerSessionExpiry();
      return;
    }
    setIdeas(getFallbackIdeas(rating, personalNote, language, businessName || BRAND.name, nothingSpecific ? [] : selectedTopics, industryId));
    setIdeasError(false);

    if (fetchIdeasDebounceRef.current) {
      clearTimeout(fetchIdeasDebounceRef.current);
    }

    if (!customerSessionToken) return;

    fetchIdeasDebounceRef.current = setTimeout(() => {
      fetchAiIdeas(false);
    }, 350);

    return () => {
      if (fetchIdeasDebounceRef.current) {
        clearTimeout(fetchIdeasDebounceRef.current);
      }
    };
  }, [rating, selectedTopics, nothingSpecific, personalNote, businessId, language, businessCategory, industryId, customerSessionToken]);

  const handlePostDirectly = async (idea) => {
    if (copyingReview) return;
    await startReviewHandoff(idea.text, idea.id);
  };

  const startReviewHandoff = async (reviewText, reviewId) => {
    if (!reviewText?.trim()) return;
    setSelectedIdeaId(reviewId);
    setDraftReview(reviewText);
    setHandoffOpen(true);
    setCopyingReview(true);
    setShowCopyToast(false);
    logEvent('review_selected', { review_id: reviewId });
    logEvent('idea_selected', { idea_id: reviewId });
    logEvent('review_approved', { length: reviewText.length, direct_post: true });
    logEvent('google_review_handoff_started', { review_id: reviewId });

    saveDraft(businessId, { draftReview: reviewText, selectedIdeaId: reviewId });

    const copiedSuccessfully = await copyTextToClipboard(reviewText);
    setCopyingReview(false);
    setCopied(copiedSuccessfully);
    setShowCopyToast(true);
    setTimeout(() => setShowCopyToast(false), 3500);
    logEvent(copiedSuccessfully ? 'review_clipboard_success' : 'review_clipboard_failed', { review_id: reviewId });

    if (copiedSuccessfully) {
      if (!isSafeGoogleUrl(googleReviewUrl)) {
        console.error('Blocked redirect to unsafe review URL destination:', googleReviewUrl);
        setHandoffOpen(true);
        return;
      }
      logEvent('google_maps_redirect', { destination: googleReviewUrl });
      // Clear draft upon successful completion so customer or new session does not restore stale draft
      clearSessionDraft(businessId);
      window.location.href = googleReviewUrl;
      return;
    }

    setHandoffOpen(true);
  };

  const handleMakeNatural = async () => {
    if (isSessionExpiredRef.current || isDeadlineReached()) {
      triggerSessionExpiry();
      return;
    }
    if (!customerSessionToken) return;
    if (generateAbortRef.current) {
      generateAbortRef.current.abort();
    }
    const genReqId = ++latestGenerateRequestIdRef.current;
    const controller = new AbortController();
    generateAbortRef.current = controller;

    setIsRegenerating(true);
    setGenerateOverloaded(false);
    try {
      const genHeaders = {
        'Content-Type': 'application/json',
        'X-Customer-Session': customerSessionToken,
      };
      const res = await apiFetch(`/api/reviews/generate`, {
        method: 'POST',
        headers: genHeaders,
        signal: controller.signal,
        body: JSON.stringify({
          business_id: businessId,
          business_name: businessName || undefined,
          rating,
          aspects: nothingSpecific ? [] : selectedTopics,
          user_note: personalNote.trim(),
          selected_idea: draftReview || undefined,
          emoji_preference: 'light',
          language,
          category: businessCategory,
        }),
      });
      if (genReqId !== latestGenerateRequestIdRef.current || controller.signal.aborted) {
        return;
      }
      if (isSessionExpiredRef.current || isDeadlineReached()) {
        triggerSessionExpiry();
        return;
      }
      if (res.status === 401) {
        const errData = await res.json().catch(() => ({}));
        if (genReqId !== latestGenerateRequestIdRef.current) return;
        if (isAuthExpiryError(extractSessionErrorCode(errData))) {
          triggerSessionExpiry();
          return;
        }
      }
      if (!res.ok) {
        if (res.status === 503) {
          setGenerateOverloaded(true);
        }
        return;
      }
      const data = await res.json();
      if (genReqId !== latestGenerateRequestIdRef.current || controller.signal.aborted) {
        return;
      }
      if (isSessionExpiredRef.current || isDeadlineReached()) {
        triggerSessionExpiry();
        return;
      }
      if (data.review) {
        setShowQueueWaitBanner(false);
        setGenerateOverloaded(false);
        isDraftManuallyEditedRef.current = false;
        setDraftReview(data.review);
        setDraftWarnings(Array.isArray(data.warnings) ? data.warnings : []);
        saveDraft(businessId, { draftReview: data.review });
      }
    } catch { /* keep current */ }
    finally {
      if (genReqId === latestGenerateRequestIdRef.current && !isSessionExpiredRef.current) {
        setIsRegenerating(false);
      }
    }
  };

  const handleContinueToGoogle = async () => {
    if (!draftReview.trim()) return;
    await startReviewHandoff(draftReview, selectedIdeaId);
  };

  const handlePrivateFeedback = async (e) => {
    e.preventDefault();
    if (isSessionExpiredRef.current || isDeadlineReached()) {
      triggerSessionExpiry();
      return;
    }
    if (isSubmittingPrivate || !privateNote.trim() || !customerSessionToken) return;
    setIsSubmittingPrivate(true);
    setPrivateError('');
    if (feedbackAbortRef.current) {
      feedbackAbortRef.current.abort();
    }
    const controller = new AbortController();
    feedbackAbortRef.current = controller;
    try {
      const feedbackHeaders = {
        'Content-Type': 'application/json',
        'X-Customer-Session': customerSessionToken,
      };
      const response = await apiFetch(`/api/reviews/private-feedback`, {
        method: 'POST',
        headers: feedbackHeaders,
        signal: controller.signal,
        body: JSON.stringify({
          business_id: businessId,
          table_number: tableParam,
          rating,
          diner_note: privateNote,
          aspects: selectedTopics,
          guest_contact: privateContact,
        }),
      });
      if (isSessionExpiredRef.current || isDeadlineReached()) {
        triggerSessionExpiry();
        return;
      }
      if (!response.ok) {
        if (response.status === 401) {
          const errData = await response.json().catch(() => ({}));
          if (isAuthExpiryError(extractSessionErrorCode(errData))) {
            triggerSessionExpiry();
            return;
          }
        }
        throw new Error('Feedback request failed');
      }
      setPrivateSent(true);
      // Clear draft upon completed private submission
      clearSessionDraft(businessId);
    } catch (err) {
      if (err?.name !== 'AbortError' && !isSessionExpiredRef.current) {
        setPrivateError('We couldn’t send your message right now. Please try again.');
      }
    } finally {
      if (!isSessionExpiredRef.current) setIsSubmittingPrivate(false);
    }
  };

  const activeRating = hoverRating || rating;
  const ratingLabel = t.ratings[activeRating] || t.ratings[5];

  // ─── RENDER ─────────────────────────────────────────────────────────────────
  if (notFound) {
    return (
      <div className="ng-page">
        {isPreviewMode && (
          <div className="ng-preview-bar">
            <span>👁️ {trafficSource === 'internal_admin' ? 'Admin Diagnostic Preview' : 'Owner Preview Mode'}</span>
            {onSwitchToOwner && (
              <button type="button" className="ng-preview-back" onClick={onSwitchToOwner}>
                ← Back to Dashboard
              </button>
            )}
          </div>
        )}
        <div className="ng-card" style={{ textAlign: 'center', padding: '3.5rem 1.5rem', margin: '2rem auto', maxWidth: '480px' }}>
          <div style={{ fontSize: '3.5rem', marginBottom: '1rem' }}>🔍</div>
          <h2 style={{ fontSize: '1.4rem', fontWeight: '700', marginBottom: '0.75rem', color: '#1e293b' }}>
            Business Not Found
          </h2>
          <p style={{ color: '#64748b', fontSize: '0.95rem', lineHeight: '1.5', marginBottom: '1.5rem' }}>
            We could not find any business matching <strong>{notFoundId}</strong>. Please check your link or scan the QR code again.
          </p>
          {onSwitchToOwner && (
            <button type="button" className="ng-btn-primary" onClick={onSwitchToOwner} style={{ margin: '0 auto' }}>
              Open Owner Portal
            </button>
          )}
        </div>
      </div>
    );
  }

  if (isRestricted) {
    return (
      <div className="ng-page">
        {isPreviewMode && (
          <div className="ng-preview-bar">
            <span>👁️ {trafficSource === 'internal_admin' ? 'Admin Diagnostic Preview' : 'Owner Preview Mode'}</span>
            {onSwitchToOwner && (
              <button type="button" className="ng-preview-back" onClick={onSwitchToOwner}>
                ← Back to Dashboard
              </button>
            )}
          </div>
        )}
        <div className="ng-card" style={{ textAlign: 'center', padding: '3.5rem 1.5rem', margin: '2rem auto', maxWidth: '480px' }}>
          <div style={{ fontSize: '3.5rem', marginBottom: '1rem' }}>🛡️</div>
          <h2 style={{ fontSize: '1.4rem', fontWeight: '700', marginBottom: '0.75rem', color: '#1e293b' }}>
            Service Notice
          </h2>
          <p style={{ color: '#64748b', fontSize: '0.95rem', lineHeight: '1.5', marginBottom: '1.5rem' }}>
            {restrictionMessage || 'Customer review generation is not available for this business category.'}
          </p>
          {onSwitchToOwner && (
            <button type="button" className="ng-btn-primary" onClick={onSwitchToOwner} style={{ margin: '0 auto' }}>
              Open Owner Portal
            </button>
          )}
        </div>
      </div>
    );
  }

  // CSTO Minimal Refresh Screen (2 visible elements ONLY: centered icon + "Tap to refresh")
  // Only the centered icon and text trigger reload; outer viewport background is non-interactive.
  if (isSessionExpired) {
    const triggerManualRefresh = () => {
      if (!hasTriggeredReloadRef.current) {
        hasTriggeredReloadRef.current = true;
        window.location.reload();
      }
    };
    return (
      <div
        className="vt-csto-expired-screen"
        style={{
          minHeight: '100vh',
          width: '100%',
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          background: templateData?.theme?.backgroundColor || '#0f172a',
          color: templateData?.theme?.textColor || '#f8fafc',
          padding: '24px',
          boxSizing: 'border-box',
          userSelect: 'none',
        }}
      >
        <div
          className="vt-csto-refresh-trigger"
          role="button"
          tabIndex={0}
          aria-label="Tap to refresh"
          onClick={triggerManualRefresh}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ' ') {
              e.preventDefault();
              triggerManualRefresh();
            }
          }}
          style={{
            textAlign: 'center',
            cursor: 'pointer',
            padding: '16px 24px',
            borderRadius: '16px',
            display: 'inline-flex',
            flexDirection: 'column',
            alignItems: 'center',
          }}
        >
          <div
            style={{
              width: '64px',
              height: '64px',
              borderRadius: '50%',
              background: 'rgba(255, 255, 255, 0.08)',
              border: `1px solid ${primaryAccent}40`,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              margin: '0 auto 16px',
              color: primaryAccent,
              fontSize: '28px',
              boxShadow: '0 4px 12px rgba(0,0,0,0.1)',
            }}
          >
            <svg
              width="28"
              height="28"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2.5"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <path d="M21.5 2v6h-6M2.5 22v-6h6M2 11.5a10 10 0 0 1 18.8-4.3M22 12.5a10 10 0 0 1-18.8 4.2" />
            </svg>
          </div>
          <span
            style={{
              fontSize: '1.25rem',
              fontWeight: 600,
              letterSpacing: '-0.01em',
              color: 'inherit',
            }}
          >
            Tap to refresh
          </span>
        </div>
      </div>
    );
  }

  if (loadingConfig && !templateData) {
    return (
      <div className="vt-page-container" style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center', background: '#0f172a', color: '#f8fafc', padding: '24px' }}>
        <style>{`@keyframes spinReviewLoader { to { transform: rotate(360deg); } }`}</style>
        <div style={{ textAlign: 'center', maxWidth: '360px' }}>
          <div style={{ width: '44px', height: '44px', margin: '0 auto 16px', border: '3px solid rgba(255,255,255,0.15)', borderTopColor: '#38bdf8', borderRadius: '50%', animation: 'spinReviewLoader 0.8s linear infinite' }} />
          <p style={{ color: '#cbd5e1', fontSize: '1rem', fontWeight: 500, margin: '0 0 8px' }}>Loading review experience…</p>
          <p style={{ color: '#64748b', fontSize: '0.85rem', margin: 0 }}>Connecting to verified business profile</p>
        </div>
      </div>
    );
  }

  const getNotePlaceholder = () => {
    if (templateData?.experienceLabels?.notePlaceholder) {
      return templateData.experienceLabels.notePlaceholder;
    }
    const ind = templateData?.industry?.slug || industryId;
    if (ind === 'salon' || ind === 'beauty') {
      return language === 'gujarati' ? 'જેમ કે: હેરકટ અને રિલેક્સિંગ સર્વિસ ખૂબ જ ગમી! ✨' : language === 'hindi' ? 'जैसे: हेयरकट और रिलैक्सिंग सर्विस बहुत पसंद आई! ✨' : 'e.g. Loved the haircut and relaxing service! ✨';
    }
    if (ind === 'retail' || ind === 'shopping') {
      return language === 'gujarati' ? 'જેમ કે: કલેક્શન અને ક્વોલિટી ખૂબ સરસ હતી! 🛍️' : language === 'hindi' ? 'जैसे: कलेक्शन और क्वालिटी बहुत बढ़िया थी! 🛍️' : 'e.g. Great collection and wonderful quality! 🛍️';
    }
    if (ind === 'hotel' || ind === 'hospitality') {
      return language === 'gujarati' ? 'જેમ કે: રૂમ અને સર્વિસ ખૂબ જ સરસ હતી! 🏨' : language === 'hindi' ? 'जैसे: रूम और आतिथ्य बहुत अच्छा था! 🏨' : 'e.g. Comfortable room and welcoming staff! 🏨';
    }
    if (ind === 'fitness' || ind === 'wellness') {
      return language === 'gujarati' ? 'જેમ કે: ટ્રેનર અને વાતાવરણ ખૂબ જ ઉત્સાહવર્ધક છે! 💪' : language === 'hindi' ? 'जैसे: ट्रेनर और माहौल बहुत ऊर्जावान है! 💪' : 'e.g. Great trainer energy and clean equipment! 💪';
    }
    if (ind === 'clinic' || ind === 'healthcare') {
      return language === 'gujarati' ? 'જેમ કે: ડૉક્ટરની સલાહ ખૂબ જ સંતોષકારક રહી! 🩺' : language === 'hindi' ? 'जैसे: डॉक्टर का परामर्श बहुत तसल्लीबख्श रहा! 🩺' : 'e.g. Clear consultation and gentle care! 🩺';
    }
    if (businessId === 'default_business' || businessId === 'nasta_ghar') {
      return t.notePlaceholder; // e.g. The poha was absolutely perfect! 😋
    }
    return language === 'gujarati' ? 'જેમ કે: સ્વાદ અને સર્વિસ ખૂબ સરસ રહી! 🍽️' : language === 'hindi' ? 'जैसे: स्वाद और सर्विस बहुत बढ़िया थी! 🍽️' : 'e.g. Great taste and wonderful service! 🍽️';
  };

  const hasDynamicTemplate = Boolean(
    templateData?.template?.slug &&
    templateData.template.slug !== 'legacy_canvas' &&
    templateData.template.slug !== 'legacy_nasta_ghar'
  );

  const isLegacyCanvas =
    !hasDynamicTemplate && (
      templateData?.compatibility_flags?.legacy_experience === 'nasta_ghar_canvas_world' ||
      templateData?.theme?.heroBannerType === 'animated_world'
    );

  if (!isLegacyCanvas && templateData) {
    const journeyState = {
      rating,
      setRating: handleRating,
      hoverRating,
      setHoverRating,
      ratingLabel,
      availableTopics,
      selectedTopics,
      toggleTopic,
      personalNote,
      setPersonalNote: (val) => {
        setPersonalNote(val);
        saveDraft(businessId, { personalNote: val });
      },
      touchpointLabel: terminology?.touchpoint_noun || 'Table',
      touchpointValue: tableParam,
      ideas,
      selectedIdeaId,
      onSelectIdea: (idea) => handlePostDirectly(idea),
      draftReview,
      setDraftReview: (val) => {
        isDraftManuallyEditedRef.current = Boolean(String(val || '').trim());
        setDraftReview(val);
        saveDraft(businessId, { draftReview: val });
      },
      onDirectGoogleHandoff: handleContinueToGoogle,
      onOpenPrivateFeedback: () => setShowPrivate(true),
      notePlaceholder: getNotePlaceholder(),
      t,
      language,
      loadingIdeas,
      nothingSpecific,
      setNothingSpecific: (val) => {
        if (val) {
          handleNothingSpecific();
        } else {
          setNothingSpecific(false);
        }
      },
    };

    return (
      <div className="vt-dynamic-page-root" style={{ minHeight: '100vh', width: '100%' }}>
        {isPreviewMode && (
          <div className="ng-preview-bar">
            <span>👁️ {trafficSource === 'internal_admin' ? 'Admin Diagnostic Preview' : 'Owner Preview Mode'}</span>
            {onSwitchToOwner && (
              <button type="button" className="ng-preview-back" onClick={onSwitchToOwner}>
                ← Back to Dashboard
              </button>
            )}
          </div>
        )}

        <TemplateRenderer templateData={templateData} journeyState={journeyState} />

        {/* AQRM/AHRE non-intrusive localized queue / overload status (instant dictionary responses skip queue UI) */}
        {(showQueueWaitBanner || ideasOverloaded || generateOverloaded || draftWarnings.length > 0) && (
          <div
            className="vt-aqrm-status-banner"
            role={ideasOverloaded || generateOverloaded ? 'alert' : 'status'}
            aria-live="polite"
            style={{
              position: 'fixed',
              bottom: '16px',
              left: '50%',
              transform: 'translateX(-50%)',
              zIndex: 45,
              maxWidth: '420px',
              width: 'calc(100% - 32px)',
              background: 'rgba(15, 23, 42, 0.94)',
              color: '#f8fafc',
              border: '1px solid rgba(148, 163, 184, 0.25)',
              borderRadius: '12px',
              padding: '10px 14px',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: '10px',
              fontSize: '0.85rem',
              boxShadow: '0 8px 24px rgba(0, 0, 0, 0.22)',
            }}
          >
            <span>
              {ideasOverloaded || generateOverloaded
                ? t.overloadMsg
                : (showQueueWaitBanner ? t.preparingQueue : draftWarnings[0])}
            </span>
            {draftWarnings.length > 0 && !ideasOverloaded && !generateOverloaded && !showQueueWaitBanner && (
              <button
                type="button"
                className="ng-btn-retry-ideas"
                onClick={() => setDraftWarnings([])}
              >
                {t.close || 'Close'}
              </button>
            )}
            {(ideasOverloaded || generateOverloaded) && (
              <button
                type="button"
                className="ng-btn-retry-ideas"
                disabled={loadingIdeas || isRegenerating}
                onClick={() => {
                  if (generateOverloaded) handleMakeNatural();
                  else fetchAiIdeas(true);
                }}
              >
                {loadingIdeas || isRegenerating ? t.retrying : t.retry}
              </button>
            )}
          </div>
        )}

        {/* Private Feedback Modal Overlay */}
        {showPrivate && (
          <div className="ng-modal-backdrop" onClick={() => setShowPrivate(false)}>
            <div
              className="ng-modal"
              onClick={(e) => e.stopPropagation()}
              style={{
                background: '#ffffff',
                color: '#1f2937',
                borderRadius: '16px',
                padding: '24px',
                maxWidth: '460px',
                width: '90%',
                margin: 'auto',
                boxShadow: '0 20px 25px -5px rgba(0, 0, 0, 0.1)',
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
                <h3 style={{ margin: 0, fontSize: '1.25rem', fontWeight: 700, color: '#111827' }}>
                  {t.sendPrivateNote}
                </h3>
                <button
                  type="button"
                  className="ng-modal-close"
                  onClick={() => setShowPrivate(false)}
                  style={{ background: 'none', border: 'none', fontSize: '1.2rem', cursor: 'pointer', color: '#6b7280' }}
                >
                  ✕
                </button>
              </div>
              {privateSent ? (
                <div style={{ textAlign: 'center', padding: '1.5rem 0' }}>
                  <div style={{ fontSize: '3rem', marginBottom: '0.75rem', color: '#10b981' }}>✓</div>
                  <h4 style={{ margin: '0 0 8px 0', color: '#111827' }}>{t.thankYou}</h4>
                  <p style={{ margin: 0, color: '#4b5563', fontSize: '0.95rem' }}>{t.feedbackSentMsg}</p>
                </div>
              ) : (
                <form onSubmit={handlePrivateFeedback}>
                  <p style={{ color: '#4b5563', fontSize: '0.9rem', marginBottom: '16px' }}>
                    {t.sharePrivately}
                  </p>
                  <textarea
                    rows={4}
                    value={privateNote}
                    onChange={(e) => setPrivateNote(e.target.value)}
                    placeholder={t.feedbackPlaceholder}
                    required
                    style={{
                      width: '100%',
                      boxSizing: 'border-box',
                      borderRadius: '8px',
                      border: '1px solid #d1d5db',
                      padding: '10px 12px',
                      marginBottom: '12px',
                      fontFamily: 'inherit',
                      fontSize: '0.95rem',
                      color: '#1f2937',
                      background: '#ffffff',
                    }}
                  />
                  <input
                    type="text"
                    value={privateContact}
                    onChange={(e) => setPrivateContact(e.target.value)}
                    placeholder={t.contactPlaceholder}
                    style={{
                      width: '100%',
                      boxSizing: 'border-box',
                      borderRadius: '8px',
                      border: '1px solid #d1d5db',
                      padding: '10px 12px',
                      marginBottom: '16px',
                      fontFamily: 'inherit',
                      fontSize: '0.95rem',
                      color: '#1f2937',
                      background: '#ffffff',
                    }}
                  />
                  <button
                    type="submit"
                    disabled={isSubmittingPrivate}
                    className="ng-btn-primary"
                    style={{ width: '100%', padding: '12px', fontWeight: 700 }}
                  >
                    {isSubmittingPrivate ? t.sending : t.sendToTeam}
                  </button>
                </form>
              )}
            </div>
          </div>
        )}

        {/* Floating Copy Toast */}
        {showCopyToast && (
          <div className="ng-toast" role="alert">
            <span className="ng-toast-icon">📋</span>
            <span className="ng-toast-msg">
              {copied
                ? (language === 'hindi'
                    ? 'आपकी समीक्षा कॉपी हो गई है ✓ गूगल मैप्स पर पेस्ट करके सबमिट करें।'
                    : language === 'gujarati'
                    ? 'તમારી સમીક્ષા કૉપિ થઈ ગઈ છે ✓ ગૂગલ મેપ્સ પર પેસ્ટ કરીને સબમિટ કરો.'
                    : 'Review copied to clipboard ✓ Opening Google Maps...')
                : 'Opening Google Maps...'}
            </span>
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="ng-page">
      {/* Preview Banner */}
      {isPreviewMode && (
        <div className="ng-preview-bar">
          <span>👁️ {trafficSource === 'internal_admin' ? 'Admin Diagnostic Preview' : 'Owner Preview Mode'}</span>
          {onSwitchToOwner && (
            <button type="button" className="ng-preview-back" onClick={onSwitchToOwner}>
              ← Back to Dashboard
            </button>
          )}
        </div>
      )}

      {(() => {
        const heroType = templateData?.theme?.heroBannerType;
        const indSlug = templateData?.industry?.slug || industryId;

        // Signature Gujarati Restaurant Animated World (Nasta Ghar)
        if (heroType === 'animated_world' || (!heroType && (businessId === 'default_business' || businessId === 'nasta_ghar'))) {
          return <RestaurantWorld />;
        }

        // Dynamic Industry Template Hero (Hotel, Salon, Clinic, Fine Dining)
        const badge = templateData?.theme?.badgeText || (
          indSlug === 'hotel' ? 'Hospitality Stay'
          : indSlug === 'fitness' ? 'Fitness & Gym'
          : indSlug === 'salon' ? 'Studio & Spa'
          : indSlug === 'retail' ? 'Retail & Store'
          : indSlug === 'automotive' ? 'Auto Care'
          : indSlug === 'clinic' ? 'Healthcare Care'
          : 'Vraja Experience'
        );
        const icon = templateData?.industry?.icon || (
          indSlug === 'hotel' ? '🏨'
          : indSlug === 'fitness' ? '🏋️'
          : indSlug === 'salon' ? '✂️'
          : indSlug === 'retail' ? '🛍️'
          : indSlug === 'automotive' ? '🔧'
          : indSlug === 'education' ? '🎓'
          : indSlug === 'events' ? '🎉'
          : indSlug === 'travel' ? '✈️'
          : indSlug === 'clinic' ? '🩺'
          : businessCategory.toLowerCase().includes('cafe') ? '☕'
          : '⭐'
        );
        const bg = templateData?.theme?.cardBackground || '#162017';
        const accent = primaryAccent || templateData?.theme?.primaryAccent || '#f97316';

        return (
          <div
            className="ng-scene-wrapper dynamic-industry-hero"
            style={{
              minHeight: '150px',
              background: `linear-gradient(135deg, ${bg} 0%, ${accent}25 100%)`,
              borderBottom: `2px solid ${accent}`,
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              justifyContent: 'center',
              padding: '22px 16px',
              textAlign: 'center',
            }}
          >
            <span style={{ fontSize: '2.6rem', marginBottom: '8px' }}>{icon}</span>
            <span
              style={{
                display: 'inline-block',
                backgroundColor: accent,
                color: '#ffffff',
                fontSize: '11px',
                fontWeight: '700',
                padding: '3px 10px',
                borderRadius: '9999px',
                textTransform: 'uppercase',
                letterSpacing: '0.5px',
                marginBottom: '6px',
              }}
            >
              {badge}
            </span>
            <span style={{ fontSize: '13px', color: '#94a3b8' }}>
              {templateData?.template?.name || businessCategory || 'Hospitality Review Assistant'}
            </span>
          </div>
        );
      })()}

      <div
        ref={reviewCardRef}
        className={`ng-card ${!reviewStarted ? 'ng-initial-card' : 'ng-expanded-card'}`}
      >
        {/* ── HEADER ─────────────────────────────────────────────────────── */}
        <header className="ng-header">
          {(businessId === 'default_business' || businessId === 'nasta_ghar') ? (
            <>
              <h1 className="ng-brand-name">નાસ્તા ઘર</h1>
              <p className="ng-brand-sub">Homestyle Breakfast & Chai • Rajkot</p>
            </>
          ) : (
            <>
              <h1 className="ng-brand-name">{businessName || 'Review Assistant'}</h1>
              <p className="ng-brand-sub">{businessDescription || businessCategory || 'Review Assistant'}</p>
            </>
          )}
          {tableParam && (
            <span className="ng-table-pill">
              📍 {terminology?.touchpoint_noun && !tableParam.toLowerCase().includes(terminology.touchpoint_noun.toLowerCase())
                  ? `${terminology.touchpoint_noun} ${tableParam}`
                  : tableParam}
            </span>
          )}
        </header>

        {/* ── SECTION 1: RATING ─────────────────────────────────────────── */}
        <section className="ng-section" aria-label="Rating selection">
          <h2 className="ng-section-title">{t.howWasVisit}</h2>
          <p className="ng-section-sub">{t.tapStar}</p>

          <div className="ng-stars-row" role="radiogroup" aria-label="Star rating">
            {[1, 2, 3, 4, 5].map((s) => (
              <button
                key={s}
                type="button"
                className={`ng-star ${activeRating >= s ? 'lit' : ''}`}
                onClick={() => handleRating(s)}
                onMouseEnter={() => setHoverRating(s)}
                onMouseLeave={() => setHoverRating(0)}
                aria-label={`${s} star${s > 1 ? 's' : ''}`}
                aria-pressed={activeRating >= s}
              >
                ★
              </button>
            ))}
          </div>

          <div className="ng-rating-label">
            <span className="ng-rating-emoji">{ratingLabel.emoji}</span>
            <span>{ratingLabel.text}</span>
          </div>

          {!reviewStarted && (
            <button
              type="button"
              className="ng-btn-primary ng-btn-continue-initial"
              onClick={handleContinueReview}
            >
              {t.continueBtn}
            </button>
          )}
        </section>

        {reviewStarted && (
          <>
            <div className="ng-section-divider" aria-hidden="true" />

            {/* ── SECTION 2: TOPICS / HIGHLIGHTS (Automatic detected language applied, no manual language selector) ── */}
            <section ref={topicsSectionRef} className="ng-section ng-fade-in" aria-label="Visit highlights">
              <h2 className="ng-section-title">{t.whatStoodOut}</h2>
              <p className="ng-section-sub">{t.pickMatched}</p>

              <div className="ng-chips-grid">
                {availableTopics.map(({ label, icon }) => {
                  const selected = selectedTopics.includes(label);
                  return (
                    <button
                      key={label}
                      type="button"
                      className={`ng-chip ${selected ? 'selected' : ''}`}
                      onClick={() => toggleTopic(label)}
                      aria-pressed={selected}
                    >
                      <span className="ng-chip-icon">{icon}</span>
                      <span>{getLocalizedTopic(label, language)}</span>
                    </button>
                  );
                })}
                <button
                  type="button"
                  className={`ng-chip ng-chip-neutral ${nothingSpecific ? 'selected' : ''}`}
                  onClick={handleNothingSpecific}
                  aria-pressed={nothingSpecific}
                >
                  <span className="ng-chip-icon">—</span>
                  <span>{t.nothingSpecific}</span>
                </button>
              </div>

              <div className="ng-note-wrap">
                <label htmlFor="ng-note" className="ng-note-label">
                  {t.personalNote} <span className="ng-optional">({t.optional})</span>
                </label>
                <input
                  id="ng-note"
                  type="text"
                  className="ng-note-input"
                  placeholder={
                    industryId === 'restaurant'
                      ? t.notePlaceholder
                      : (language === 'hindi'
                          ? 'Jaise ki prompt service, accha anubhav!'
                          : language === 'gujarati'
                            ? 'Jem ke saras vyavastha, saro anubhav!'
                            : 'e.g. Prompt service, friendly staff, great experience!')
                  }
                  value={personalNote}
                  onChange={(e) => {
                    const val = e.target.value;
                    setPersonalNote(val);
                    saveDraft(businessId, { personalNote: val });
                  }}
                  maxLength={100}
                  data-gramm="false"
                  data-enable-grammarly="false"
                />
              </div>
            </section>

            <div className="ng-section-divider" aria-hidden="true" />

            {/* ── SECTION 3: REVIEW IDEAS / CUSTOM EDITOR ───────────────────── */}
            {!showCustomEditor ? (
              <section className="ng-section" aria-label="Review suggestions">
                <div className="ng-ideas-header">
                  <h2 className="ng-section-title">{t.reviewIdeas}</h2>
                  <p className="ng-section-sub">{t.tapFavourite}</p>
                  {showQueueWaitBanner && (
                    <div className="ng-updating-badge" role="status" aria-live="polite">
                      <span>✨</span>
                      <span>{t.preparingQueue}</span>
                    </div>
                  )}
                </div>

                {ideasError && (
                  <div className="ng-ideas-error-banner" role="alert">
                    <div className="ng-ideas-error-content">
                      <span className="ng-ideas-error-icon">⚠️</span>
                      <span className="ng-ideas-error-text">{ideasOverloaded ? t.overloadMsg : t.errorRefresh}</span>
                    </div>
                    <button
                      type="button"
                      className="ng-btn-retry-ideas"
                      onClick={() => fetchAiIdeas(true)}
                      disabled={loadingIdeas}
                    >
                      {loadingIdeas ? t.retrying : t.retry}
                    </button>
                  </div>
                )}

                <div className="ng-ideas-list">
                  {ideas.map((idea, i) => (
                    <div
                      key={idea.id || i}
                      className={`ng-idea-card ${selectedIdeaId === idea.id ? 'picked' : ''}`}
                      onClick={() => handlePostDirectly(idea)}
                      role="button"
                      tabIndex={0}
                      aria-label={`Option ${i + 1}: ${idea.text}`}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault();
                          handlePostDirectly(idea);
                        }
                      }}
                    >
                      <div className="ng-idea-meta">
                        <span className="ng-idea-num">{getStyleLabel(idea.focus, language) || `Option ${i + 1}`}</span>
                        <span className="ng-idea-lang">{getLanguageLabel(language)}</span>
                        <span className="ng-idea-stars">{'★'.repeat(rating)}</span>
                      </div>
                      <p className="ng-idea-text">"{idea.text}"</p>
                      <div className="ng-idea-action">
                        <span>{t.useThisReview}</span>
                      </div>
                    </div>
                  ))}
                </div>

                <div className="ng-divider"><span>or</span></div>

                <button
                  type="button"
                  className="ng-btn-write-own"
                  aria-expanded={showCustomEditor}
                  aria-controls="ng-custom-editor-section"
                  onClick={() => {
                    setSelectedIdeaId('custom');
                    if (!draftReview) setDraftReview('');
                    setShowCustomEditor(true);
                    setTimeout(() => editorRef.current?.scrollIntoView({ behavior: 'smooth' }), 50);
                  }}
                >
                  {t.writeOwn}
                </button>
              </section>
            ) : (
              <section id="ng-custom-editor-section" ref={editorRef} className="ng-section ng-fade-in" aria-label="Custom review editor">
                <div className="ng-editor-header">
                  <h2 className="ng-section-title" style={{ margin: 0 }}>{t.writeTitle}</h2>
                  <span className="ng-char-pill">{draftReview.length} {t.chars}</span>
                </div>
                <p className="ng-section-sub">{t.writeSub}</p>

                <div className="ng-textarea-wrap">
                  <textarea
                    className="ng-textarea"
                    rows={5}
                    value={draftReview}
                    onChange={(e) => {
                      const val = e.target.value;
                      isDraftManuallyEditedRef.current = Boolean(val.trim());
                      setDraftReview(val);
                      if (draftWarnings.length > 0) setDraftWarnings([]);
                      saveDraft(businessId, { draftReview: val });
                    }}
                    placeholder={t.feedbackPlaceholder}
                    data-gramm="false"
                    data-enable-grammarly="false"
                  />
                </div>

                {draftWarnings.length > 0 && (
                  <div className="ng-ideas-error-banner" role="status" style={{ marginBottom: '12px' }}>
                    <div className="ng-ideas-error-content">
                      <span className="ng-ideas-error-icon">ℹ️</span>
                      <span className="ng-ideas-error-text">{draftWarnings[0]}</span>
                    </div>
                  </div>
                )}

                <div className="ng-editor-tools">
                  <button
                    type="button"
                    className="ng-btn-tool"
                    onClick={handleMakeNatural}
                    disabled={isRegenerating || !draftReview.trim()}
                  >
                    {showQueueWaitBanner ? t.preparingQueue : (isRegenerating ? t.refiningNatural : t.makeNatural)}
                  </button>
                  <button
                    type="button"
                    className="ng-btn-tool"
                    onClick={() => setShowCustomEditor(false)}
                  >
                    {t.backToIdeas}
                  </button>
                </div>

                {generateOverloaded && !isRegenerating && (
                  <div className="ng-ideas-error-banner" role="alert" style={{ marginBottom: '12px' }}>
                    <div className="ng-ideas-error-content">
                      <span className="ng-ideas-error-icon">⚠️</span>
                      <span className="ng-ideas-error-text">{t.overloadMsg}</span>
                    </div>
                    <button
                      type="button"
                      className="ng-btn-retry-ideas"
                      onClick={handleMakeNatural}
                      disabled={isRegenerating}
                    >
                      {t.retry}
                    </button>
                  </div>
                )}

                <div className="ng-google-notice">
                  {t.googleNotice}
                </div>

                <button
                  type="button"
                  className="ng-btn-primary ng-btn-cta"
                  onClick={handleContinueToGoogle}
                  disabled={!draftReview.trim()}
                >
                  {t.copyAndOpenGoogle}
                </button>
              </section>
            )}

            {/* ── SECTION 4: PRIVATE FEEDBACK PROMPT ────────────────────────── */}
            <div className="ng-private-prompt">
              {rating <= 3 ? t.privatePromptBad : t.privatePromptGood}
              <button type="button" className="ng-link-btn" onClick={() => setShowPrivate(true)}>
                {t.sendPrivateNote}
              </button>
            </div>
          </>
        )}
      </div>

      {/* ════════ FLOATING COPY TOAST ════════ */}
      {showCopyToast && (
        <div className="ng-toast" role="alert">
          <span className="ng-toast-icon">📋</span>
          <span className="ng-toast-msg">
            {copied
              ? (language === 'hindi'
                  ? "आपकी समीक्षा कॉपी हो गई है ✓ गूगल मैप्स पर 'Write a review' टैप करें, यही रेटिंग चुनकर समीक्षा पेस्ट करें।"
                  : language === 'gujarati'
                  ? "તમારી સમીક્ષા કૉપિ થઈ ગઈ છે ✓ ગૂગલ મેપ્સ પર 'Write a review' ટૅપ કરો, આ જ રેટિંગ પસંદ કરીને પેસ્ટ કરો."
                  : "Your review is copied ✓ On Google Maps, tap 'Write a review', select the same rating, and paste.")
              : (language === 'hindi'
                  ? "समीक्षा कॉपी नहीं हो सकी। दोबारा प्रयास करने के लिए 'समीक्षा कॉपी करें' पर टैप करें।"
                  : language === 'gujarati'
                  ? "સમીક્ષા કૉપિ થઈ શકી નથી. ફરી પ્રયાસ કરવા માટે 'સમીક્ષા કૉપિ કરો' પર ટૅપ કરો."
                  : "Review could not be copied. Tap 'Copy Review' to try again.")}
          </span>
        </div>
      )}

      {/* ════════ HANDOFF MODAL ════════ */}
      {handoffOpen && (
        <div className="ng-modal-backdrop">
          <div className="ng-modal ng-modal-bounce">
            <div className="ng-modal-icon">📋</div>
            <h3 className="ng-modal-title">
              {copyingReview
                ? (language === 'hindi' ? 'समीक्षा तैयार हो रही है…' : language === 'gujarati' ? 'સમીક્ષા તૈયાર થઈ રહી છે…' : 'Preparing your review…')
                : copied
                ? (language === 'hindi' ? 'समीक्षा क्लिपबोर्ड पर कॉपी हो गई ✓' : language === 'gujarati' ? 'સમીક્ષા ક્લિપબોર્ડ પર કૉપિ થઈ ગઈ ✓' : 'Review Copied to Clipboard ✓')
                : (language === 'hindi' ? 'समीक्षा कॉपी करके आगे बढ़ें' : language === 'gujarati' ? 'સમીક્ષા કૉપિ કરીને આગળ વધો' : 'Copy Your Review to Continue')}
            </h3>
            <p className="ng-modal-body">
              {copyingReview ? (
                language === 'hindi' ? (
                  <>आपकी समीक्षा तैयार है। क्लिपबोर्ड पर कॉपी कर रहे हैं और गूगल मैप्स खोल रहे हैं…</>
                ) : language === 'gujarati' ? (
                  <>તમારી સમીક્ષા તૈયાર છે. ક્લિપબોર્ડ પર કૉપિ કરી રહ્યા છીએ અને ગૂગલ મેપ્સ ખોલી રહ્યા છીએ…</>
                ) : (
                  <>Preparing your review. Copying to clipboard and opening Google Maps…</>
                )
              ) : copied ? (
                language === 'hindi' ? (
                  <>
                    आपकी समीक्षा कॉपी हो गई है ✓ आपने यहाँ <strong>{rating}★</strong> चुने हैं। गूगल मैप्स पर <strong>Write a review</strong> पर टैप करें, यही रेटिंग चुनें और समीक्षा पेस्ट करें।
                  </>
                ) : language === 'gujarati' ? (
                  <>
                    તમારી સમીક્ષા કૉપિ થઈ ગઈ છે ✓ તમે અહીં <strong>{rating}★</strong> પસંદ કર્યા છે. ગૂગલ મેપ્સ પર <strong>Write a review</strong> ટૅપ કરો, આ જ રેટિંગ પસંદ કરો અને સમીક્ષા પેસ્ટ કરો.
                  </>
                ) : (
                  <>
                    Your review is copied ✓ You selected <strong>{rating}★</strong> here. On Google Maps, tap <strong>Write a review</strong>, select the same rating, then paste your review.
                  </>
                )
              ) : (
                language === 'hindi' ? (
                  <>
                    समीक्षा कॉपी नहीं हो सकी। नीचे दी गई समीक्षा को कॉपी करें और गूगल मैप्स पर पेस्ट करें (आपने यहाँ <strong>{rating}★</strong> चुने थे)।
                  </>
                ) : language === 'gujarati' ? (
                  <>
                    સમીક્ષા કૉપિ થઈ શકી નથી. નીચે આપેલી સમીક્ષા કૉપિ કરો અને ગૂગલ મેપ્સ પર પેસ્ટ કરો (તમે અહીં <strong>{rating}★</strong> પસંદ કર્યા હતા).
                  </>
                ) : (
                  <>
                    Review copy failed. Your selected review is saved below; copy it manually and paste into Google Maps (you selected <strong>{rating}★</strong> here).
                  </>
                )
              )}
            </p>

            <div className="ng-modal-steps">
              <div className="ng-modal-step">
                <span className="ng-modal-step-num">1</span>
                <span>
                  {language === 'hindi'
                    ? <>गूगल पर वही रेटिंग चुनें जो यहाँ चुनी थी (आपने <strong>{rating} स्टार</strong> चुने हैं)</>
                    : language === 'gujarati'
                    ? <>ગૂગલ પર એ જ રેટિંગ પસંદ કરો જે અહીં પસંદ કર્યું હતું (તમે <strong>{rating} સ્ટાર</strong> પસંદ કર્યા છે)</>
                    : <>Choose the rating that reflects your visit on Google (you selected <strong>{rating} stars</strong> here)</>}
                </span>
              </div>
              <div className="ng-modal-step">
                <span className="ng-modal-step-num">2</span>
                <span>
                  {copyingReview
                    ? (language === 'hindi' ? 'चुनी गई समीक्षा कॉपी हो रही है…' : language === 'gujarati' ? 'પસંદ કરેલી સમીક્ષા કૉપિ થઈ રહી છે…' : 'Copying selected review…')
                    : copied
                    ? (language === 'hindi'
                        ? <>कॉपी की गई समीक्षा को <strong>Paste</strong> करें (स्क्रीन पर देर तक दबाकर Paste करें)</>
                        : language === 'gujarati'
                        ? <>કૉપિ કરેલી સમીક્ષાને <strong>Paste</strong> કરો (સ્ક્રીન પર લોંગ-પ્રેસ કરીને Paste કરો)</>
                        : <><strong>Paste</strong> the copied review (use your device's Paste command, or long-press → Paste on mobile)</>)
                    : (language === 'hindi'
                        ? <>नीचे से समीक्षा कॉपी करें और गूगल पर <strong>Paste</strong> करें</>
                        : language === 'gujarati'
                        ? <>નીચેથી સમીક્ષા કૉપિ કરો અને ગૂગલ પર <strong>Paste</strong> કરો</>
                        : <>Copy the review below, then <strong>paste</strong> it into Google</>)}
                </span>
              </div>
              <div className="ng-modal-step">
                <span className="ng-modal-step-num">3</span>
                <span>
                  {language === 'hindi'
                    ? <>समीक्षा जाँचें और गूगल के <strong>Post</strong> बटन पर टैप करें।</>
                    : language === 'gujarati'
                    ? <>સમીક્ષા તપાસો અને ગૂગલના <strong>Post</strong> બટન પર ટૅપ કરો.</>
                    : <>Review it, then tap Google's <strong>Post</strong> button when you're ready.</>}
                </span>
              </div>
            </div>

            <div className="ng-preview-box">
              <p className="ng-preview-text">"{draftReview}"</p>
              <button
                type="button"
                className="ng-btn-copy-mini"
                disabled={copyingReview}
                onClick={async () => {
                  const ok = await copyTextToClipboard(draftReview);
                  setCopied(ok);
                  setCopyAgainSuccess(ok);
                  logEvent(ok ? 'review_clipboard_success' : 'review_clipboard_failed', { review_id: selectedIdeaId });
                  if (ok) setTimeout(() => setCopyAgainSuccess(false), 2000);
                }}
              >
                {copyAgainSuccess
                  ? '✓ Copied!'
                  : copied
                  ? (language === 'hindi' ? '📋 दोबारा कॉपी करें' : language === 'gujarati' ? '📋 ફરી કૉપિ કરો' : '📋 Copy Again')
                  : (language === 'hindi' ? '📋 समीक्षा कॉपी करें' : language === 'gujarati' ? '📋 સમીક્ષા કૉપિ કરો' : '📋 Copy Review')}
              </button>
            </div>

            <div className="ng-modal-actions">
              <button
                type="button"
                className="ng-btn-primary"
                disabled={copyingReview}
                onClick={() => {
                  if (!isSafeGoogleUrl(googleReviewUrl)) {
                    console.error('Blocked redirect to unsafe review URL destination:', googleReviewUrl);
                    return;
                  }
                  logEvent('google_maps_redirect', { destination: googleReviewUrl });
                  clearSessionDraft(businessId);
                  window.location.href = googleReviewUrl;
                }}
              >
                {language === 'hindi' ? '↗ गूगल मैप्स खोलें' : language === 'gujarati' ? '↗ ગૂગલ મેપ્સ ખોલો' : '↗ Continue to Google Maps'}
              </button>
              <button
                type="button"
                className="ng-btn-secondary"
                onClick={() => setHandoffOpen(false)}
              >
                {language === 'hindi' ? 'पूर्ण ✓' : language === 'gujarati' ? 'થઈ ગયું ✓' : 'Done ✓'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ════════ PRIVATE FEEDBACK MODAL ════════ */}
      {showPrivate && (
        <div className="ng-modal-backdrop">
          <div className="ng-modal ng-modal-bounce">
            <h3 className="ng-modal-title">
              {terminology?.private_feedback_title
                ? `${terminology.private_feedback_title} — ${businessName || BRAND.name}`
                : `${t.directNoteTo} ${businessName || BRAND.name}`}
            </h3>
            <p className="ng-modal-body">{t.sharePrivately}</p>

            {privateSent ? (
              <div className="ng-private-success">
                <span style={{ fontSize: '2rem' }}>💌</span>
                <h4>{t.thankYou}</h4>
                <p>{t.feedbackSentMsg}</p>
                <button
                  type="button"
                  className="ng-btn-primary"
                  onClick={() => setShowPrivate(false)}
                  style={{ marginTop: '1rem' }}
                >
                  {t.close}
                </button>
              </div>
            ) : (
              <form onSubmit={handlePrivateFeedback} className="ng-private-form">
                {privateError && <p className="warning-box" role="alert">{privateError}</p>}
                <textarea
                  className="ng-textarea"
                  rows={4}
                  placeholder={t.feedbackPlaceholder}
                  value={privateNote}
                  onChange={(e) => setPrivateNote(e.target.value)}
                  required
                  data-gramm="false"
                  data-enable-grammarly="false"
                />
                <input
                  type="text"
                  className="ng-note-input"
                  placeholder={t.contactPlaceholder}
                  value={privateContact}
                  onChange={(e) => setPrivateContact(e.target.value)}
                  style={{ marginTop: '0.75rem' }}
                />
                <div className="ng-modal-actions" style={{ marginTop: '1.25rem' }}>
                  <button type="submit" className="ng-btn-primary" disabled={isSubmittingPrivate}>
                    {isSubmittingPrivate ? t.sending : t.sendToTeam}
                  </button>
                  <button type="button" className="ng-btn-secondary" onClick={() => setShowPrivate(false)}>
                    {t.cancel}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}

      {/* ════════ CLIPBOARD INFORMATION ════════ */}
      {!cookieConsent && (
        <div className="ng-cookie-bar" role="region" aria-label="Review and clipboard information">
          <div className="ng-cookie-content">
            <span className="ng-cookie-emoji">🍪</span>
            <div className="ng-cookie-msg">
              {t.cookieMsg}
            </div>
          </div>
          <button
            type="button"
            className="ng-cookie-btn"
            onClick={handleAcceptConsent}
          >
            {t.gotIt}
          </button>
        </div>
      )}
    </div>
  );
}
