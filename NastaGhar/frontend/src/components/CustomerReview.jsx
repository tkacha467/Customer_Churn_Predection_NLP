import { useState, useEffect, useRef } from 'react';
import RestaurantWorld from './RestaurantWorld';
import TemplateRenderer from '../templates/TemplateRenderer';
import { apiFetch } from '../lib/api';
import { applyBusinessBrowserBranding } from '../lib/browserBranding';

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

const normalizeLanguageChoice = (raw) => {
  const l = String(raw || '').toLowerCase().trim();
  if (!l || l === 'auto') return null;
  if (l === 'gu' || l.startsWith('gu-') || l.startsWith('gu_') || l.includes('guj')) return 'gujarati';
  if (l === 'hi' || l.startsWith('hi-') || l.startsWith('hi_') || l.includes('hin')) return 'hindi';
  if (l === 'en' || l.startsWith('en-') || l.startsWith('en_') || l.includes('eng')) return 'english';
  return null;
};

const detectBrowserLanguage = () => {
  try {
    const browserLangs = Array.isArray(navigator?.languages) && navigator.languages.length > 0
      ? navigator.languages
      : [navigator?.language || ''];
    for (const lang of browserLangs) {
      const normalized = normalizeLanguageChoice(lang);
      if (normalized) return normalized;
    }
  } catch {
    // Restricted environment fallback
  }
  return 'english';
};

export const LANGUAGE_SWITCHER_OPTIONS = [
  { key: 'english', label: 'English', shortLabel: 'EN' },
  { key: 'hindi', label: 'Hindi', shortLabel: 'HI' },
  { key: 'gujarati', label: 'Gujarati', shortLabel: 'GU' },
];

const getLanguageLabel = (l) => {
  if (l === 'hindi') return 'Hindi';
  if (l === 'gujarati') return 'Gujarati';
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
    if (f.includes('short') || f.includes('tunku')) return 'Tunku & Swabhavik';
    if (f.includes('detail') || f.includes('vigat')) return 'Vigatvar & Vyaktigat';
    if (f.includes('medium') || f.includes('simple') || f.includes('person') || f.includes('madhyam')) return 'Madhyam & Spasht';
    return focus || 'Vikalp';
  }
  if (l.includes('hin')) {
    if (f.includes('short') || f.includes('chhota')) return 'Chhota & Swabhavik';
    if (f.includes('detail') || f.includes('vistr')) return 'Vistrit & Vyaktigat';
    if (f.includes('medium') || f.includes('simple') || f.includes('person') || f.includes('madhyam')) return 'Madhyam & Spasht';
    return focus || 'Vikalp';
  }
  if (f.includes('short')) return 'Short & Natural';
  if (f.includes('detail')) return 'Detailed & Personal';
  if (f.includes('medium') || f.includes('simple') || f.includes('person')) return 'Medium & Expressive';
  return focus || 'Option';
};

export const TOPIC_TRANSLATIONS = {
  gujarati: {
    'Breakfast': 'Nashto',
    'Chai & Tea': 'Cha ane Pina',
    'Chai & Beverages': 'Cha ane Beverages',
    'Snacks': 'Farsan ane Snacks',
    'Taste & Flavour': 'Swad ane Quality',
    'Friendly Staff': 'Staff no Vyavahar',
    'Cleanliness': 'Swachhta',
    'Value for Money': 'Vajbi Bhav',
    'Quick Service': 'Zadapthi Service',
    'Service Speed': 'Service Speed',
    'Staff Hospitality': 'Staff no Vyavahar',
    'Food Quality': 'Khavanu Quality',
    'Ambiance & Seating': 'Vatavaran ane Bethak',
    'Ambience & Seating': 'Vatavaran ane Bethak',
    'Chai / Coffee': 'Cha ane Coffee',
    'Coffee': 'Coffee',
    'Tea': 'Cha',
    'Chai': 'Cha',
    'Freshness': 'Tajgi',
    'Taste': 'Swad',
    'Service': 'Service',
    'Food & Taste': 'Khavanu ane Swad',
    'Ambience': 'Vatavaran',
    'Ambiance': 'Vatavaran',
    'Sitting Area': 'Bethak Vyavastha',
    'Room Cleanliness': 'Room ni Swachhta',
    'Check-in Experience': 'Check-in Anubhav',
    'Bed Comfort': 'Bed no Aaram',
    'Breakfast & Dining': 'Nashto ane Dining',
    'Amenities & Wi-Fi': 'Suvidha ane Wi-Fi',
    'Quiet & Restful Stay': 'Shant ane Aaramdayak Stay',
    'Equipment Variety & Quality': 'Equipment Variety ane Quality',
    'Trainer Guidance': 'Trainer nu Margdarshan',
    'Gym Cleanliness': 'Gym ni Swachhta',
    'Locker Rooms & Showers': 'Locker Room ane Shower',
    'Atmosphere & Music': 'Vatavaran ane Music',
    'Crowd Management': 'Bhid Vyavasthapan',
    'Membership Value': 'Membership Value',
    'Stylist & Therapist Skill': 'Stylist ane Therapist Skill',
    'Hygiene & Sanitization': 'Swachhta ane Sanitization',
    'Relaxing Ambience': 'Aaramdayak Vatavaran',
    'Service Timeliness': 'Samaysar Service',
    'Product Quality': 'Product Quality',
    'Personal Consultation': 'Vyaktigat Salah',
    'Product Selection & Variety': 'Product Variety',
    'Staff Helpfulness': 'Staff ni Madad',
    'Store Cleanliness & Layout': 'Store Swachhta ane Layout',
    'Billing Speed & Checkout': 'Zadapi Billing',
    'Fair Pricing & Offers': 'Vajbi Kimat ane Offers',
    'Return & Exchange Ease': 'Return ane Exchange',
    'Repair & Workmanship Quality': 'Repair ane Kaam Quality',
    'Turnaround Time': 'Samaysar Kaam',
    'Transparent Estimate & Billing': 'Spasht Billing',
    'Advisor Professionalism': 'Advisor nu Kaam',
    'Facility Cleanliness & Lounge': 'Cleanliness ane Lounge',
    'Vehicle Handover Inspection': 'Vehicle Handover Check',
    'Faculty Expertise & Teaching': 'Faculty Teaching',
    'Doubt Resolution Support': 'Doubt Solution Support',
    'Study Material Quality': 'Study Material Quality',
    'Classroom Infrastructure': 'Classroom Suvidha',
    'Student Progress Tracking': 'Progress Tracking',
    'Administrative Courtesy': 'Admin Sahkar',
    'Venue Ambience & Decor': 'Venue ane Decor',
    'Event Coordination & Management': 'Event Management',
    'Catering & Food Quality': 'Catering ane Khavanu',
    'Sound, Lighting & AV Setup': 'Sound ane Lighting',
    'Valet & Parking Convenience': 'Parking Suvidha',
    'Cleanliness & Restrooms': 'Swachhta ane Washroom',
    'Itinerary Execution & Planning': 'Tour Planning',
    'Tour Guide Knowledge': 'Tour Guide Mahiti',
    'Vehicle & Transport Comfort': 'Travel Aaram',
    'Hotel & Stay Arrangements': 'Hotel Vyavastha',
    'Communication & Promptness': 'Samvad ane Samaysarta',
    'Safety & Care': 'Salamati ane Kalji',
    'Doctor Demeanor & Empathy': 'Doctor no Vyavahar',
    'Waiting Time Management': 'Waiting Time',
    'Clinic Cleanliness & Hygiene': 'Clinic ni Swachhta',
    'Staff Courteousness': 'Staff nu Vartan',
    'Appointment Booking Ease': 'Appointment Booking',
    'Clear Explanations': 'Spasht Samjuti',
    'Service Quality': 'Service Quality',
    'Promptness & Timeliness': 'Zadap ane Samaysarta',
    'Cleanliness & Organization': 'Swachhta ane Vyavastha',
    'Overall Experience': 'Ekandar Anubhav',
  },
  hindi: {
    'Breakfast': 'Nashta',
    'Chai & Tea': 'Chai aur Peya',
    'Chai & Beverages': 'Chai aur Beverages',
    'Snacks': 'Nashta aur Snacks',
    'Taste & Flavour': 'Swad aur Quality',
    'Friendly Staff': 'Milansar Staff',
    'Cleanliness': 'Saf-Safai',
    'Value for Money': 'Kifayati Daam',
    'Quick Service': 'Tez Service',
    'Service Speed': 'Service Speed',
    'Staff Hospitality': 'Staff ka Vyavahar',
    'Food Quality': 'Khane ki Quality',
    'Ambiance & Seating': 'Mahol aur Baithak',
    'Ambience & Seating': 'Mahol aur Baithak',
    'Chai / Coffee': 'Chai aur Coffee',
    'Coffee': 'Coffee',
    'Tea': 'Chai',
    'Chai': 'Chai',
    'Freshness': 'Tazgi',
    'Taste': 'Swad',
    'Service': 'Service',
    'Food & Taste': 'Khana aur Swad',
    'Ambience': 'Mahol',
    'Ambiance': 'Mahol',
    'Sitting Area': 'Baithak Vyavastha',
    'Room Cleanliness': 'Kamre ki Safai',
    'Check-in Experience': 'Check-in Anubhav',
    'Bed Comfort': 'Bed ka Aaram',
    'Breakfast & Dining': 'Nashta aur Dining',
    'Amenities & Wi-Fi': 'Suvidha aur Wi-Fi',
    'Quiet & Restful Stay': 'Shant aur Aaramdayak Stay',
    'Equipment Variety & Quality': 'Equipment Variety aur Quality',
    'Trainer Guidance': 'Trainer ka Margdarshan',
    'Gym Cleanliness': 'Gym ki Safai',
    'Locker Rooms & Showers': 'Locker Room aur Shower',
    'Atmosphere & Music': 'Mahol aur Music',
    'Crowd Management': 'Bhid Prabandhan',
    'Membership Value': 'Membership Value',
    'Stylist & Therapist Skill': 'Stylist aur Therapist Skill',
    'Hygiene & Sanitization': 'Safai aur Sanitization',
    'Relaxing Ambience': 'Sukoon bhara Mahol',
    'Service Timeliness': 'Samay par Service',
    'Product Quality': 'Product Quality',
    'Personal Consultation': 'Personal Salah',
    'Product Selection & Variety': 'Product Variety',
    'Staff Helpfulness': 'Staff ki Madad',
    'Store Cleanliness & Layout': 'Store Safai aur Layout',
    'Billing Speed & Checkout': 'Tez Billing',
    'Fair Pricing & Offers': 'Sahi Daam aur Offers',
    'Return & Exchange Ease': 'Return aur Exchange',
    'Repair & Workmanship Quality': 'Repair aur Kaam Quality',
    'Turnaround Time': 'Samay par Delivery',
    'Transparent Estimate & Billing': 'Spasht Billing',
    'Advisor Professionalism': 'Advisor ka Kaam',
    'Facility Cleanliness & Lounge': 'Safai aur Lounge',
    'Vehicle Handover Inspection': 'Vehicle Handover Check',
    'Faculty Expertise & Teaching': 'Faculty Teaching',
    'Doubt Resolution Support': 'Doubt Solution Support',
    'Study Material Quality': 'Study Material Quality',
    'Classroom Infrastructure': 'Classroom Suvidha',
    'Student Progress Tracking': 'Progress Tracking',
    'Administrative Courtesy': 'Admin Sahyog',
    'Venue Ambience & Decor': 'Venue aur Decor',
    'Event Coordination & Management': 'Event Management',
    'Catering & Food Quality': 'Catering aur Khana',
    'Sound, Lighting & AV Setup': 'Sound aur Lighting',
    'Valet & Parking Convenience': 'Parking Suvidha',
    'Cleanliness & Restrooms': 'Safai aur Washroom',
    'Itinerary Execution & Planning': 'Tour Planning',
    'Tour Guide Knowledge': 'Tour Guide Jankari',
    'Vehicle & Transport Comfort': 'Travel Aaram',
    'Hotel & Stay Arrangements': 'Hotel Vyavastha',
    'Communication & Promptness': 'Samvad aur Tatparta',
    'Safety & Care': 'Suraksha aur Dekhbhal',
    'Doctor Demeanor & Empathy': 'Doctor ka Vyavahar',
    'Waiting Time Management': 'Waiting Time',
    'Clinic Cleanliness & Hygiene': 'Clinic ki Safai',
    'Staff Courteousness': 'Staff ka Vyavahar',
    'Appointment Booking Ease': 'Appointment Booking',
    'Clear Explanations': 'Spasht Jankari',
    'Service Quality': 'Service Quality',
    'Promptness & Timeliness': 'Tezi aur Samay',
    'Cleanliness & Organization': 'Safai aur Vyavastha',
    'Overall Experience': 'Kul Anubhav',
  },
};

const TOPIC_TOKEN_GLOSSARY = {
  hindi: {
    food: 'khana', quality: 'quality', taste: 'swad', coffee: 'coffee', chai: 'chai', tea: 'chai',
    breakfast: 'nashta', snacks: 'snacks', service: 'service', staff: 'staff', friendliness: 'vyavahar',
    cleanliness: 'safai', hygiene: 'safai', ambience: 'mahol', ambiance: 'mahol',
    seating: 'baithak', sitting: 'baithak', value: 'kifayat', price: 'daam', parking: 'parking',
    room: 'kamra', stay: 'stay', comfort: 'aaram', wifi: 'Wi-Fi', 'wi-fi': 'Wi-Fi',
    freshness: 'tazgi', billing: 'billing', speed: 'speed', quick: 'tez', poolside: 'poolside', dining: 'dining',
  },
  gujarati: {
    food: 'khavanu', quality: 'quality', taste: 'swad', coffee: 'coffee', chai: 'cha', tea: 'cha',
    breakfast: 'nashto', snacks: 'snacks', service: 'service', staff: 'staff',
    cleanliness: 'swachhta', hygiene: 'swachhta', ambience: 'vatavaran', ambiance: 'vatavaran',
    seating: 'bethak', sitting: 'bethak', value: 'vajbi bhav', price: 'bhav', parking: 'parking',
    room: 'room', stay: 'stay', comfort: 'aaram', wifi: 'Wi-Fi', 'wi-fi': 'Wi-Fi',
    freshness: 'tajgi', billing: 'billing', speed: 'zadap', quick: 'zadapi', poolside: 'poolside', dining: 'dining',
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

  const conj = normLang === 'hindi' ? ' aur ' : ' ane ';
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
    stepRateLabel: 'Rate',
    stepHighlightsLabel: 'Highlights',
    stepShareLabel: 'Share',
    continueBtn: 'Continue →',
    seeSuggestionsBtn: 'See Review Suggestions →',
    selectedBadge: 'Selected',
    editBtn: 'Edit',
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
    tapReviewHint: 'Tap a review to copy it and open Google Reviews.',
    cardCopyOpenHint: 'Copy & open',
    privatePromptGood: 'Want to tell us privately? ',
    privatePromptBad: 'Want to tell the team what could have been better? ',
    feedbackChoiceQuestion: 'We value your feedback. Would you also like to share a private message with the business?',
    yesSendFeedback: 'Yes, send private feedback',
    noContinue: 'No, continue',
    sharePrivateFeedbackLink: 'Share private feedback',
    featuredHighlights: 'Specialties & Highlights',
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
    howWasVisit: 'Aapka anubhav kaisa raha?',
    tapStar: 'Apne anubhav ke hisaab se star chunein',
    stepRateLabel: 'Rate',
    stepHighlightsLabel: 'Pasand',
    stepShareLabel: 'Share',
    continueBtn: 'Aage badhein →',
    seeSuggestionsBtn: 'Review sujhav dekhein →',
    selectedBadge: 'Chuna gaya',
    editBtn: 'Badlein',
    ratings: {
      5: { text: 'Bahut pasand aaya!', emoji: '🤩' },
      4: { text: 'Kaafi achha laga', emoji: '😊' },
      3: { text: 'Thik-thak raha', emoji: '🙂' },
      2: { text: 'Khaas nahi tha', emoji: '😕' },
      1: { text: 'Achha nahi laga', emoji: '😞' },
    },
    whatStoodOut: 'Kya sabse achha laga?',
    pickMatched: 'Jo aapki visit me achha raha use chunein',
    nothingSpecific: 'Kuch khaas nahi',
    personalNote: 'Apni baat',
    optional: 'vaikalpik',
    notePlaceholder: 'Jaise: poha aur chai bahut hi swadisht thi! 😋',
    reviewIdeas: 'Review ke sujhav',
    tapFavourite: 'Pasandida review chunein aur Google Review kholein',
    refiningIdeas: 'Sujhav taiyar ho rahe hain...',
    useThisReview: 'Yeh review chunein →',
    writeOwn: '✍️ Apna review khud likhein',
    writeTitle: 'Apna review likhein',
    chars: 'akshar',
    writeSub: 'Post karne se pehle kuch bhi badal sakte hain — yeh aapke apne shabd hain!',
    makeNatural: '✨ Aur swabhavik banayein',
    refiningNatural: '✨ Sudhar jari hai...',
    backToIdeas: '← Wapas sujhav par jayein',
    googleNotice: 'Aapka review, aapke shabd. Google par paste karke khud post karein.',
    copyAndOpenGoogle: 'Copy karein aur Google Review kholein',
    tapReviewHint: 'Review copy karne aur Google Reviews kholne ke liye kisi card par tap karein.',
    cardCopyOpenHint: 'Copy & kholein',
    privatePromptGood: 'Kya humein niji taur par kuch batana chahte hain? ',
    privatePromptBad: 'Kya team ko batana chahte hain ki kya behtar ho sakta tha? ',
    feedbackChoiceQuestion: 'Humein aapke feedback ki qadr hai. Kya aap business ke saath koi niji sandesh bhi share karna chahenge?',
    yesSendFeedback: 'Haan, niji feedback bhejein',
    noContinue: 'Nahi, aage badhein',
    featuredHighlights: 'Khaas Items & Highlights',
    sendPrivateNote: 'Niji sandesh bhejein',
    sharePrivateFeedbackLink: 'Niji pratikriya bhejein',
    directNoteTo: 'Seedha sandesh:',
    sharePrivately: 'Aap hamari team se niji taur par kuch bhi share kar sakte hain.',
    feedbackPlaceholder: 'Apne vichar, sujhav ya pratikriya yahan likhein...',
    contactPlaceholder: 'Aapka naam ya contact (vaikalpik)',
    sendToTeam: 'Team ko bhejein',
    sending: 'Bheja ja raha hai...',
    cancel: 'Radd karein',
    close: 'Band karein',
    thankYou: 'Dhanyavaad!',
    feedbackSentMsg: 'Aapka sandesh seedha team tak pahunch gaya hai.',
    errorRefresh: 'Live sujhav load nahi ho sake. Dobara koshish karein ya khud likhein.',
    preparingQueue: 'Aapka review taiyar ho raha hai... Kripya thoda intezar karein.',
    overloadMsg: 'Abhi zyada requests aa rahi hain. Kripya dubara koshish karein.',
    retry: '🔄 Dobara koshish karein',
    retrying: 'Koshish jari hai...',
    cookieMsg: 'Review chunne par clipboard par copy ho jayega. Google par paste karke submit karein.',
    gotIt: 'Samajh gaya ✓',
  },
  gujarati: {
    howWasVisit: 'Tamaro anubhav kevo rahyo?',
    tapStar: 'Tamara anubhav mujab star pasand karo',
    stepRateLabel: 'Rate',
    stepHighlightsLabel: 'Pasandgi',
    stepShareLabel: 'Share',
    continueBtn: 'Aagal vadho →',
    seeSuggestionsBtn: 'Review sujhav juo →',
    selectedBadge: 'Pasand karelu',
    editBtn: 'Badlo',
    ratings: {
      5: { text: 'Khub j saras!', emoji: '🤩' },
      4: { text: 'Khub gamyu', emoji: '😊' },
      3: { text: 'Thik-thak rahyu', emoji: '🙂' },
      2: { text: 'Khas na hatu', emoji: '😕' },
      1: { text: 'Santosh na thayo', emoji: '😞' },
    },
    whatStoodOut: 'Shu sauthi vadhu gamyu?',
    pickMatched: 'Tamari mulakat sathe mel khati babto pasand karo',
    nothingSpecific: 'Khas kai nahi',
    personalNote: 'Tamari nondh',
    optional: 'vaikalpik',
    notePlaceholder: 'Jem ke: paua ane cha khub j swadisht hata! 😋',
    reviewIdeas: 'Review na sujhav',
    tapFavourite: 'Tamara manpasand review par tap kari Google Review kholo',
    refiningIdeas: 'Sujhav taiyar thai rahya che...',
    useThisReview: 'Aa review vapro →',
    writeOwn: '✍️ Tamaro potano review lakho',
    writeTitle: 'Tamaro review lakho',
    chars: 'akshar',
    writeSub: 'Post karta pehla kai pan badli shako cho — aa tamara potana shabdo che!',
    makeNatural: '✨ Vadhu swabhavik banavo',
    refiningNatural: '✨ Sudhari rahya chiye...',
    backToIdeas: '← Pacha sujhav par jao',
    googleNotice: 'Tamaro review, tamara shabdo. Google par paste kari jate post karo.',
    copyAndOpenGoogle: 'Copy kari ne Google Review kholo',
    tapReviewHint: 'Review copy karva ane Google Reviews kholva mate card par tap karo.',
    cardCopyOpenHint: 'Copy & kholo',
    privatePromptGood: 'Shu amne khangi ma kai janavva mango cho? ',
    privatePromptBad: 'Shu team sathe share karva mango cho ke shu vadhu saru thai shakyu hot? ',
    feedbackChoiceQuestion: 'Amne tamara feedback ni kimat che. Shu tame business sathe khangi sandesho pan share karva mango cho?',
    yesSendFeedback: 'Ha, khangi feedback moklo',
    noContinue: 'Na, aagal vadho',
    featuredHighlights: 'Khas Items & Highlights',
    sendPrivateNote: 'Khangi nondh moklo',
    directNoteTo: 'Sidhi nondh:',
    sharePrivately: 'Tame amari team sathe khangi ma kai pan share kari shako cho.',
    feedbackPlaceholder: 'Tamara vicharo, sujhav ke anya koi babat ahi lakho...',
    contactPlaceholder: 'Tamaru naam athva contact (vaikalpik)',
    sendToTeam: 'Team ne moklo',
    sending: 'Moklai rahyu che...',
    cancel: 'Radd karo',
    close: 'Bandh karo',
    thankYou: 'Aabhar!',
    feedbackSentMsg: 'Tamaro sandesho sidho team sudhi pahonchi gayo che.',
    errorRefresh: 'Live sujhav load thai shakya nathi. Fari prayas karo athva tamaro review lakho.',
    preparingQueue: 'Tamaro review taiyar thai rahyo che... Thodi raah juo.',
    overloadMsg: 'Hal samanya karta vadhu vinantio aavi rahi che. Fari prayas karo.',
    retry: '🔄 Fari prayas karo',
    retrying: 'Prayas chalu che...',
    cookieMsg: 'Review pasand karta j clipboard par copy thai jashe. Google par paste kari submit karo.',
    gotIt: 'Samji gaya ✓',
    sharePrivateFeedbackLink: 'Khangi pratibhav moklo',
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
    if (items.length === 2) return `${items[0]} aur ${items[1]}`;
    return `${items.slice(0, -1).join(', ')} aur ${items[items.length - 1]}`;
  }
  if (normLang === 'gujarati') {
    if (items.length === 2) return `${items[0]} ane ${items[1]}`;
    return `${items.slice(0, -1).join(', ')} ane ${items[items.length - 1]}`;
  }
  if (items.length === 2) return `${items[0]} and ${items[1]}`;
  return `${items.slice(0, -1).join(', ')}, and ${items[items.length - 1]}`;
};

const getIndustryVisitNoun = (indId = '', normLang = 'english') => {
  const id = String(indId || '').toLowerCase();
  const nouns = {
    hotel: { english: 'stay', hindi: 'stay', gujarati: 'stay' },
    fitness: { english: 'workout session', hindi: 'workout session', gujarati: 'workout session' },
    salon: { english: 'appointment', hindi: 'appointment', gujarati: 'appointment' },
    retail: { english: 'shopping visit', hindi: 'shopping visit', gujarati: 'shopping visit' },
    automotive: { english: 'service visit', hindi: 'service visit', gujarati: 'service visit' },
    education: { english: 'learning session', hindi: 'learning anubhav', gujarati: 'learning anubhav' },
    events: { english: 'event experience', hindi: 'event anubhav', gujarati: 'event anubhav' },
    travel: { english: 'trip experience', hindi: 'trip anubhav', gujarati: 'trip anubhav' },
    healthcare: { english: 'clinic visit', hindi: 'clinic visit', gujarati: 'clinic visit' },
  };
  if (nouns[id]) return nouns[id][normLang] || nouns[id].english;
  return 'visit';
};

// ─── STRICT GROUNDED MULTI-CATEGORY FALLBACK SUGGESTIONS (EN + Romanized HI/GU) ──
const FALLBACK_KEYWORD_EMOJI_POOLS = [
  [/coffee|cafe|espresso|latte|cappuccino|brew|chai|tea/i, ['☕', '🍵', '🥐']],
  [/dessert|sweet|cake|pastry|mithai|ice\s?cream|chocolate|bakery/i, ['🍰', '🍨', '🍯']],
  [/pizza|burger|pasta|biryani|thali|curry|spicy|taste|flavo[u]?r|food|dish|meal|breakfast|lunch|dinner|snack|menu|portion/i, ['🍽️', '😋', '🍲', '👌']],
  [/clean|hygiene|sanit|fresh|neat|tidy/i, ['✨', '🌿', '🧼']],
  [/ambien|decor|vibe|atmosphere|music|seating|comfort|cozy|warmth/i, ['🏡', '💫', '✨']],
  [/staff|service|hospitality|polite|friendly|waiter|crew|doctor|nurse|trainer|stylist|teacher/i, ['🙌', '😊', '🤝']],
  [/fast|quick|speed|wait|prompt|timely|delivery|packaging/i, ['⚡', '👌', '👍']],
  [/price|value|worth|affordable|budget|portion/i, ['💯', '👍', '🌟']],
  [/parking|location|access/i, ['📍', '👍', '✨']],
];

const FALLBACK_INDUSTRY_EMOJI_POOLS = {
  fitness: ['💪', '🏋️', '⚡', '🔥', '🙌'],
  gym: ['💪', '🏋️', '⚡', '🔥', '🙌'],
  healthcare: ['🩺', '💚', '🙏', '✨', '👍'],
  clinic: ['🩺', '💚', '🙏', '✨', '👍'],
  dental: ['😁', '🩺', '💚', '✨', '👍'],
  salon: ['💆', '💅', '✨', '🌿', '💖'],
  spa: ['💆', '🌿', '✨', '🕯️', '💖'],
  retail: ['🛍️', '✨', '👍', '😊', '🌟'],
  automotive: ['🚗', '🔧', '⚡', '👍', '✨'],
  hotel: ['🏨', '🛎️', '✨', '🌟', '😊'],
  education: ['📚', '🎓', '💡', '✨', '👍'],
  default: ['🍽️', '😊', '✨', '🌟', '👍'],
};

const pickFallbackEmojiCandidates = (ratingNum, aspects, note, indId) => {
  if (ratingNum <= 2) return [];
  if (ratingNum === 3) return ['🙂', '👍', '👌'];

  const textInputs = [...(aspects || []), note || ''].map((x) => String(x || '').trim()).filter(Boolean);
  const candidates = [];
  const pushUnique = (emoji) => {
    if (emoji && !candidates.includes(emoji)) candidates.push(emoji);
  };

  textInputs.forEach((entry) => {
    FALLBACK_KEYWORD_EMOJI_POOLS.forEach(([regex, pool]) => {
      if (regex.test(entry)) {
        pool.forEach(pushUnique);
      }
    });
  });

  const normalizedInd = String(indId || '').toLowerCase();
  const indKey = Object.keys(FALLBACK_INDUSTRY_EMOJI_POOLS).find((k) => k !== 'default' && normalizedInd.includes(k)) || 'default';
  FALLBACK_INDUSTRY_EMOJI_POOLS[indKey].forEach(pushUnique);
  ['✨', '🌟', '👍', '😊', '💛'].forEach(pushUnique);
  return candidates;
};

const computeProtectedRanges = (text, protectedStrings) => {
  const ranges = [];
  (protectedStrings || []).forEach((token) => {
    const clean = String(token || '').trim();
    if (!clean) return;
    let start = 0;
    while (start < text.length) {
      const idx = text.indexOf(clean, start);
      if (idx === -1) break;
      ranges.push([idx, idx + clean.length]);
      start = idx + clean.length;
    }
  });
  return ranges;
};

const isIndexProtected = (idx, ranges) => ranges.some(([s, e]) => idx > s && idx < e);

const insertFallbackEmojiSlot = (text, slot, emoji, protectedStrings) => {
  if (!text || !emoji) return text;
  if (text.includes(emoji)) return text;
  const trimmed = text.trim();
  const ranges = computeProtectedRanges(trimmed, protectedStrings);

  if (slot === 'prefix') {
    return `${emoji} ${trimmed}`;
  }

  if (slot === 'after_sentence_1') {
    const match = /([.!])(\s+)(\S)/.exec(trimmed);
    if (match) {
      const insertAt = match.index + 1;
      if (!isIndexProtected(insertAt, ranges)) {
        return `${trimmed.slice(0, insertAt)} ${emoji}${trimmed.slice(insertAt)}`;
      }
    }
  }

  if (slot === 'mid') {
    const sepRegex = /(?:;\s+|,\s+(?:and|with|though|par|pan|ane|aur)\s+|\s+(?:ane|aur|and|with)\s+)/gi;
    let m;
    while ((m = sepRegex.exec(trimmed)) !== null) {
      const insertAt = m.index + (m[0].startsWith(';') || m[0].startsWith(',') ? 1 : 0);
      if (insertAt >= 12 && insertAt <= trimmed.length - 12 && !isIndexProtected(insertAt, ranges)) {
        const before = trimmed.slice(0, insertAt).replace(/\s+$/, '');
        const after = trimmed.slice(insertAt).replace(/^\s+/, '');
        return `${before} ${emoji} ${after}`;
      }
    }
  }

  return `${trimmed} ${emoji}`;
};

const applyFallbackEmojiSlots = (text, slots, protectedStrings) => {
  let out = text.trim();
  (slots || []).forEach(([slot, emoji]) => {
    const next = insertFallbackEmojiSlot(out, slot, emoji, protectedStrings);
    // Guard against adjacent emojis (including variation selector U+FE0F)
    if (!/[\u{1F300}-\u{1FAFF}\u2600-\u27BF]\uFE0F?\s*[\u{1F300}-\u{1FAFF}\u2600-\u27BF]/u.test(next)) {
      out = next;
    }
  });
  return out;
};

export const getFallbackIdeas = (r, note = '', lang = 'english', bizName = '', aspects = [], indId = '', variationSeed = 0) => {
  const cleanNote = note && note.trim() ? note.trim().replace(/[.!]+$/, '') : '';
  const noteFragment = cleanNote ? ` ${cleanNote}.` : '';
  const l = (lang || 'english').toLowerCase();
  const normLang = l.includes('guj') ? 'gujarati' : (l.includes('hin') ? 'hindi' : 'english');
  const ratingNum = Math.max(1, Math.min(5, Number(r) || 5));

  // Keep business name readable in Latin script
  let name = (bizName || '').trim();
  if (!name || name === 'default_business' || name === 'default' || name === 'nasta_ghar' || name === 'nasta-ghar') {
    name = BRAND.name;
  }

  const visit = getIndustryVisitNoun(indId, normLang);
  const deduped = dedupeTopicsList(aspects);
  const localized = deduped.map((a) => getLocalizedTopic(a, normLang));
  const mid = localized.length >= 4 ? Math.ceil(localized.length / 2) : localized.length;
  const primaryTopics = joinLocalizedTopics(localized.slice(0, mid), normLang);
  const secondaryTopics = localized.length >= 4 ? joinLocalizedTopics(localized.slice(mid), normLang) : '';

  const emojiPool = pickFallbackEmojiCandidates(ratingNum, deduped, cleanNote, indId);
  const seed = Math.abs(Number(variationSeed) || 0);
  const pickAt = (offset) => (emojiPool.length > 0 ? emojiPool[(seed + offset) % emojiPool.length] : '');
  const e1 = pickAt(0);
  const e2 = pickAt(1) || e1;
  const e3 = pickAt(2) || e1;
  const e4 = pickAt(3) || e2;

  const opt1Slots = ratingNum >= 4
    ? [[seed % 2 === 0 ? 'end' : 'prefix', e1]]
    : (ratingNum === 3 ? [['end', e1]] : []);
  const opt2Slots = ratingNum === 5
    ? [['after_sentence_1', e2], ['mid', e3 !== e2 ? e3 : e1]]
    : (ratingNum === 4 ? [['after_sentence_1', e2]] : []);
  const opt3Slots = ratingNum === 5
    ? [['prefix', e3 !== e2 && e3 !== e1 ? e3 : e4], ['end', e4 !== e3 ? e4 : e1]]
    : (ratingNum === 4 ? [['mid', e3], ['end', e4 !== e3 ? e4 : e1]] : (ratingNum === 3 ? [['after_sentence_1', e2]] : []));

  let shortText = '';
  let mediumText = '';
  let detailedText = '';

  if (normLang === 'gujarati') {
    const secClause = secondaryTopics
      ? (ratingNum >= 4
        ? ` Sathe ${secondaryTopics} pan saras rahya.`
        : (ratingNum === 3 ? ` Sathe ${secondaryTopics} pan samanya rahya.` : ` Sathe ${secondaryTopics} par vadhare dhyan jaruri hatu.`))
      : '';
    if (ratingNum === 5) {
      shortText = primaryTopics
        ? `${name} nu ${primaryTopics} khub saras hatu, maro ${visit} sachche gamyo.${noteFragment}`
        : `${name} par maro ${visit} sachche khub saras ane yaadgar rahyo!${noteFragment}`;
      mediumText = primaryTopics
        ? `${name} ma ${visit} khub j saras rahyo! Ahi nu ${primaryTopics} kharekhar pasand aavyu.${secClause}${noteFragment} Fari thi zarur mulakat laish.`
        : `${name} ma ${visit} ekandare khub saras rahyo ane badhi vyavastha saras hati.${noteFragment} Fari thi zarur mulakat laish.`;
      detailedText = primaryTopics
        ? `Mane ${name} no ${visit} khub pasand aavyo. Khas kari ne ahi nu ${primaryTopics} kharekhar saras hatu ane aakhi mulakat aramdayak rahi.${secClause}${noteFragment} Jo tamne bharosemand jagya pasand hoy to aa jagya tamne pan gamse.`
        : `Mane ${name} no ${visit} khub pasand aavyo. Ahi nu aakhu vatavaran ane vyavastha mara mate khub sukhmay ane yaadgar rahi.${noteFragment} Aavi sari jagya par fari thi aavvanu jarur man thase.`;
    } else if (ratingNum === 4) {
      shortText = primaryTopics
        ? `${name} ma ${visit} saras rahyo ane ${primaryTopics} pasand aavyu.${noteFragment}`
        : `${name} ma ${visit} ekandare khub saro rahyo.${noteFragment}`;
      mediumText = primaryTopics
        ? `${name} par saru anubhav thayo. ${primaryTopics} dhyan thi sachvaya ane samay saras thayo.${secClause}${noteFragment} Ekandare santoshkarak mulakat rahi.`
        : `${name} par ekandare santoshkarak ${visit} rahi ane badhu vyavasthit hatu.${noteFragment} Ek saro anubhav rahyo.`;
      detailedText = primaryTopics
        ? `Mari najar ma ${name} ma ${primaryTopics} khub saru hatu ane badhu samay par vyavasthit rahyu.${secClause}${noteFragment} Ekandare ${visit} ma koi taklif na padi ane saro santosh thayo.`
        : `Samagra ${visit} daramyana ${name} par badhu shanti thi ane saras rite par padyu.${noteFragment} Ek visvasniya jagya tarike aa anubhav mane khub saro lagyo.`;
    } else if (ratingNum === 3) {
      shortText = primaryTopics
        ? `${name} ma ${visit} thik rahyo; ${primaryTopics} samanya hatu.${noteFragment}`
        : `${name} ma aaj ni ${visit} thik-thak rahi.${noteFragment}`;
      mediumText = primaryTopics
        ? `${name} ma ${visit} samanya rahyo. ${primaryTopics} thik hatu, pan thoda sudhara ni jagya che.${secClause}${noteFragment}`
        : `${name} ma ekandare samanya ${visit} rahi.${noteFragment} Thoda sudhara thi anubhav vadhu saro bani shake.`;
      detailedText = primaryTopics
        ? `Mari ${visit} daramyana ${name} ma ${primaryTopics} thik-thak rahyu, pan ketlik babto haju vadhu sari thai shake.${secClause}${noteFragment} Samanya ritiye ek thik anubhav rahyo pan consistency vadhu sari hoi shake.`
        : `Ekandare mari ${visit} ${name} par samanya rahi ane koi khas complain na hati.${noteFragment} Thoda sudhara thi aa jagya haju vadhu sari bani shake.`;
    } else if (ratingNum === 2) {
      shortText = primaryTopics
        ? `${name} ma ${visit} karta ${primaryTopics} par vadhare dhyan jaruri hatu.${noteFragment}`
        : `${name} ma aaj ni ${visit} apeksha karta ochi rahi.${noteFragment}`;
      mediumText = primaryTopics
        ? `${name} ma ${primaryTopics} babte thodi nirasha thai.${secClause}${noteFragment} Aagal jata sudharo jova male tevi asha.`
        : `${name} ni ${visit} thi thodi nirasha thai.${noteFragment} Vadhare dhyan aapvu jaruri che.`;
      detailedText = primaryTopics
        ? `Mara anubhav mujab ${name} ma ${primaryTopics} par apeksha pramane dhyan na apayu ane kami mehsoos thai.${secClause}${noteFragment} Jo team aa babto sudhare to aagal jata anubhav saro thai shake.`
        : `Mari ${visit} daramyana ${name} par anubhav thodo nirashajanak rahyo ane apeksha mujab suvidha na mali.${noteFragment} Management thodu vadhare dhyan aape tevi asha che.`;
    } else {
      shortText = primaryTopics
        ? `${name} ma ${visit} kharab rahyo; ${primaryTopics} bilkul saru na hatu.${noteFragment}`
        : `${name} ma aaj no anubhav ghano nirashajanak rahyo.${noteFragment}`;
      mediumText = primaryTopics
        ? `${name} par ${primaryTopics} babte anubhav bilkul saro rahyo nahi.${secClause}${noteFragment} Mota sudhara ni tatkalik jarur che.`
        : `${name} par aaj ni ${visit} thi bilkul santosh thayo nahi.${noteFragment} Tatkalik sudhara ni jarur che.`;
      detailedText = primaryTopics
        ? `Khas kari ne ${name} ma ${primaryTopics} babte aaj no anubhav khub nirashajanak rahyo ane apeksha bilkul puri na thai.${secClause}${noteFragment} Grahako na vishwas mate tatkalik sudhara jaruri che.`
        : `Aaj ni aakhi ${visit} ${name} par bilkul apeksha mujab na rahi ane khub nirasha thai.${noteFragment} Grahako na behtar anubhav mate tatkalik sudhara karva jaruri che.`;
    }
  } else if (normLang === 'hindi') {
    const secClause = secondaryTopics
      ? (ratingNum >= 4
        ? ` Saath hi ${secondaryTopics} bhi kaafi achhe the.`
        : (ratingNum === 3 ? ` Saath hi ${secondaryTopics} bhi thik-thak the.` : ` Saath hi ${secondaryTopics} par bhi dhyan ki zaroorat thi.`))
      : '';
    if (ratingNum === 5) {
      shortText = primaryTopics
        ? `${name} ka ${primaryTopics} bahut achha tha, ${visit} pasand aaya.${noteFragment}`
        : `${name} par mera ${visit} sach me bahut hi shandar aur badhiya raha!${noteFragment}`;
      mediumText = primaryTopics
        ? `${name} me ${visit} bahut hi shandar raha! Yahan ka ${primaryTopics} waakai bahut pasand aaya.${secClause}${noteFragment} Dubara zaroor aana chahunga.`
        : `${name} me yeh ${visit} kaafi shandar rahi aur sab kuch badhiya tha.${noteFragment} Dubara zaroor aana chahunga.`;
      detailedText = primaryTopics
        ? `Mujhe ${name} ka ${visit} bahut pasand aaya. Khaaskar yahan ka ${primaryTopics} mujhe dil se achha laga aur poori visit aaramdayak rahi.${secClause}${noteFragment} Apne doston aur parivar ko bhi yahan aane ki salah zaroor dunga.`
        : `Mujhe ${name} ka ${visit} bahut pasand aaya. Yahan ka poora mahol aur vyavastha mere liye sach me sukhad aur yaadgar rahi.${noteFragment} Itne achhe anubhav ke baad main dubara yahan zaroor aana chahunga.`;
    } else if (ratingNum === 4) {
      shortText = primaryTopics
        ? `${name} me ${visit} achha raha aur ${primaryTopics} pasand aaya.${noteFragment}`
        : `${name} me ${visit} kul milakar achha raha.${noteFragment}`;
      mediumText = primaryTopics
        ? `${name} ka ${visit} kaafi sukhad raha. ${primaryTopics} dhang se sambhala gaya.${secClause}${noteFragment} Kul milakar badhiya anubhav raha.`
        : `${name} me ek santoshjanak ${visit} rahi.${noteFragment} Yahan aakar achha laga.`;
      detailedText = primaryTopics
        ? `Mere hisaab se ${name} me ${primaryTopics} ka star kaafi achha tha aur poora anubhav bina kisi pareshani ke raha.${secClause}${noteFragment} Ek sukhad ${visit} rahi jahan sab kuch dhang se sambhala gaya.`
        : `Poori ${visit} ke dauran ${name} me sab kuch aaram se aur dhang se chala, jisse mujhe santosh mila.${noteFragment} Mere hisaab se yeh ek bharosemand aur aaramdayak jagah hai.`;
    } else if (ratingNum === 3) {
      shortText = primaryTopics
        ? `${name} me ${visit} thik raha aur ${primaryTopics} samanya laga.${noteFragment}`
        : `${name} me aaj ki ${visit} samanya rahi.${noteFragment}`;
      mediumText = primaryTopics
        ? `${name} ka ${visit} samanya raha. ${primaryTopics} thik tha, par thode sudhar ki gunjaish hai.${secClause}${noteFragment}`
        : `${name} me kul milakar samanya ${visit} rahi.${noteFragment} Thode sudhar se anubhav aur achha ho sakta hai.`;
      detailedText = primaryTopics
        ? `Is ${visit} ke dauran ${name} me ${primaryTopics} samanya raha, halanki kuch chhoti cheezein aur behtar ho sakti thin.${secClause}${noteFragment} Kul milakar thik anubhav raha par consistency ki kami lagi.`
        : `Kul milakar meri ${visit} ${name} me thik rahi, halanki anubhav samanya tha aur kuch khaas nahi laga.${noteFragment} Thode dhyan se yahan ki quality aur behtar ho sakti hai.`;
    } else if (ratingNum === 2) {
      shortText = primaryTopics
        ? `${name} me ${visit} par ${primaryTopics} me aur dhyan zaroori tha.${noteFragment}`
        : `${name} me aaj ka anubhav ummeed se kam raha.${noteFragment}`;
      mediumText = primaryTopics
        ? `${name} me ${primaryTopics} se thodi nirasha hui.${secClause}${noteFragment} Ummeed hai agli baar sudhar dikhega.`
        : `${name} ki ${visit} se thodi nirasha hui.${noteFragment} Is par dhyan dene ki zaroorat hai.`;
      detailedText = primaryTopics
        ? `Mere anubhav me ${name} me ${primaryTopics} par jitna dhyan milna chahiye tha utna nahi mila.${secClause}${noteFragment} Agar team in baaton par kaam kare to agli baar anubhav behtar hoga.`
        : `Meri ${visit} ke dauran ${name} me anubhav thoda nirashajanak raha aur ummeed ke hisaab se suvidha nahi mili.${noteFragment} Agli baar behtar dhyan aur sudhar ki ummeed hai.`;
    } else {
      shortText = primaryTopics
        ? `${name} me ${visit} kharab raha; ${primaryTopics} achha nahi tha.${noteFragment}`
        : `${name} me aaj ka anubhav bahut nirashajanak raha.${noteFragment}`;
      mediumText = primaryTopics
        ? `${name} me ${primaryTopics} ka star bilkul santoshjanak nahi raha.${secClause}${noteFragment} Bade sudhar ki sakht zaroorat hai.`
        : `${name} ki aaj ki ${visit} se bilkul santusht nahi hue.${noteFragment} Turant sudhar zaroori hai.`;
      detailedText = primaryTopics
        ? `Khaaskar ${name} me ${primaryTopics} ko lekar aaj ka anubhav bahut kharab raha aur ummeed bilkul poori nahi hui.${secClause}${noteFragment} Grahakon ke bharose ke liye turant aur gambhir sudhar zaroori hai.`
        : `Aaj ki poori ${visit} ${name} me ummeed se bilkul alag aur nirashajanak rahi.${noteFragment} Grahakon ka vishwas jeetne ke liye yahan turant aur bade sudhar zaroori hain.`;
    }
  } else {
    const secClause = secondaryTopics
      ? (ratingNum >= 4
        ? ` Also appreciated the ${secondaryTopics}.`
        : (ratingNum === 3 ? ` The ${secondaryTopics} were fairly average as well.` : ` The ${secondaryTopics} also needed better care.`))
      : '';
    if (ratingNum === 5) {
      shortText = primaryTopics
        ? `Loved my ${visit} at ${name}; the ${primaryTopics} really stood out.${noteFragment}`
        : `Had a wonderful ${visit} at ${name} today and would happily return!${noteFragment}`;
      mediumText = primaryTopics
        ? `Really enjoyed my ${visit} at ${name}! The ${primaryTopics} left a great impression.${secClause}${noteFragment} Would happily recommend.`
        : `Really enjoyed my ${visit} at ${name}! Everything felt welcoming and well kept from start to finish.${noteFragment} Would happily recommend.`;
      detailedText = primaryTopics
        ? `Very pleased with my recent ${visit} at ${name}. Specifically, the ${primaryTopics} stood out from start to finish and made my visit genuinely memorable.${secClause}${noteFragment} Everything felt thoughtfully handled, which made the time spent here worthwhile.`
        : `Very pleased with my recent ${visit} at ${name}. From start to finish, the atmosphere felt welcoming and every part of my visit came together effortlessly.${noteFragment} It is rare to leave feeling this pleased, and I would gladly visit again soon.`;
    } else if (ratingNum === 4) {
      shortText = primaryTopics
        ? `Had a pleasant ${visit} at ${name} with nice ${primaryTopics}.${noteFragment}`
        : `Very pleasant ${visit} at ${name} overall; glad I visited today.${noteFragment}`;
      mediumText = primaryTopics
        ? `A pleasant ${visit} at ${name}. The ${primaryTopics} came together nicely and smoothly.${secClause}${noteFragment} Happy with the experience overall.`
        : `A pleasant and smooth ${visit} at ${name} with attentive service throughout.${noteFragment} Happy with the experience overall.`;
      detailedText = primaryTopics
        ? `Looking back on my ${visit} at ${name}, the ${primaryTopics} stood out cleanly and helped create a comfortable experience.${secClause}${noteFragment} Only minor details keep it from a perfect score, and I left satisfied.`
        : `Throughout my ${visit} at ${name}, things ran smoothly and left a genuinely positive impression overall.${noteFragment} It was a reliable, comfortable experience that makes it easy to visit again soon.`;
    } else if (ratingNum === 3) {
      shortText = primaryTopics
        ? `Decent ${visit} at ${name}; the ${primaryTopics} felt fairly average.${noteFragment}`
        : `Had a fairly average ${visit} at ${name} overall with mixed moments.${noteFragment}`;
      mediumText = primaryTopics
        ? `My ${visit} at ${name} was average. The ${primaryTopics} were fine, though there is room for improvement.${secClause}${noteFragment}`
        : `Overall a fair ${visit} at ${name} that covered the basics reasonably.${noteFragment} Worth another try if minor areas improve.`;
      detailedText = primaryTopics
        ? `During this ${visit} at ${name}, the ${primaryTopics} felt satisfactory overall, though a couple of moments felt uneven.${secClause}${noteFragment} It met basic expectations, and with tighter consistency it could easily become a favorite.`
        : `Overall my ${visit} at ${name} was decent, though nothing felt especially memorable and there was room for polish.${noteFragment} Adding a bit more consistency would turn this into a much stronger experience.`;
    } else if (ratingNum === 2) {
      shortText = primaryTopics
        ? `Expected better ${primaryTopics} during my ${visit} at ${name}.${noteFragment}`
        : `My ${visit} at ${name} fell somewhat below expectations today.${noteFragment}`;
      mediumText = primaryTopics
        ? `Somewhat disappointed with the ${primaryTopics} during my ${visit} at ${name}.${secClause}${noteFragment} Hope to see improvements next time.`
        : `Somewhat disappointed with my ${visit} at ${name} due to inconsistent service.${noteFragment} Hope to see improvements next time.`;
      detailedText = primaryTopics
        ? `From my perspective, the ${primaryTopics} fell short of what I expected during this ${visit} at ${name}.${secClause}${noteFragment} With better focus and consistency from the team, future visits could go much better.`
        : `My recent ${visit} at ${name} felt underwhelming compared to expectations, with noticeable gaps that dampened the experience.${noteFragment} Addressing the basics consistently would make a big difference for returning guests.`;
    } else {
      shortText = primaryTopics
        ? `Disappointing ${visit} at ${name}; the ${primaryTopics} needed better care.${noteFragment}`
        : `Had a disappointing ${visit} at ${name} today; needs real improvement.${noteFragment}`;
      mediumText = primaryTopics
        ? `Unsatisfied with the ${primaryTopics} during my ${visit} at ${name}.${secClause}${noteFragment} Significant improvements are needed soon.`
        : `Unsatisfied with today's ${visit} at ${name} as basic expectations were missed.${noteFragment} Significant improvements are needed.`;
      detailedText = primaryTopics
        ? `Specifically, my experience with the ${primaryTopics} during this ${visit} at ${name} left a lot to be desired.${secClause}${noteFragment} Essential basics were missed today, and immediate improvements are clearly needed.`
        : `Unfortunately today's ${visit} at ${name} fell well short across the board and left me quite dissatisfied.${noteFragment} Meaningful changes are needed quickly so future guests receive a much better experience.`;
    }
  }

  const protectedStrings = [name, primaryTopics, secondaryTopics, cleanNote];
  return [
    { id: 'opt1', focus: getStyleLabel('Short & Natural', normLang), text: applyFallbackEmojiSlots(shortText, opt1Slots, protectedStrings) },
    { id: 'opt2', focus: getStyleLabel('Medium & Expressive', normLang), text: applyFallbackEmojiSlots(mediumText, opt2Slots, protectedStrings) },
    { id: 'opt3', focus: getStyleLabel('Detailed & Personal', normLang), text: applyFallbackEmojiSlots(detailedText, opt3Slots, protectedStrings) },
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
  // Resolve customer language: URL ?lang= -> saved manual choice -> tenant defaultLanguage -> browser detection
  const urlLang = normalizeLanguageChoice(urlParams.get('lang') || urlParams.get('language'));
  const initialDraft = loadDraft(businessId);
  const draftLang = normalizeLanguageChoice(initialDraft?.language);
  const hasExplicitLangRef = useRef(Boolean(urlLang || draftLang));
  const [language, setLanguage] = useState(() => urlLang || draftLang || detectBrowserLanguage());
  const t = UI_STRINGS[language] || UI_STRINGS.english;

  const handleChangeLanguage = (nextLang) => {
    const normalized = normalizeLanguageChoice(nextLang) || 'english';
    hasExplicitLangRef.current = true;
    setLanguage(normalized);
    saveDraft(businessId, { language: normalized });
  };

  // Custom editor view toggle (inline)
  const [showCustomEditor, setShowCustomEditor] = useState(false);
  const reviewCardRef = useRef(null);
  const editorRef = useRef(null);
  const topicsSectionRef = useRef(null);



  // Rating
  const [rating, setRating] = useState(() => (initialDraft?.rating >= 1 && initialDraft?.rating <= 5 ? initialDraft.rating : 5));
  const [hoverRating, setHoverRating] = useState(0);
  const [reviewStarted, setReviewStarted] = useState(() => Boolean(initialDraft?.reviewStarted));

  const isDefaultTenant = businessId === 'default_business' || businessId === 'nasta_ghar';
  const formatInitialName = (id) => {
    if (!id || id === 'default_business' || id === 'nasta_ghar') {
      return BRAND.name;
    }
    return id.replace(/[-_]/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
  };

  // Business Category & Dynamic Branding
  const [businessName, setBusinessName] = useState(() => (isDefaultTenant ? BRAND.name : formatInitialName(businessId)));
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
  const ideasVariationSeedRef = useRef(0);
  const latestGenerateRequestIdRef = useRef(0);
  const generateVariationIndexRef = useRef(0);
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
  const handoffInFlightRef = useRef(false);

  // Private feedback & optional rating-triggered choice
  const [showPrivate, setShowPrivate] = useState(false);
  const [showFeedbackChoice, setShowFeedbackChoice] = useState(false);
  const [feedbackChoiceDismissed, setFeedbackChoiceDismissed] = useState(false);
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

  // Sync browser tab title & favicon to the active business (never leak another tenant's branding)
  useEffect(() => {
    const resolvedLogo =
      templateData?.branding?.logo_url
      || templateData?.branding?.logoUrl
      || templateData?.theme?.logo_url
      || '';
    const resolvedAccent = primaryAccent || templateData?.theme?.primaryAccent || '#0F172A';
    applyBusinessBrowserBranding({
      businessName: businessName || (isDefaultTenant ? BRAND.name : formatInitialName(businessId)),
      logoUrl: loadingConfig && !templateData ? '' : resolvedLogo,
      accentColor: resolvedAccent,
    });
  }, [businessId, businessName, templateData, primaryAccent, loadingConfig, isDefaultTenant]);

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
        if (r.status === 403) {
          const errData = await r.json().catch(() => ({}));
          if (active) {
            setIsRestricted(true);
            setRestrictionMessage(errData?.detail || 'This review service is currently unavailable for this business category.');
          }
          return null;
        }
        // Fallback to legacy endpoint only when public studio config is unavailable/unprovisioned
        const legacy = await apiFetch(`/api/businesses/${encodeURIComponent(businessId)}/review-link`);
        if (!legacy.ok) {
          if (legacy.status === 404 || legacy.status === 422) {
            if (active) {
              setNotFound(true);
              setNotFoundId(businessId);
            }
            return null;
          }
          if (legacy.status === 403) {
            const errData = await legacy.json().catch(() => ({}));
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
        const configuredLang = normalizeLanguageChoice(d.defaultLanguage);
        const activeLang = (!hasExplicitLangRef.current && configuredLang) ? configuredLang : language;
        if (activeLang !== language) {
          setLanguage(activeLang);
        }
        const rawName = (d.businessName || d.business_name || '').trim();
        const isSlugOrPlaceholder = !rawName || rawName === 'default_business' || rawName === 'default' || rawName === 'nasta_ghar';
        const resolvedName = !isSlugOrPlaceholder
          ? rawName
          : (businessId === 'default_business' || businessId === 'nasta_ghar'
              ? BRAND.name
              : (d.category ? (activeLang === 'gujarati' ? `Aa ${d.category}` : activeLang === 'hindi' ? `Is ${d.category}` : `The ${d.category}`) : 'Review Assistant'));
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
        setIdeas(getFallbackIdeas(rating, personalNote, activeLang, resolvedName, nothingSpecific ? [] : selectedTopics, resolvedIndSlug));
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
        // Server issues signed preview_token directly on /reviews/session when admin/owner session cookies are present.
        const resolvedPreviewToken = previewToken || '';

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

  function getTopicIcon(label) {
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
    if (s <= 2) {
      if (!privateSent && (!feedbackChoiceDismissed || rating >= 3)) {
        setFeedbackChoiceDismissed(false);
        setShowFeedbackChoice(true);
      }
    } else {
      setShowFeedbackChoice(false);
      setFeedbackChoiceDismissed(false);
    }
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
    const variationSeed = (ideasVariationSeedRef.current = (ideasVariationSeedRef.current + 1) % 1000000);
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
          variation_seed: variationSeed,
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
    setIdeas(getFallbackIdeas(rating, personalNote, language, businessName || BRAND.name, nothingSpecific ? [] : selectedTopics, industryId, ideasVariationSeedRef.current + 1));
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
    if (!idea?.text?.trim() || copyingReview || handoffInFlightRef.current) return;
    await startReviewHandoff(idea.text, idea.id);
  };

  const handleUpdateIdeaText = (ideaId, newText) => {
    const cleaned = String(newText || '');
    setIdeas((prev) => (prev || []).map((item) => (item.id === ideaId ? { ...item, text: cleaned } : item)));
    setSelectedIdeaId(ideaId);
    setDraftReview(cleaned);
    saveDraft(businessId, { draftReview: cleaned, selectedIdeaId: ideaId });
  };

  const startReviewHandoff = async (reviewText, reviewId) => {
    if (!reviewText?.trim() || handoffInFlightRef.current) return;
    handoffInFlightRef.current = true;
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
        handoffInFlightRef.current = false;
        setHandoffOpen(true);
        return;
      }
      logEvent('google_maps_redirect', { destination: googleReviewUrl });
      clearSessionDraft(businessId);
      setTimeout(() => { handoffInFlightRef.current = false; }, 2500);
      window.location.href = googleReviewUrl;
      return;
    }

    handoffInFlightRef.current = false;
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
    const variationIndex = (generateVariationIndexRef.current = (generateVariationIndexRef.current + 1) % 1000000);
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
          variation_index: variationIndex,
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

  const handleContinueToGoogle = async (overrideText) => {
    const candidate = typeof overrideText === 'string' && overrideText.trim()
      ? overrideText
      : (draftReview && draftReview.trim() ? draftReview : (ideas?.[0]?.text || ''));
    if (!candidate.trim()) {
      if (isSafeGoogleUrl(googleReviewUrl)) {
        logEvent('google_maps_redirect', { destination: googleReviewUrl });
        clearSessionDraft(businessId);
        window.location.href = googleReviewUrl;
      }
      return;
    }
    await startReviewHandoff(candidate, selectedIdeaId);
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
    if (language === 'english' && templateData?.experienceLabels?.notePlaceholder) {
      return templateData.experienceLabels.notePlaceholder;
    }
    const ind = templateData?.industry?.slug || industryId;
    if (ind === 'salon' || ind === 'beauty') {
      return language === 'gujarati' ? 'Jem ke: haircut ane relaxing service khub j gami! ✨' : language === 'hindi' ? 'Jaise: haircut aur relaxing service bahut pasand aayi! ✨' : 'e.g. Loved the haircut and relaxing service! ✨';
    }
    if (ind === 'retail' || ind === 'shopping') {
      return language === 'gujarati' ? 'Jem ke: collection ane quality khub saras hati! 🛍️' : language === 'hindi' ? 'Jaise: collection aur quality bahut badhiya thi! 🛍️' : 'e.g. Great collection and wonderful quality! 🛍️';
    }
    if (ind === 'hotel' || ind === 'hospitality') {
      return language === 'gujarati' ? 'Jem ke: room ane service khub j saras hati! 🏨' : language === 'hindi' ? 'Jaise: room aur hospitality bahut achhi thi! 🏨' : 'e.g. Comfortable room and welcoming staff! 🏨';
    }
    if (ind === 'fitness' || ind === 'wellness') {
      return language === 'gujarati' ? 'Jem ke: trainer ane vatavaran khub j utsahvardhak che! 💪' : language === 'hindi' ? 'Jaise: trainer aur mahol bahut energetic hai! 💪' : 'e.g. Great trainer energy and clean equipment! 💪';
    }
    if (ind === 'clinic' || ind === 'healthcare') {
      return language === 'gujarati' ? 'Jem ke: doctor ni salah khub j santoshkarak rahi! 🩺' : language === 'hindi' ? 'Jaise: doctor ki salah bahut acchi rahi! 🩺' : 'e.g. Clear consultation and gentle care! 🩺';
    }
    if (businessId === 'default_business' || businessId === 'nasta_ghar') {
      return t.notePlaceholder;
    }
    return language === 'gujarati' ? 'Jem ke: swad ane service khub saras rahi! 🍽️' : language === 'hindi' ? 'Jaise: swad aur service bahut badhiya thi! 🍽️' : 'e.g. Great taste and wonderful service! 🍽️';
  };

  const renderHandoffModal = () => {
    if (!handoffOpen) return null;
    return (
      <div className="ng-modal-backdrop">
        <div className="ng-modal ng-modal-bounce">
          <div className="ng-modal-icon">📋</div>
          <h3 className="ng-modal-title">
            {copyingReview
              ? (language === 'hindi' ? 'Review taiyar ho raha hai…' : language === 'gujarati' ? 'Review taiyar thai rahyo che…' : 'Preparing your review…')
              : copied
              ? (language === 'hindi' ? 'Review clipboard par copy ho gaya ✓' : language === 'gujarati' ? 'Review clipboard par copy thai gayo ✓' : 'Review Copied to Clipboard ✓')
              : (language === 'hindi' ? 'Review copy karke aage badhein' : language === 'gujarati' ? 'Review copy kari aagal vadho' : 'Copy Your Review to Continue')}
          </h3>
          <p className="ng-modal-body">
            {copyingReview ? (
              language === 'hindi' ? (
                <>Aapka review taiyar hai. Clipboard par copy karke Google Maps khol rahe hain…</>
              ) : language === 'gujarati' ? (
                <>Tamaro review taiyar che. Clipboard par copy kari Google Maps kholi rahya chiye…</>
              ) : (
                <>Preparing your review. Copying to clipboard and opening Google Maps…</>
              )
            ) : copied ? (
              language === 'hindi' ? (
                <>
                  Aapka review copy ho gaya hai ✓ Aapne yahan <strong>{rating}★</strong> chune hain. Google Maps par <strong>Write a review</strong> tap karein, yahi rating chunein aur review paste karein.
                </>
              ) : language === 'gujarati' ? (
                <>
                  Tamaro review copy thai gayo che ✓ Tame ahi <strong>{rating}★</strong> pasand karya che. Google Maps par <strong>Write a review</strong> tap karo, aa j rating pasand karo ane review paste karo.
                </>
              ) : (
                <>
                  Your review is copied ✓ You selected <strong>{rating}★</strong> here. On Google Maps, tap <strong>Write a review</strong>, select the same rating, then paste your review.
                </>
              )
            ) : (
              language === 'hindi' ? (
                <>
                  Review copy nahi ho saka. Neeche diya gaya review copy karein aur Google Maps par paste karein (aapne yahan <strong>{rating}★</strong> chune the).
                </>
              ) : language === 'gujarati' ? (
                <>
                  Review copy thai shakyo nathi. Niche aapelo review copy karo ane Google Maps par paste karo (tame ahi <strong>{rating}★</strong> pasand karya hata).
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
                  ? <>Google par wahi rating chunein jo yahan chuni thi (aapne <strong>{rating} star</strong> chune hain)</>
                  : language === 'gujarati'
                  ? <>Google par e j rating pasand karo je ahi pasand karyu hatu (tame <strong>{rating} star</strong> pasand karya che)</>
                  : <>Choose the rating that reflects your visit on Google (you selected <strong>{rating} stars</strong> here)</>}
              </span>
            </div>
            <div className="ng-modal-step">
              <span className="ng-modal-step-num">2</span>
              <span>
                {copyingReview
                  ? (language === 'hindi' ? 'Chuna gaya review copy ho raha hai…' : language === 'gujarati' ? 'Pasand karelo review copy thai rahyo che…' : 'Copying selected review…')
                  : copied
                  ? (language === 'hindi'
                      ? <>Copy kiye gaye review ko <strong>Paste</strong> karein (screen par long-press karke Paste karein)</>
                      : language === 'gujarati'
                      ? <>Copy karela review ne <strong>Paste</strong> karo (screen par long-press kari Paste karo)</>
                      : <><strong>Paste</strong> the copied review (use your device's Paste command, or long-press → Paste on mobile)</>)
                  : (language === 'hindi'
                      ? <>Neeche se review copy karein aur Google par <strong>Paste</strong> karein</>
                      : language === 'gujarati'
                      ? <>Niche thi review copy karo ane Google par <strong>Paste</strong> karo</>
                      : <>Copy the review below, then <strong>paste</strong> it into Google</>)}
              </span>
            </div>
            <div className="ng-modal-step">
              <span className="ng-modal-step-num">3</span>
              <span>
                {language === 'hindi'
                  ? <>Review jaanchein aur Google ke <strong>Post</strong> button par tap karein.</>
                  : language === 'gujarati'
                  ? <>Review tapaso ane Google na <strong>Post</strong> button par tap karo.</>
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
                ? (language === 'hindi' ? '📋 Dobara copy karein' : language === 'gujarati' ? '📋 Fari copy karo' : '📋 Copy Again')
                : (language === 'hindi' ? '📋 Review copy karein' : language === 'gujarati' ? '📋 Review copy karo' : '📋 Copy Review')}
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
              {language === 'hindi' ? '↗ Google Maps kholein' : language === 'gujarati' ? '↗ Google Maps kholo' : '↗ Continue to Google Maps'}
            </button>
            <button
              type="button"
              className="ng-btn-secondary"
              onClick={() => setHandoffOpen(false)}
            >
              {language === 'hindi' ? 'Purna ✓' : language === 'gujarati' ? 'Thai gayu ✓' : 'Done ✓'}
            </button>
          </div>
        </div>
      </div>
    );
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
      reviewStarted,
      onContinueReview: handleContinueReview,
      availableTopics,
      selectedTopics,
      toggleTopic,
      personalNote,
      setPersonalNote: (val) => {
        setPersonalNote(val);
        saveDraft(businessId, { personalNote: val });
      },
      ideas,
      selectedIdeaId,
      onSelectIdea: (idea) => handlePostDirectly(idea),
      onUpdateIdeaText: handleUpdateIdeaText,
      onLoadDraftFromIdea: (idea) => {
        setSelectedIdeaId(idea.id);
        setDraftReview(idea.text);
        saveDraft(businessId, { draftReview: idea.text, selectedIdeaId: idea.id });
      },
      draftReview,
      setDraftReview: (val) => {
        isDraftManuallyEditedRef.current = Boolean(String(val || '').trim());
        setDraftReview(val);
        saveDraft(businessId, { draftReview: val });
      },
      onMakeNatural: handleMakeNatural,
      isRegenerating,
      onDirectGoogleHandoff: handleContinueToGoogle,
      onOpenPrivateFeedback: () => {
        setShowFeedbackChoice(false);
        setShowPrivate(true);
      },
      showFeedbackChoice,
      onDismissFeedbackChoice: () => {
        setShowFeedbackChoice(false);
        setFeedbackChoiceDismissed(true);
      },
      privateSent,
      businessDescription,
      catalogItems: Array.isArray(templateData?.catalogItems) ? templateData.catalogItems : [],
      localizeTopic: (lbl) => getLocalizedTopic(lbl, language),
      formatStyleLabel: (f) => getStyleLabel(f, language),
      notePlaceholder: getNotePlaceholder(),
      t,
      language,
      onChangeLanguage: handleChangeLanguage,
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
                <div style={{ textAlign: 'center', padding: '1.25rem 0' }}>
                  <div style={{ fontSize: '3rem', marginBottom: '0.75rem', color: '#10b981' }}>✓</div>
                  <h4 style={{ margin: '0 0 8px 0', color: '#111827' }}>{t.thankYou}</h4>
                  <p style={{ margin: '0 0 18px 0', color: '#4b5563', fontSize: '0.95rem' }}>{t.feedbackSentMsg}</p>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                    <button
                      type="button"
                      className="ng-btn-primary"
                      onClick={() => setShowPrivate(false)}
                      style={{ width: '100%', padding: '10px 14px', fontWeight: 700 }}
                    >
                      {t.close || 'Continue'}
                    </button>
                  </div>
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

        {/* Floating Copy Toast (suppressed while handoff modal is visible to prevent overlap on small screens) */}
        {showCopyToast && !handoffOpen && (
          <div className="ng-toast" role="alert">
            <span className="ng-toast-icon">📋</span>
            <span className="ng-toast-msg">
              {copied
                ? (language === 'hindi'
                    ? 'Aapka review copy ho gaya hai ✓ Google Maps par paste karke submit karein.'
                    : language === 'gujarati'
                    ? 'Tamaro review copy thai gayo che ✓ Google Maps par paste kari ne submit karo.'
                    : 'Review copied to clipboard ✓ Opening Google Maps...')
                : (language === 'hindi'
                    ? "Review copy nahi ho saka. Manual copy ke liye 'Copy Review' par tap karein."
                    : language === 'gujarati'
                    ? "Review copy thai shakyo nathi. Manual copy mate 'Copy Review' par tap karo."
                    : "Review could not be copied. Use 'Copy Review' below to copy & open Google Maps.")}
            </span>
          </div>
        )}

        {/* Google Handoff Fallback Modal */}
        {renderHandoffModal()}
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

      {(businessId === 'default_business' || businessId === 'nasta_ghar') && (
        <RestaurantWorld />
      )}

      <div
        ref={reviewCardRef}
        className={`ng-card ${!reviewStarted ? 'ng-initial-card' : 'ng-expanded-card'}`}
      >
        <div
          data-testid="product-a-language-switcher"
          role="group"
          aria-label="Language"
          style={{
            display: 'flex',
            justifyContent: 'center',
            gap: '6px',
            marginBottom: '12px',
          }}
        >
          {LANGUAGE_SWITCHER_OPTIONS.map((opt) => {
            const isSel = language === opt.key;
            return (
              <button
                key={opt.key}
                type="button"
                data-testid={`lang-pill-${opt.key}`}
                onClick={() => handleChangeLanguage(opt.key)}
                style={{
                  border: isSel ? '1px solid #f59e0b' : '1px solid rgba(255, 255, 255, 0.2)',
                  background: isSel ? 'rgba(245, 158, 11, 0.22)' : 'rgba(255, 255, 255, 0.06)',
                  color: isSel ? '#fde68a' : '#e2e8f0',
                  borderRadius: '9999px',
                  padding: '4px 12px',
                  fontSize: '0.78rem',
                  fontWeight: isSel ? 700 : 500,
                  cursor: 'pointer',
                }}
              >
                {opt.label}
              </button>
            );
          })}
        </div>
        {/* ── HEADER ─────────────────────────────────────────────────────── */}
        <header className="ng-header">
          {(businessId === 'default_business' || businessId === 'nasta_ghar') ? (
            <>
              <h1 className="ng-brand-name">{BRAND.name}</h1>
              <p className="ng-brand-sub">{businessDescription || 'Homestyle Breakfast & Chai • Rajkot'}</p>
            </>
          ) : (
            <>
              <h1 className="ng-brand-name">{businessName || 'Review Assistant'}</h1>
              <p className="ng-brand-sub">{businessDescription || businessCategory || 'Review Assistant'}</p>
            </>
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

          {showFeedbackChoice && !privateSent && (
            <div
              className="ng-feedback-choice-card"
              role="region"
              aria-label="Private feedback option"
              style={{
                marginTop: '12px',
                padding: '12px 14px',
                borderRadius: '12px',
                background: 'rgba(255, 255, 255, 0.06)',
                border: '1px solid rgba(255, 255, 255, 0.14)',
                textAlign: 'left',
              }}
            >
              <p style={{ margin: '0 0 10px 0', fontSize: '0.88rem', lineHeight: 1.45 }}>
                {t.feedbackChoiceQuestion}
              </p>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
                <button
                  type="button"
                  className="ng-btn-secondary"
                  style={{ fontSize: '0.82rem', padding: '7px 12px' }}
                  onClick={() => {
                    setShowFeedbackChoice(false);
                    setShowPrivate(true);
                  }}
                >
                  {t.yesSendFeedback}
                </button>
                <button
                  type="button"
                  className="ng-btn-secondary"
                  style={{ fontSize: '0.82rem', padding: '7px 12px', opacity: 0.85 }}
                  onClick={() => {
                    setShowFeedbackChoice(false);
                    setFeedbackChoiceDismissed(true);
                  }}
                >
                  {t.noContinue}
                </button>
              </div>
            </div>
          )}

          {!reviewStarted && (
            <button
              type="button"
              className="ng-btn-primary ng-btn-continue-initial"
              onClick={handleContinueReview}
            >
              {t.continueBtn}
            </button>
          )}
          {!showFeedbackChoice && !privateSent && (
            <div style={{ marginTop: '8px', textAlign: 'center' }}>
              <button
                type="button"
                data-testid="share-private-feedback-link"
                onClick={() => setShowPrivate(true)}
                style={{
                  background: 'none',
                  border: 'none',
                  padding: '2px 6px',
                  fontSize: '0.78rem',
                  textDecoration: 'underline',
                  textUnderlineOffset: '3px',
                  opacity: 0.78,
                  color: 'inherit',
                  cursor: 'pointer',
                }}
              >
                {t.sharePrivateFeedbackLink || 'Share private feedback'}
              </button>
            </div>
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
                  ? "Aapka review copy ho gaya hai ✓ Google Maps par 'Write a review' tap karein, yahi rating chunein aur paste karein."
                  : language === 'gujarati'
                  ? "Tamaro review copy thai gayo che ✓ Google Maps par 'Write a review' tap karo, aa j rating pasand kari paste karo."
                  : "Your review is copied ✓ On Google Maps, tap 'Write a review', select the same rating, and paste.")
              : (language === 'hindi'
                  ? "Review copy nahi ho saka. Dobara koshish ke liye 'Copy Review' par tap karein."
                  : language === 'gujarati'
                  ? "Review copy thai shakyo nathi. Fari prayas karva mate 'Copy Review' par tap karo."
                  : "Review could not be copied. Tap 'Copy Review' to try again.")}
          </span>
        </div>
      )}

      {/* ════════ HANDOFF MODAL ════════ */}
      {renderHandoffModal()}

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
