// Scamurai front end. No framework, no innerHTML with data: everything is built with textContent.
// Motion is plain DOM/CSS plus one WebGL scene (scene.js) behind the page. Everything switches off under
// prefers-reduced-motion, and the page works the same without WebGL.

const $ = (sel, root = document) => root.querySelector(sel);
const REDUCED = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
// Next frame, with a timer fallback: rAF pauses in background tabs and must never stall a check.
const frame = () => new Promise((r) => { requestAnimationFrame(r); setTimeout(r, 60); });

function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "text") el.textContent = v;
    else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : String(v));
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

const SVG_NS = "http://www.w3.org/2000/svg";
const ICONS = {
  check: ["M5 12.5l4.2 4.2L19 7"],
  x: ["M6 6l12 12", "M18 6L6 18"],
  dash: ["M7 12h10"],
  alert: ["M12 3.5L2.5 20h19L12 3.5z", "M12 10v4.5", "M12 17.3v.2"],
  octagon: ["M8.2 3h7.6L21 8.2v7.6L15.8 21H8.2L3 15.8V8.2z", "M12 8v5", "M12 16.3v.2"],
  shield: ["M12 2.8l7.6 3.1v5.6c0 4.8-3.2 8.9-7.6 10.7-4.4-1.8-7.6-5.9-7.6-10.7V5.9z", "M8.3 12.2l2.6 2.6 5-5.2"],
  help: ["M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18z", "M9.6 9.3a2.5 2.5 0 0 1 4.8.9c0 1.7-2.4 2.2-2.4 3.6", "M12 16.8v.2"],
  search: ["M11 4a7 7 0 1 0 0 14a7 7 0 1 0 0-14z", "M20 20l-4-4"],
  news: ["M5 5h11v14H6a1 1 0 0 1-1-1V5z", "M16 9h3v9a1 1 0 0 1-1 1h-2", "M8 9h5", "M8 12h5", "M8 15h3"],
  lens: ["M4 8h3l2-3h6l2 3h3v11H4z", "M12 10a3.5 3.5 0 1 0 0 7a3.5 3.5 0 1 0 0-7z"],
  tag: ["M3 12V4h8l10 10-8 8L3 12z", "M7.5 7.5v.2"],
  briefcase: ["M4 8h16v11H4z", "M9 8V5h6v3"],
  pin: ["M12 21s-6-6.2-6-11a6 6 0 0 1 12 0c0 4.8-6 11-6 11z", "M12 8a2 2 0 1 0 0 4a2 2 0 1 0 0-4z"],
  external: ["M14 4h6v6", "M20 4l-9 9", "M18 14v6H4V6h6"],
  copy: ["M8 8h11v12H8z", "M5 16V4h11"],
  chevron: ["M9 6l6 6-6 6"],
  message: ["M4 5h16v11H9l-5 4z"],
  image: ["M4 5h16v14H4z", "M4 16l5-5 4 4 3-3 4 4"],
  refresh: ["M20 11a8 8 0 1 0-2.3 5.7", "M20 5v6h-6"],
  arrow: ["M5 12h14", "M13 6l6 6-6 6"],
  globe: ["M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18z", "M3.5 12h17", "M12 3c2.6 3 2.6 15 0 18", "M12 3c-2.6 3-2.6 15 0 18"],
};

function icon(name) {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  for (const d of ICONS[name] || []) {
    const p = document.createElementNS(SVG_NS, "path");
    p.setAttribute("d", d);
    svg.append(p);
  }
  return svg;
}

const ENGINES = {
  google: ["Google Search", "search"],
  google_news: ["Google News", "news"],
  google_lens: ["Google Lens", "lens"],
  google_shopping: ["Google Shopping", "tag"],
  google_jobs: ["Google Jobs", "briefcase"],
  google_maps: ["Google Maps", "pin"],
};

const SOURCE = {
  official: "Official site", government: "Government", news: "News", complaint_forum: "Complaint site",
  registry: "Company registry", marketplace: "Shop listing", job_board: "Job listing", maps_place: "Google Maps",
  social: "Social media", message: "In the message", other: "Web",
};

// Section headings follow the report's language.
const T = {
  en: {
    now: "What to do now", why: "Why", ok: "What checks out", checked: "What Scamurai checked", how: "How Scamurai decided",
    read: "What Scamurai read", sources: (n) => `${n} source${n === 1 ? "" : "s"}`, again: "Check another message",
    copy: "Copy summary", copied: "Copied", confidence: "Confidence", conf: { high: "High", medium: "Medium", low: "Low" },
    recorded: "Recorded evidence", fromMessage: "In the message", ran: "Search Scamurai ran", rerun: "Open it to run the same search on Google and check for yourself.",
    basicOnly: "This message isn't one of the recorded examples, so it was read with basic rules and nothing was searched on the web.",
    busyAi: "The AI reader was busy, so Scamurai read this with basic rules. If you uploaded a screenshot, paste its text for a fuller check.",
    copyEnd: { live: "Checked with Scamurai against live web evidence.", replay: "Checked with Scamurai's demo on recorded evidence.", rules: "Read by Scamurai with basic rules only. Nothing was searched on the web." },
    howText: "Scamurai adds up independent pieces of evidence. Each has a fixed weight (w) and a confidence (c) based on how strong its sources are. Confirming one item, such as a real helpline, never lowers the weight of another. The AI only reads the message; it never sets the score.",
    signal: "Signal", total: (n) => `Risk points: ${n}/100. This is a weighted total of evidence, not a probability. High risk needs 65+ points and at least one strong web or identity signal.`,
    stats: (s) => `Searches: ${s.searches_run} (${s.cache_hits} from cache, ${s.credits_spent} live) · reading: ${s.llm_model || s.extraction} · ${Math.round(s.latency_ms / 100) / 10}s`,
    points: "risk points", vote: "Was this verdict right?", right: "Yes", wrong: "No, it's wrong", thanks: "Thanks. Only your vote and the verdict were saved.",
    del: "Delete this report", sure: "Delete for good?", deleted: "Report deleted",
  },
  hi: {
    now: "अब क्या करें", why: "क्यों", ok: "क्या सही निकला", checked: "Scamurai ने क्या जाँचा", how: "Scamurai ने कैसे तय किया",
    read: "Scamurai ने मैसेज से क्या पढ़ा", sources: (n) => `${n} स्रोत`, again: "दूसरा मैसेज जाँचें",
    copy: "सारांश कॉपी करें", copied: "कॉपी हो गया", confidence: "भरोसा", conf: { high: "ज़्यादा", medium: "मध्यम", low: "कम" },
    src: { official: "आधिकारिक साइट", government: "सरकारी", news: "समाचार", complaint_forum: "शिकायत साइट", registry: "कंपनी रजिस्ट्री",
      marketplace: "शॉप लिस्टिंग", job_board: "नौकरी लिस्टिंग", maps_place: "Google Maps", social: "सोशल मीडिया", other: "वेब" },
    recorded: "रिकॉर्ड किए गए सबूत", fromMessage: "मैसेज में", ran: "Scamurai की खोज", rerun: "इसे खोलकर वही खोज Google पर खुद करके देखें।",
    basicOnly: "यह मैसेज रिकॉर्ड किए गए उदाहरणों में नहीं है, इसलिए इसे सिर्फ़ सामान्य नियमों से पढ़ा गया और वेब पर कुछ नहीं खोजा गया।",
    busyAi: "AI रीडर व्यस्त था, इसलिए Scamurai ने इसे सामान्य नियमों से पढ़ा। स्क्रीनशॉट डाला था तो उसका टेक्स्ट पेस्ट करके दोबारा जाँचें।",
    copyEnd: { live: "Scamurai ने इसे वेब के ताज़ा सबूतों से जाँचा।", replay: "Scamurai के डेमो ने इसे रिकॉर्ड किए गए सबूतों से जाँचा।", rules: "Scamurai ने इसे सिर्फ़ सामान्य नियमों से पढ़ा। वेब पर कुछ नहीं खोजा गया।" },
    howText: "Scamurai अलग-अलग सबूतों को जोड़ता है। हर सबूत का एक तय वज़न (w) और स्रोतों की मज़बूती के हिसाब से भरोसा (c) होता है। एक चीज़ सही निकलने से, जैसे असली हेल्पलाइन, दूसरी चीज़ का वज़न कम नहीं होता। AI सिर्फ़ मैसेज पढ़ता है, अंक तय नहीं करता।",
    signal: "संकेत", total: (n) => `जोखिम अंक: ${n}/100। यह सबूतों का जोड़ है, संभावना नहीं। ज़्यादा जोखिम के लिए 65 या उससे ज़्यादा अंक और कम से कम एक मज़बूत सबूत चाहिए।`,
    stats: (s) => `खोजें: ${s.searches_run} (${s.cache_hits} सेव की हुई, ${s.credits_spent} लाइव) · पढ़ा: ${s.llm_model || s.extraction} · ${Math.round(s.latency_ms / 100) / 10} सेकंड`,
    points: "जोखिम अंक", vote: "क्या यह नतीजा सही था?", right: "हाँ", wrong: "नहीं, गलत है", thanks: "धन्यवाद। सिर्फ़ आपका जवाब और नतीजा सेव हुआ।",
    del: "यह रिपोर्ट मिटाएँ", sure: "हमेशा के लिए मिटाएँ?", deleted: "रिपोर्ट मिटा दी गई",
  },
  hinglish: {
    now: "Ab kya karein", why: "Kyun", ok: "Kya sahi nikla", checked: "Scamurai ne kya check kiya", how: "Scamurai ne kaise decide kiya",
    read: "Scamurai ne message se kya padha", sources: (n) => `${n} source`, again: "Doosra message check karein",
    copy: "Summary copy karein", copied: "Copy ho gaya", confidence: "Bharosa", conf: { high: "High", medium: "Medium", low: "Low" },
    points: "risk points", vote: "Kya yeh result sahi tha?", right: "Haan", wrong: "Nahi, galat hai", thanks: "Shukriya. Sirf aapka vote aur result save hua.",
    del: "Yeh report delete karein", sure: "Hamesha ke liye delete karein?", deleted: "Report delete ho gayi",
  },
};

const SEVERITY = {
  en: { critical: "Critical", high: "High", medium: "Medium", low: "Low", trust: "Checks out" },
  hi: { critical: "गंभीर", high: "ज़्यादा", medium: "मध्यम", low: "कम", trust: "सही" },
  hinglish: { critical: "Critical", high: "High", medium: "Medium", low: "Low", trust: "Sahi" },
};
const CAPS = {
  message_only_cap: "Capped at 55: only message patterns were found, no web evidence.",
  contradiction_cap: "Limited to “Be careful”: official confirmation conflicts with other evidence.",
  partly_confirmed: "Not shown as “No major warning signs”: an official source confirms part of the message, but not every number, link or request in it.",
  gate_demotion: "High score, but no single strong piece of web evidence, so shown as “Be careful”.",
};
// The report's language switch. Every report carries its text in each language (built from the same evidence).
const LANG_NAME = { en: "English", hi: "हिंदी", hinglish: "Hinglish" };
const LANG_TAG = { en: "en", hi: "hi", hinglish: "hi-Latn" };
let QUIET = false; // re-rendering for a language switch: no score count-up

const VERDICT_ICON = { HIGH_RISK: "octagon", SUSPICIOUS: "alert", LOW_RISK: "shield", UNVERIFIED: "help" };

const FLIP_WORDS = ["message", "SMS", "KYC link", "job offer", "₹1,499 deal", "screenshot", "helpline", "बिजली बिल"];
const PLACEHOLDERS = [
  "Paste the message here — English, हिंदी or Hinglish. You can also paste a screenshot (Ctrl+V).",
  "“Dear customer, your electricity will be disconnected tonight at 9:30 PM. Call our officer…”",
  "“प्रिय उपभोक्ता, आपका बिजली कनेक्शन आज रात काट दिया जाएगा…”",
  "“Aapka KYC pending hai. Account block ho jayega, is link par update karein…”",
  "“Congratulations! Selected for work from home. Earn ₹5,000/day. Pay ₹499 registration…”",
  "“Nike Air Jordan 1 at ₹1,499 only. 85% off, today only!”",
];

// The page around the report: one language for everything the visitor reads before and during a check.
const UI = {
  en: {
    waitRead: "Reading the message", weigh: "Weighing the evidence", checking: "Checking…",
    running: "Reading the claims, then searching the live web", slow: "free AI models can take ~30 s…",
    queued: "waiting for a free slot…", basic: "basic reading", nothing: "No phone, link or organisation found",
    nothingToSearch: "Nothing in the message can be searched", cancel: "Cancel", results: (n) => `${n} result${n === 1 ? "" : "s"}`,
    cached: "cached", noResults: "no results", limit: "skipped (search limit)", skipped: "skipped", failed: "couldn't run",
    offline: "Couldn't reach Scamurai", offlineText: "Check that the server is running and try again.",
    broken: "The check stopped before it finished", brokenText: "The connection to the server was lost. Nothing was decided about your message. Please try again.",
    unfinished: "Scamurai couldn't finish this check", retryText: "Please try again.", again: "Try again", back: "Back",
    wrong: "Something went wrong. Please try again.", empty: "Paste a message, add a screenshot, a link or a phone number.",
    badType: "Scamurai can read PNG, JPG or WebP screenshots only.", tooBig: "That image is over 5 MB. Try a smaller screenshot.",
    willRead: "The whole picture is sent to an AI service", yours: "Your screenshot", shot: "Screenshot", live: "Live", replay: "Replay",
    left: (n) => `${n} searches left`,
    replayText: "Replay mode: these examples run on evidence recorded from live SerpApi searches, so no keys are needed. Run `scamurai serve` for live checks.",
    demoText: "Demo on recorded evidence: try the examples. A message you paste yourself gets only a basic rules check and isn't searched on Google.",
    demoPage: { eyebrow: "Evidence recorded from 6 Google engines via SerpApi", lede: "See how Scamurai checks a message's claims against the web and shows you the evidence. Pick one of the examples below.",
      privacy: "This demo sends your message to no one and saves nothing. Still, never paste OTPs, passwords or card numbers." },
    errors: {},
    noKey: "SERPAPI_API_KEY is not set. Add it to .env, or run `scamurai demo` to try the recorded examples.",
    badToken: "That access token isn't valid.", reconnecting: "connection lost, trying again…", chips: {},
    tipHead: "While you wait",
    tips: ["No bank, court or police officer will ever ask for your OTP or PIN.", "A real company never needs you to install an app to get a refund.",
      "Look up helpline numbers yourself. Don't trust the one in the message.", "Being rushed is the warning sign. A genuine notice can wait an hour.",
      "You enter a UPI PIN to pay, never to receive money.", "Lost money? Call 1930 within the first hour. It can still be frozen."],
  },
  hi: {
    waitRead: "मैसेज पढ़ रहे हैं", weigh: "सबूत तौल रहे हैं", checking: "जाँच हो रही है…",
    running: "पहले दावे पढ़ेंगे, फिर वेब पर खोजेंगे", slow: "मुफ़्त AI मॉडल को ~30 सेकंड लग सकते हैं…",
    queued: "बारी का इंतज़ार…", basic: "सामान्य जाँच", nothing: "कोई फ़ोन, लिंक या संस्था नहीं मिली",
    nothingToSearch: "मैसेज में खोजने लायक कुछ नहीं है", cancel: "रद्द करें", results: (n) => `${n} नतीजे`,
    cached: "सेव किए हुए", noResults: "कोई नतीजा नहीं", limit: "छोड़ा (खोज सीमा)", skipped: "छोड़ा", failed: "नहीं हो सका",
    offline: "Scamurai से संपर्क नहीं हो सका", offlineText: "देखें कि सर्वर चल रहा है, फिर दोबारा कोशिश करें।",
    broken: "जाँच पूरी होने से पहले रुक गई", brokenText: "सर्वर से संपर्क टूट गया। आपके मैसेज के बारे में कोई फ़ैसला नहीं हुआ। कृपया दोबारा कोशिश करें।",
    unfinished: "Scamurai यह जाँच पूरी नहीं कर सका", retryText: "कृपया दोबारा कोशिश करें।", again: "दोबारा कोशिश करें", back: "वापस",
    wrong: "कुछ गड़बड़ हो गई। कृपया दोबारा कोशिश करें।", empty: "मैसेज पेस्ट करें, या स्क्रीनशॉट, लिंक या फ़ोन नंबर डालें।",
    badType: "Scamurai सिर्फ़ PNG, JPG या WebP स्क्रीनशॉट पढ़ सकता है।", tooBig: "यह तस्वीर 5 MB से बड़ी है। छोटा स्क्रीनशॉट डालें।",
    willRead: "पूरी तस्वीर एक AI सेवा को भेजी जाएगी", yours: "आपका स्क्रीनशॉट", shot: "स्क्रीनशॉट", live: "लाइव", replay: "रिकॉर्डेड",
    left: (n) => `${n} खोजें बाकी`,
    replayText: "रिकॉर्डेड मोड: ये उदाहरण पहले से रिकॉर्ड किए गए सबूतों पर चलते हैं।",
    demoText: "रिकॉर्ड किए गए सबूतों पर डेमो: उदाहरण आज़माएँ। आपके अपने मैसेज की सिर्फ़ सामान्य नियमों से जाँच होगी, Google पर खोज नहीं होगी।",
    demoPage: { eyebrow: "SerpApi के ज़रिए Google की 6 सेवाओं से रिकॉर्ड किए गए सबूत", lede: "देखें कि Scamurai मैसेज के दावों को वेब पर कैसे जाँचता है और सबूत दिखाता है। नीचे से कोई उदाहरण चुनें।",
      privacy: "यह डेमो आपका मैसेज किसी को नहीं भेजता और कुछ सेव नहीं करता। फिर भी OTP, पासवर्ड या कार्ड नंबर कभी न डालें।" },
    errors: { empty_input: "मैसेज पेस्ट करें, या स्क्रीनशॉट, लिंक या फ़ोन नंबर डालें।", invalid_url: "यह लिंक सही नहीं लगता। http या https वाला लिंक डालें।",
      invalid_phone: "यह नंबर सही नहीं लगता। पूरे 10 अंक डालें।", invalid_image: "यह तस्वीर पढ़ी नहीं जा सकी। PNG, JPG या WebP स्क्रीनशॉट डालें।",
      image_too_large: "यह तस्वीर 5 MB से बड़ी है। छोटा स्क्रीनशॉट डालें।", rate_limited: "थोड़े समय में बहुत ज़्यादा कोशिशें हुईं। कुछ मिनट रुकें।",
      busy: "अभी बहुत लोग जाँच कर रहे हैं। एक मिनट बाद कोशिश करें।", daily_limit: "आज की आपकी सारी जाँचें पूरी हो गईं। ये सुबह 5:30 बजे फिर मिलेंगी।",
      timeout: "अपलोड में बहुत समय लगा। दोबारा कोशिश करें।", internal: "हमारी तरफ़ से कुछ गड़बड़ हुई। दोबारा कोशिश करें।" },
    noKey: "SERPAPI_API_KEY सेट नहीं है, इसलिए वेब जाँच नहीं हो सकती।",
    badToken: "यह एक्सेस टोकन सही नहीं है।", reconnecting: "संपर्क टूटा, फिर से कोशिश…",
    tipHead: "जब तक जाँच चल रही है",
    tips: ["कोई बैंक, अदालत या पुलिस अधिकारी आपसे OTP या PIN नहीं माँगता।", "असली कंपनी रिफंड के लिए कोई ऐप इंस्टॉल नहीं करवाती।",
      "हेल्पलाइन नंबर खुद खोजें। मैसेज में दिए नंबर पर भरोसा न करें।", "जल्दबाज़ी करवाना ही खतरे का संकेत है। असली नोटिस एक घंटा रुक सकता है।",
      "UPI PIN पैसे भेजने के लिए डाला जाता है, पाने के लिए कभी नहीं।", "पैसे चले गए? पहले घंटे में 1930 पर कॉल करें। रकम रोकी जा सकती है।"],
    chips: { "Claims to be": "दावा", Company: "कंपनी", Phone: "फ़ोन", Link: "लिंक", Email: "ईमेल", "UPI ID": "UPI ID", Amount: "रकम",
      Product: "प्रोडक्ट", Price: "कीमत", Role: "पद", Salary: "वेतन", Address: "पता", App: "ऐप" },
    page: {
      tag: "क्या यह असली है?", eyebrow: "SerpApi के ज़रिए Google की 6 सेवाओं से लाइव सबूत", heroSr: "क्या यह मैसेज असली है? Scamurai से पूछें।",
      hero1: "क्या यह", hero2: "असली है?", hero3: "Scamurai से पूछें।",
      lede: "मैसेज पेस्ट करें, स्क्रीनशॉट डालें या लिंक लिखें। Scamurai उसके दावों को वेब पर जाँचकर सबूत दिखाता है।",
      textLabel: "संदिग्ध मैसेज", drop: "स्क्रीनशॉट यहाँ छोड़ें", link: "लिंक", phone: "फ़ोन नंबर", addShot: "स्क्रीनशॉट जोड़ें",
      hide: "जानकारी छिपाएँ", maskTitle: "जानकारी छिपाएँ", maskDone: "यह तस्वीर इस्तेमाल करें", maskUndo: "पिछला हटाएँ", maskCancel: "रद्द करें", maskKeys: "कीबोर्ड: तीर वाली कुंजियाँ चौखटा खिसकाती हैं, Shift के साथ आकार बदलती हैं, Enter उसे काला कर देता है।",
      maskText: "OTP, कार्ड नंबर या नाम जैसी निजी चीज़ों पर खींचें। तस्वीर भेजने से पहले वे आपके फ़ोन या कंप्यूटर पर ही काली हो जाती हैं।",
      linkOrNumber: "लिंक या नंबर", check: "जाँच करें", signOut: "साइन आउट",
      privacy: "स्क्रीनशॉट डालने से पहले OTP, पासवर्ड और कार्ड नंबर छिपा दें: पूरी तस्वीर एक AI सेवा को, और शॉपिंग डील में SerpApi को भी भेजी जाती है। मैसेज के नाम, नंबर और लिंक Google पर खोजे जाते हैं।",
      privacyLink: "आपके मैसेज का क्या होता है", privacyFoot: "प्राइवेसी", examples: "असली जैसे उदाहरण आज़माएँ",
      t01h: "दावे पढ़ता है", t01p: "किसके नाम से है, नंबर, लिंक, कीमत, नौकरी। टेक्स्ट या स्क्रीनशॉट से, हिंदी, English या Hinglish में।",
      t02h: "लाइव जाँचता है", t02p: "SerpApi के ज़रिए Google Search, News, Lens, Shopping, Jobs और Maps पर।",
      t03h: "सबूत दिखाता है", t03p: "हर चेतावनी के साथ उसका स्रोत: अख़बार, आधिकारिक पेज, शिकायत साइटें, लिस्टिंग।",
      t04h: "नियम, AI का अंदाज़ा नहीं", t04p: "AI सिर्फ़ मैसेज पढ़ता है। नतीजा सबूतों के खुले हिसाब से आता है, और हर अंक आप देख सकते हैं।",
      foot: "Scamurai एक रिसर्च प्रोटोटाइप है, जो SerpApi India Hackathon 2026 के लिए बना। यह सबूत बताता है, गारंटी नहीं।",
      lost1: "ठगी में पैसे गए? कॉल करें", lost2: "या जाएँ", loginTitle: "साइन इन करें",
      loginText: "यह सर्वर निजी है। आपको दिया गया एक्सेस टोकन डालें।", loginLabel: "एक्सेस टोकन", signIn: "साइन इन करें",
      s1: "Google की खोज सेवाएँ", s2: "चेतावनी के संकेत जिन्हें यह देखता है", s3: "बैंक, कंपनियाँ और दफ़्तर जिन्हें यह पहचानता है",
      s4: "भाषाएँ: हिंदी, English, Hinglish", howKicker: "यह कैसे काम करता है",
      howLede: "AI सिर्फ़ आपका मैसेज पढ़ता है। जाँच Google पर होती है। नतीजा तय नियमों से आता है, और हर चेतावनी के साथ उसका स्रोत मिलता है, ताकि आप खुद देख सकें।", howTitle: "आपके और ठगी के बीच चार कदम",
      sliceHint: "इस पर उँगली फेरें", c1: "पैसे न भेजें।", c2: "क्लिक न करें।", c3: "पहले जाँचें।", cBtn: "अभी मैसेज जाँचें",
    },
  },
};
const PAGE_EN = {}; // the markup's own English text, kept for switching back
let U = UI.en;

function setUiLang(code) {
  U = UI[code] || UI.en;
  state.ui = code === "hi" ? "hi" : "en";
  document.documentElement.lang = state.ui;
  for (const el of document.querySelectorAll("[data-i18n]")) {
    const key = el.dataset.i18n;
    PAGE_EN[key] ??= el.textContent;
    el.textContent = (state.health?.public_demo && U.demoPage[key]) || (U.page?.[key] ?? PAGE_EN[key]);
  }
  for (const b of document.querySelectorAll("#ui-lang button")) b.setAttribute("aria-pressed", String(b.dataset.lang === state.ui));
  try { localStorage.setItem("scamurai-lang", state.ui); } catch { /* storage blocked */ }
  if (state.health) showHealth(state.health);
  if (state.examples) loadExamples();
}

function firstUiLang() {
  try { const saved = localStorage.getItem("scamurai-lang"); if (saved) return saved; } catch { /* storage blocked */ }
  return (navigator.language || "").toLowerCase().startsWith("hi") ? "hi" : "en";
}

const errorText = (e) => (e && (U.errors[e.code] || e.message)) || U.wrong;
const checkLabel = (c) => (state.ui === "hi" && c.label_hi) || c.label;
const chipLabel = (label) => U.chips[label] || label;
function checkMeta(c) {
  const cached = c.cached ? ` · ${U.cached}` : "";
  return c.status === "done" ? U.results(c.n_results) + cached : c.status === "no_results" ? U.noResults + cached
    : c.status === "skipped_quota" ? U.limit : c.status === "skipped_budget" ? U.skipped : U.failed;
}

// ------------------------------------------------------------------ state
const state = { file: null, imageUrl: null, exampleId: null, health: null, controller: null, lastForm: null, busy: false, flipFit: null, ui: "en", preview: null, mood: "idle", examples: null };
let scene = null;

// The 3D scene follows the check: calm at rest, fast while searching, then the verdict's colour and shape.
function setMood(name) {
  state.mood = name;
  scene?.setMood(name);
}

async function initScene() {
  const canvas = $("#scene");
  const root = document.documentElement;
  if (!canvas || navigator.connection?.saveData) { root.classList.add("no-3d"); return; }
  try {
    const { createScene } = await import("/static/scene.js");
    scene = createScene(canvas, { still: REDUCED });
  } catch { /* the page works without it */ }
  if (!scene) { root.classList.add("no-3d"); canvas.hidden = true; return; }
  canvas.classList.add("on");
  scene.setMood(state.mood);
}

// ------------------------------------------------------------------ boot
document.addEventListener("DOMContentLoaded", () => {
  setUiLang(firstUiLang());
  for (const b of document.querySelectorAll("#ui-lang button")) b.addEventListener("click", () => setUiLang(b.dataset.lang));
  bindForm();
  bindLogin();
  bindPointerFx();
  bindMotion();
  initScene();
  flipWords($("#flip"), FLIP_WORDS);
  cyclePlaceholders();
  start();
});

async function start() {
  if (!(await loadHealth())) return;
  loadExamples();
  openFromHash();
}

// Servers with access tokens answer 401 until the visitor signs in.
function askToSignIn() {
  $("#mode-banner").hidden = true;
  $("#status").replaceChildren();
  $("#sign-out").hidden = true;
  show("view-login");
  $("#login-token").focus();
}

function bindLogin() {
  $("#login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const error = $("#login-error");
    error.hidden = true;
    const body = new FormData(e.currentTarget);
    let res = null;
    try { res = await fetch("/api/login", { method: "POST", body }); } catch { /* offline */ }
    if (!res?.ok) {
      error.textContent = !res ? U.offlineText : res.status === 401 ? U.badToken : (await res.json().catch(() => ({}))).error?.message || U.wrong;
      error.hidden = false;
      return;
    }
    $("#login-token").value = "";
    show("view-home");
    start();
  });
  $("#sign-out").addEventListener("click", async () => {
    try { await fetch("/api/logout", { method: "POST" }); } catch { /* offline */ }
    clearForm();
    history.replaceState(null, "", "/");
    $("#view-report").replaceChildren();
    askToSignIn();
  });
}

window.addEventListener("hashchange", openFromHash);

// Reports are stored locally for 7 days; #r=<id> reopens one (reload-safe, linkable on this machine).
async function openFromHash() {
  const m = location.hash.match(/^#r=([a-z0-9]{6,64})$/);
  if (!m) { if (!location.hash) show("view-home"); return; }
  try {
    const res = await fetch(`/api/investigations/${m[1]}`);
    if (!res.ok) throw new Error();
    renderReport(await res.json());
  } catch { history.replaceState(null, "", "/"); }
}

async function loadHealth() {
  try {
    const res = await fetch("/api/health");
    if (res.status === 401) { askToSignIn(); return false; }
    if (!res.ok) return true;
    state.health = await res.json();
    if (state.health.public_demo) setUiLang(state.ui); // the demo describes itself differently
    showHealth(state.health);
  } catch { /* health is informational */ }
  return true;
}

function showHealth(j) {
  const live = j.mode === "live";
  const status = $("#status");
  status.replaceChildren(h("span", { class: `pill ${live ? "live" : "replay"}` }, h("span", { class: "dot" }), live ? U.live : U.replay));
  if (live && Number.isFinite(j.serpapi?.credits_left)) status.append(h("span", { class: "pill" }, U.left(j.serpapi.credits_left)));
  const text = j.public_demo ? U.demoText : !live ? U.replayText : !j.serpapi?.configured ? U.noKey : "";
  $("#mode-banner").textContent = text;
  $("#mode-banner").hidden = !text;
  $("#sign-out").hidden = !j.signed_in;
}

// Examples scroll past as a slow marquee (after Aceternity's "Infinite Moving Cards"). The second
// copy exists only to make the loop seamless, so it is hidden from assistive tech and the tab order.
async function loadExamples() {
  try {
    state.examples ??= await (await fetch("/api/examples")).json();
    const list = state.examples;
    const track = h("div", { class: "marquee-track" },
      list.map((ex) => exampleCard(ex, false)), list.map((ex) => exampleCard(ex, true)));
    $("#examples").replaceChildren(track);
  } catch { /* optional */ }
}

const EXAMPLES_HI = { electricity_hi: "बिजली बिल का SMS (हिंदी)", customer_care_amazon: "कस्टमर केयर नंबर", nike_deal: "हद से सस्ता ऑफ़र", job_offer_fee: "फ़ीस माँगता जॉब ऑफ़र",
  sbi_alert_genuine: "असली बैंक अलर्ट", ambiguous_hello: "अधूरा-सा मैसेज", digital_arrest_hinglish: "“डिजिटल अरेस्ट” की धमकी", kyc_sbi_link: "बैंक KYC लिंक", task_scam: "पार्ट-टाइम “टास्क” जॉब" };

function exampleCard(ex, clone) {
  const hi = state.ui === "hi";
  const [ic, kind] = ex.kind === "screenshot" ? ["image", hi ? "स्क्रीनशॉट" : "Screenshot"] : ex.image_url ? ["tag", hi ? "प्रोडक्ट फ़ोटो" : "Product photo"] : ["message", hi ? "मैसेज" : "Message"];
  const snippet = ex.text ? ex.text.replace(/\s+/g, " ") : hi ? "हिंदी SMS का स्क्रीनशॉट, जिसे AI पढ़ता है।" : "A Hindi SMS screenshot, read by an AI vision model.";
  const thumb = ex.image_url || ex.image;
  return h("button", { class: "ex-card", type: "button", onclick: () => useExample(ex), "aria-hidden": clone ? "true" : null, tabindex: clone ? "-1" : null },
    h("span", { class: "ex-top" }, h("span", { class: "ex-ic" }, icon(ic)), kind),
    h("span", { class: "ex-title", text: (hi && EXAMPLES_HI[ex.id]) || ex.title }),
    h("span", { class: "ex-snippet", text: snippet }),
    thumb ? h("img", { class: "ex-thumb", src: thumb, alt: "", loading: "lazy", referrerpolicy: "no-referrer" }) : null);
}

async function useExample(ex) {
  if (state.busy) return;
  state.busy = true;
  try {
    clearForm();
    $("#form").scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "center" });
    await sleep(REDUCED ? 0 : 320);
    if (ex.image) {
      const blob = await (await fetch(ex.image)).blob();
      setFile(new File([blob], ex.image.split("/").pop(), { type: blob.type || "image/jpeg" }));
    }
    if (ex.image_url) {
      state.imageUrl = ex.image_url;
      showAttachment(ex.image_url, "Product photo", "Image link · searched with Google Lens");
    }
    await typeInto($("#text"), ex.text || "");
    state.exampleId = ex.id;
    await sleep(REDUCED ? 0 : 280);
  } finally {
    state.busy = false;
  }
  $("#form").requestSubmit();
}

async function typeInto(ta, text) {
  if (REDUCED || !text) { ta.value = text; syncPlaceholder(); return; }
  const chunk = Math.max(1, Math.ceil(text.length / 36));
  for (let i = chunk; i < text.length + chunk; i += chunk) {
    ta.value = text.slice(0, i);
    syncPlaceholder();
    ta.scrollTop = ta.scrollHeight;
    await frame();
  }
}

// ------------------------------------------------------------------ hero motion
// Container text flip: one word visible at a time, the slot's width eases to fit it.
function flipWords(el, words, every = 2600) {
  if (!el) return;
  const items = words.map((w, i) => h("span", { class: `flip-word${i === 0 ? " on" : ""}`, text: w }));
  el.replaceChildren(...items);
  let i = 0;
  const fit = () => {
    const w = items[i].offsetWidth;
    if (w) el.style.setProperty("--w", `${w}px`);
    else el.style.removeProperty("--w");
  };
  state.flipFit = fit;
  fit();
  document.fonts?.ready.then(fit); // local display fonts can load after the first measure
  window.addEventListener("resize", fit);
  if (REDUCED) return;
  setInterval(() => {
    if (document.hidden || $("#view-home").hidden) return;
    const prev = items[i];
    prev.classList.replace("on", "off");
    setTimeout(() => prev.classList.remove("off"), 600);
    i = (i + 1) % items.length;
    items[i].classList.add("on");
    fit();
  }, every);
}

// Placeholders that slide through real scam openings (after Aceternity's "Placeholders and Vanish Input").
function cyclePlaceholders() {
  const ph = $("#ph");
  let i = 0;
  let cur = null;
  const set = () => {
    const next = h("span", { text: PLACEHOLDERS[i] });
    if (cur) {
      const old = cur;
      old.classList.add("out");
      setTimeout(() => old.remove(), 420);
    }
    ph.append(next);
    cur = next;
  };
  set();
  syncPlaceholder();
  if (REDUCED) return;
  setInterval(() => {
    if (document.hidden || $("#text").value || $("#view-home").hidden) return;
    i = (i + 1) % PLACEHOLDERS.length;
    set();
  }, 3400);
}

function syncPlaceholder() {
  $("#ph").classList.toggle("gone", $("#text").value.length > 0);
}

// Pointer-driven light: the input card's glowing edge turns toward the cursor, cards get a
// product and step cards tilt a little, and the main button leans toward it.
function bindPointerFx() {
  const card = $("#form");
  let target = 0;
  let cur = 0;
  let raf = 0;
  const step = () => {
    const d = ((target - cur + 540) % 360) - 180;
    cur += d * 0.2;
    card.style.setProperty("--start", cur.toFixed(1));
    raf = Math.abs(d) > 0.5 ? requestAnimationFrame(step) : 0;
  };
  card.addEventListener("pointermove", (e) => {
    const r = card.getBoundingClientRect();
    target = (Math.atan2(e.clientY - (r.top + r.height / 2), e.clientX - (r.left + r.width / 2)) * 180) / Math.PI + 90;
    if (!raf) raf = requestAnimationFrame(step);
  }, { passive: true });

  document.addEventListener("pointermove", (e) => {
    const spot = e.target.closest?.(".spot-card");
    if (spot) {
      const r = spot.getBoundingClientRect();
      spot.style.setProperty("--mx", `${e.clientX - r.left}px`);
      spot.style.setProperty("--my", `${e.clientY - r.top}px`);
    }
    if (REDUCED || e.pointerType === "touch") return;
    const p = e.target.closest?.(".product, .tilt");
    if (p) {
      const r = p.getBoundingClientRect();
      const max = p.classList.contains("tilt") ? 7 : 14;
      p.style.setProperty("--ry", `${((e.clientX - r.left) / r.width - 0.5) * max}deg`);
      p.style.setProperty("--rx", `${(0.5 - (e.clientY - r.top) / r.height) * max}deg`);
    }
    const m = e.target.closest?.(".cta-wrap"); // the main button leans toward the pointer
    if (m) {
      const r = m.getBoundingClientRect();
      m.style.setProperty("--tx", `${((e.clientX - r.left) / r.width - 0.5) * 12}px`);
      m.style.setProperty("--ty", `${((e.clientY - r.top) / r.height - 0.5) * 10}px`);
    }
  }, { passive: true });
  document.addEventListener("pointerout", (e) => {
    const p = e.target.closest?.(".product, .tilt");
    if (p && !p.contains(e.relatedTarget)) { p.style.removeProperty("--rx"); p.style.removeProperty("--ry"); }
    const m = e.target.closest?.(".cta-wrap");
    if (m && !m.contains(e.relatedTarget)) { m.style.removeProperty("--tx"); m.style.removeProperty("--ty"); }
  });
}

// Scroll-driven motion: the progress bar, sections that rise into place, numbers that count up.
function bindMotion() {
  const bar = $("#scroll-bar");
  const onScroll = () => {
    const max = document.documentElement.scrollHeight - window.innerHeight;
    bar.style.setProperty("--p", max > 0 ? Math.min(1, window.scrollY / max).toFixed(4) : "0");
  };
  window.addEventListener("scroll", onScroll, { passive: true });
  window.addEventListener("resize", onScroll);
  onScroll();

  $("#to-top").addEventListener("click", () => {
    window.scrollTo({ top: 0, behavior: REDUCED ? "auto" : "smooth" });
    setTimeout(() => $("#text").focus({ preventScroll: true }), REDUCED ? 0 : 600);
  });

  bindSlice();

  const fx = [...document.querySelectorAll(".fx")];
  const countUp = (b) => {
    const end = Number(b.dataset.count);
    const t0 = performance.now();
    const tick = (t) => {
      const k = Math.min(1, (t - t0) / 1400);
      b.textContent = String(Math.round(end * (1 - Math.pow(1 - k, 4))));
      if (k < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
    setTimeout(() => { b.textContent = String(end); }, 1600); // rAF pauses in background tabs
  };
  if (REDUCED || !("IntersectionObserver" in window)) { fx.forEach((e) => e.classList.add("in")); return; }
  const io = new IntersectionObserver((entries) => {
    for (const en of entries) {
      if (!en.isIntersecting) continue;
      en.target.classList.add("in");
      const b = en.target.querySelector?.("[data-count]");
      if (b) countUp(b);
      io.unobserve(en.target);
    }
  }, { rootMargin: "0px 0px -8% 0px" });
  fx.forEach((e, i) => { e.style.setProperty("--d", `${(i % 4) * 0.08}s`); io.observe(e); });
}

// The closing picture: a scam message cut in two (scam + samurai). It cuts by itself while on screen,
// and a swipe across it cuts along the swipe.
const SLICE_TEXTS = [
  ["VK-SBIBNK", "Your account will be blocked today. Update KYC at sbi-kyc-update.in"],
  ["+91 98765 01234", "Congratulations! You won ₹25 lakh in KBC. Pay ₹5,000 tax to claim."],
  ["BSES-ALERT", "आपका बिजली कनेक्शन आज रात 9:30 बजे काट दिया जाएगा। तुरंत कॉल करें।"],
  ["HR-INFOSYS", "Selected for work from home, ₹5,000/day. Pay ₹499 registration fee."],
  ["CBI-NOTICE", "You are under digital arrest. Stay on video call and transfer ₹50,000."],
];

function bindSlice() {
  const el = $("#slice");
  if (!el) return;
  let n = 0;
  let busy = false;
  let seen = false;
  const fill = () => {
    const [from, text] = SLICE_TEXTS[n % SLICE_TEXTS.length];
    for (const s of el.querySelectorAll(".slice-from")) s.textContent = from;
    for (const s of el.querySelectorAll(".slice-text")) s.textContent = text;
  };
  fill();
  if (REDUCED) return;
  const cut = async (angle) => {
    if (busy) return;
    busy = true;
    el.style.setProperty("--a", `${angle.toFixed(1)}deg`);
    el.classList.add("cut");
    await sleep(1700);
    el.classList.add("gone");
    await sleep(650);
    n++;
    fill();
    el.classList.add("fresh"); // the next message starts small and whole
    el.classList.remove("cut", "gone");
    await frame();
    el.getBoundingClientRect(); // apply the starting state before easing back in
    el.classList.remove("fresh");
    await sleep(500);
    busy = false;
  };
  let start = null;
  el.addEventListener("pointerdown", (e) => { start = [e.clientX, e.clientY]; });
  el.addEventListener("pointerup", (e) => {
    if (!start) return;
    const dx = e.clientX - start[0];
    const dy = e.clientY - start[1];
    start = null;
    let a = Math.hypot(dx, dy) < 12 ? -18 + (Math.random() * 50 - 25) : (Math.atan2(dy, dx) * 180) / Math.PI;
    if (a > 90) a -= 180;
    if (a < -90) a += 180;
    $(".slice-hint")?.remove(); // they found it
    cut(Math.max(-70, Math.min(70, a)));
  });
  el.addEventListener("pointerleave", () => { start = null; });
  if (!("IntersectionObserver" in window)) return;
  new IntersectionObserver((entries) => { seen = entries.some((en) => en.isIntersecting); }, { threshold: 0.5 }).observe(el);
  setInterval(() => { if (seen && !document.hidden && !busy) cut(-18 + (Math.random() * 60 - 30)); }, 5200);
}

// ------------------------------------------------------------------ form
function bindForm() {
  const form = $("#form");
  const file = $("#file");
  file.addEventListener("change", () => file.files[0] && setFile(file.files[0]));
  $("#pick-file").addEventListener("click", () => file.click()); // a real button, so it's keyboard-reachable
  $("#attach-remove").addEventListener("click", () => { state.file = null; state.imageUrl = null; file.value = ""; $("#attachment").hidden = true; });
  $("#attach-hide").addEventListener("click", openMask);
  $("#toggle-extra").addEventListener("click", (e) => {
    const extra = $("#extra");
    extra.hidden = !extra.hidden;
    e.currentTarget.setAttribute("aria-expanded", String(!extra.hidden));
    if (!extra.hidden) $("#url").focus();
  });
  $("#text").addEventListener("input", () => { state.exampleId = null; syncPlaceholder(); });
  $("#text").addEventListener("paste", (e) => {
    const item = [...(e.clipboardData?.items || [])].find((i) => i.type.startsWith("image/"));
    if (item) { e.preventDefault(); setFile(item.getAsFile()); }
  });
  form.addEventListener("dragover", (e) => { e.preventDefault(); form.classList.add("dragging"); });
  form.addEventListener("dragleave", (e) => { if (!form.contains(e.relatedTarget)) form.classList.remove("dragging"); });
  form.addEventListener("drop", (e) => {
    e.preventDefault(); form.classList.remove("dragging");
    const f = [...(e.dataTransfer?.files || [])].find((x) => x.type.startsWith("image/"));
    if (f) setFile(f);
  });
  form.addEventListener("submit", (e) => { e.preventDefault(); submit(); });
}

function setFile(f) {
  if (!f) return;
  if (!/^image\/(png|jpeg|webp)$/.test(f.type)) return formError(U.badType);
  if (f.size > 5 * 1024 * 1024) return formError(U.tooBig);
  state.file = f;
  state.imageUrl = null;
  formError(null);
  if (state.preview) URL.revokeObjectURL(state.preview);
  state.preview = URL.createObjectURL(f);
  showAttachment(state.preview, f.name || U.shot, `${Math.round(f.size / 1024)} KB · ${U.willRead}`);
}

// Black boxes are drawn here, in the browser: the original picture never leaves the device.
async function openMask() {
  if (!state.file) return;
  const canvas = $("#mask-canvas");
  const ctx = canvas.getContext("2d");
  let bitmap;
  try { bitmap = await createImageBitmap(state.file); } catch { return formError(U.badType); }
  const boxes = [];
  let start = null;
  canvas.width = bitmap.width;
  canvas.height = bitmap.height;
  const draw = (extra) => {
    ctx.drawImage(bitmap, 0, 0);
    ctx.fillStyle = "#000";
    for (const b of extra ? [...boxes, extra] : boxes) ctx.fillRect(...b);
  };
  const at = (e) => {
    const r = canvas.getBoundingClientRect();
    return [((e.clientX - r.left) * canvas.width) / r.width, ((e.clientY - r.top) * canvas.height) / r.height];
  };
  const box = (e) => { const [x, y] = at(e); return [Math.min(x, start[0]), Math.min(y, start[1]), Math.abs(x - start[0]), Math.abs(y - start[1])]; };
  canvas.onpointerdown = (e) => { start = at(e); canvas.setPointerCapture(e.pointerId); };
  canvas.onpointermove = (e) => { if (start) draw(box(e)); };
  canvas.onpointerup = (e) => { if (!start) return; const b = box(e); start = null; if (b[2] > 3 && b[3] > 3) boxes.push(b); draw(); };
  canvas.onpointercancel = () => { start = null; draw(); };
  // Keyboard: arrows move an outline, Shift+arrows resize it, Enter or Space blacks it out.
  const cursor = [canvas.width * 0.1, canvas.height * 0.1, canvas.width * 0.3, canvas.height * 0.06];
  const outline = () => { draw(); ctx.lineWidth = Math.max(2, canvas.width / 200); ctx.strokeStyle = "#d93a1f"; ctx.strokeRect(...cursor); };
  canvas.onkeydown = (e) => {
    const step = Math.max(4, canvas.width * 0.02);
    const move = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] }[e.key];
    if (move) {
      const at = e.shiftKey ? 2 : 0;
      cursor[at] = Math.max(at ? step : 0, Math.min(canvas.width - (at ? cursor[0] : cursor[2]), cursor[at] + move[0]));
      cursor[at + 1] = Math.max(at ? step : 0, Math.min(canvas.height - (at ? cursor[1] : cursor[3]), cursor[at + 1] + move[1]));
    } else if (e.key === "Enter" || e.key === " ") boxes.push([...cursor]);
    else return;
    e.preventDefault();
    outline();
  };
  canvas.onfocus = () => { if (canvas.matches(":focus-visible")) outline(); };
  canvas.onblur = () => draw();
  $("#mask-undo").onclick = () => { boxes.pop(); draw(); };
  $("#mask-cancel").onclick = () => $("#mask").close();
  $("#mask-done").onclick = () => {
    draw();
    const name = (state.file.name || "screenshot").replace(/\.\w+$/, "") + ".jpg";
    $("#mask-done").disabled = true;
    canvas.toBlob((blob) => {
      $("#mask-done").disabled = false;
      if (!blob) return; // stay open: closing would leave the unmasked picture attached
      setFile(new File([blob], name, { type: "image/jpeg" }));
      $("#mask").close();
    }, "image/jpeg", 0.92);
  };
  draw();
  $("#mask").showModal();
}

function showAttachment(src, name, meta) {
  $("#attach-hide").hidden = !state.file;
  $("#attach-thumb").src = src;
  $("#attach-name").textContent = name;
  $("#attach-meta").textContent = meta;
  $("#attachment").hidden = false;
}

function clearForm() {
  $("#text").value = ""; $("#url").value = ""; $("#phone").value = "";
  state.file = null; state.imageUrl = null; state.exampleId = null;
  $("#file").value = ""; $("#attachment").hidden = true; formError(null);
  syncPlaceholder();
}

function formError(msg) {
  const el = $("#form-error");
  el.textContent = msg || "";
  el.hidden = !msg;
}

async function submit() {
  if (state.submitting) return;
  const text = $("#text").value.trim();
  const url = $("#url").value.trim();
  const phone = $("#phone").value.trim();
  if (!text && !url && !phone && !state.file && !state.imageUrl) {
    return formError(U.empty);
  }
  const fd = new FormData();
  if (text) fd.append("text", text);
  if (url) fd.append("url", url);
  if (phone) fd.append("phone", phone);
  if (state.file) fd.append("image", state.file, state.file.name || "screenshot.png");
  if (state.imageUrl) fd.append("image_url", state.imageUrl);
  if (state.exampleId) fd.append("example_id", state.exampleId);
  fd.append("lang", state.ui === "hi" ? "hi" : "auto"); // English page: the report follows the message's language
  state.lastForm = { fd, text, preview: state.file ? state.preview : state.imageUrl };
  state.submitting = true;
  try { await vanish(); } finally { state.submitting = false; }
  run(fd);
}

// The message dissolves into particles, swept from right to left, before the check starts.
async function vanish() {
  const ta = $("#text");
  const canvas = $("#vanish");
  if (REDUCED || !ta.value.trim() || !canvas.getContext) return;
  const w = ta.clientWidth;
  const ht = ta.clientHeight;
  if (!w || !ht) return; // not on screen: nothing to dissolve
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  canvas.width = Math.round(w * dpr);
  canvas.height = Math.round(ht * dpr);
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  const cs = getComputedStyle(ta);
  const size = parseFloat(cs.fontSize);
  const lh = parseFloat(cs.lineHeight) || size * 1.55;
  const padL = parseFloat(cs.paddingLeft);
  const padT = parseFloat(cs.paddingTop);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.font = `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
  ctx.textBaseline = "top";
  ctx.fillStyle = "#000";
  const lines = wrapText(ctx, ta.value, w - padL - parseFloat(cs.paddingRight));
  const first = Math.floor(ta.scrollTop / lh);
  lines.slice(first, first + Math.ceil(ht / lh)).forEach((ln, i) => ctx.fillText(ln, padL, padT + i * lh + (lh - size) / 2));

  const data = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
  const pts = [];
  const gap = Math.max(1, Math.round(2 * dpr));
  for (let y = 0; y < canvas.height; y += gap) {
    for (let x = 0; x < canvas.width; x += gap) {
      if (data[(y * canvas.width + x) * 4 + 3] > 110) pts.push({ x: x / dpr, y: y / dpr, r: 1.7 });
    }
  }
  ta.classList.add("vanishing");
  let sweep = w;
  const speed = w / 28;
  const animation = new Promise((resolve) => {
    let resolved = false;
    const tick = () => {
      ctx.clearRect(0, 0, w, ht);
      sweep -= speed;
      let alive = 0;
      for (const p of pts) {
        if (p.r <= 0) continue;
        if (p.x > sweep) {
          p.x += Math.random() * 2.6 - 0.8;
          p.y += Math.random() * 2.4 - 1.2;
          p.r -= 0.05 + Math.random() * 0.06;
          if (p.r <= 0) continue;
          ctx.fillStyle = "#d93a1f";
        } else {
          ctx.fillStyle = "#16130f";
        }
        alive++;
        ctx.fillRect(p.x, p.y, p.r, p.r);
      }
      if (!resolved && sweep < -30) { resolved = true; resolve(); }
      if (alive) requestAnimationFrame(tick);
      else { ctx.clearRect(0, 0, w, ht); ta.classList.remove("vanishing"); if (!resolved) resolve(); }
    };
    requestAnimationFrame(tick);
  });
  await Promise.race([animation, sleep(900)]);
}

function wrapText(ctx, text, maxW) {
  const out = [];
  for (const para of text.split("\n")) {
    let line = "";
    for (const word of para.split(/(\s+)/)) {
      const next = line + word;
      if (line.trim() && ctx.measureText(next).width > maxW) { out.push(line.trimEnd()); line = word.trimStart(); }
      else line = next;
    }
    out.push(line);
  }
  return out;
}

// ------------------------------------------------------------------ investigation stream
function show(view) {
  for (const id of ["view-home", "view-login", "view-run", "view-report"]) $("#" + id).hidden = id !== view;
  $("#report-orb").hidden = view !== "view-report";
  if (view === "view-home" || view === "view-login") setMood("idle");
  if (view === "view-home") { $("#text").classList.remove("vanishing"); $("#vanish").width = 0; state.flipFit?.(); }
  scene?.refresh();
  window.scrollTo({ top: 0, behavior: REDUCED ? "auto" : "smooth" });
}

async function run(fd, retried = false) {
  const view = $("#view-run");
  const timeline = h("ol", { class: "timeline" });
  const card = h("div", { class: "card timeline-card" }, h("span", { class: "beam", "aria-hidden": "true" }), timeline);
  const steps = {};
  // The tracing beam fills as checks finish.
  const progress = () => {
    const all = Object.values(steps);
    const finished = all.filter((li) => /\b(done|empty|failed)\b/.test(li.className)).length;
    card.style.setProperty("--p", all.length ? (finished / all.length).toFixed(3) : "0");
  };
  const addStep = (id, label, opts = {}) => {
    const li = h("li", { class: `step ${opts.status || "pending"}` },
      h("span", { class: "ic" }), h("div", { class: "label" }, opts.engine ? engineTag(opts.engine) : null, label),
      h("span", { class: "meta" }));
    steps[id] = li;
    timeline.append(li);
    progress();
    return li;
  };
  const setStep = (id, status, meta) => {
    const li = steps[id];
    if (!li) return;
    li.className = `step ${status}`;
    const ic = li.querySelector(".ic");
    ic.replaceChildren(status === "done" ? icon("check") : status === "empty" ? icon("dash") : status === "failed" ? icon("x") : "");
    if (meta !== undefined) li.querySelector(".meta").textContent = meta;
    progress();
  };

  const cancel = h("button", { class: "btn ghost", type: "button", onclick: () => { state.controller?.abort(); show("view-home"); } }, U.cancel);
  view.replaceChildren(...[
    h("div", { class: "run-head" },
      h("div", { class: "scanner", "aria-hidden": "true", "data-orb": "1" }, icon("shield")),
      h("div", {}, h("h2", { class: "shimmer", text: U.checking }), h("p", { class: "run-sub", text: U.running })),
      cancel),
    inputPreview(),
    card,
    waitTip(),
  ].filter(Boolean));
  addStep("read", U.waitRead, { status: "running" });
  show("view-run");
  setMood("scan");
  const slow = setTimeout(() => {
    if (steps.read?.classList.contains("running")) setStep("read", "running", U.slow);
  }, 8000);
  // A visible clock: free models can take a minute, and a still screen looks frozen.
  const sub = view.querySelector(".run-sub");
  const t0 = Date.now();
  const clock = setInterval(() => {
    if (!sub.isConnected) return clearInterval(clock);
    sub.textContent = `${U.running} · ${Math.round((Date.now() - t0) / 1000)} s`;
  }, 1000);

  const stop = () => { clearInterval(clock); clearTimeout(slow); };
  const controller = new AbortController();
  state.controller = controller;
  let res;
  try {
    res = await fetch("/api/investigations", { method: "POST", body: fd, signal: controller.signal });
  } catch (err) {
    stop();
    if (err.name === "AbortError") return;
    return renderError(U.offline, U.offlineText);
  }
  if (!res.ok) {
    stop();
    if (res.status === 401) return askToSignIn();
    const j = await res.json().catch(() => ({}));
    show("view-home");
    return formError(errorText(j.error));
  }

  let weighAdded = false;
  let finished = false; // a report or an error arrived; otherwise the stream was cut off
  const handle = (ev) => {
    switch (ev.type) {
      case "queued":
        setStep("read", "running", U.queued); break;
      case "claims": {
        clearTimeout(slow);
        view.querySelector(".thumb.scan")?.classList.remove("scan");
        setStep("read", "done", ev.extraction === "llm" ? "" : U.basic);
        const chips = h("div", { class: "claim-chips" }, (ev.chips || []).map((c) => h("span", { class: "claim" }, h("b", { text: chipLabel(c.label) }), c.value)));
        if (!ev.chips?.length) chips.append(h("span", { class: "claim" }, U.nothing));
        steps.read.querySelector(".label").append(chips);
        break;
      }
      case "plan":
        for (const c of ev.checks || []) addStep(c.id, checkLabel(c), { engine: c.engine });
        if (!(ev.checks || []).length && !steps.none) addStep("none", U.nothingToSearch, { status: "empty" });
        break;
      case "check": {
        if (ev.status === "running") { setStep(ev.id, "running"); break; }
        setStep(ev.id, ev.status === "done" ? "done" : ev.status === "no_results" ? "empty" : "failed", checkMeta(ev));
        break;
      }
      case "stage":
        if (ev.name === "weigh" && !weighAdded) { weighAdded = true; addStep("weigh", U.weigh, { status: "running" }); }
        if (ev.name === "weigh" && ev.status === "done") setStep("weigh", "done");
        break;
      case "report":
        finished = true;
        renderReport(ev.report); break;
      case "error":
        finished = true;
        renderError(U.unfinished, U.errors[ev.code] || ev.message || U.retryText, ev.retryable); break;
    }
  };

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });
      let i;
      while ((i = buf.indexOf("\n")) >= 0) {
        const line = buf.slice(0, i).trim();
        buf = buf.slice(i + 1);
        if (line) { try { handle(JSON.parse(line)); } catch (e) { console.error(e); } }
      }
    }
  } catch (err) {
    if (err.name === "AbortError") return;
  } finally {
    stop();
  }
  // The server restarted or the connection dropped: say so instead of showing "Checking…" for ever.
  if (finished || controller.signal.aborted) return;
  if (!retried) { // most often a restart: try once more by ourselves
    setStep("read", "running", U.reconnecting);
    await sleep(4000);
    if (!controller.signal.aborted) return run(fd, true);
    return;
  }
  renderError(U.broken, U.brokenText, true);
}

// Safety advice that changes every few seconds, so the wait isn't a blank screen.
function waitTip() {
  let i = Math.floor(Math.random() * U.tips.length);
  const box = h("div", { class: "card wait-tip" }, h("span", { class: "kicker", text: U.tipHead }), h("p", { text: U.tips[i] }));
  const timer = setInterval(() => {
    if (!box.isConnected || $("#view-run").hidden) return clearInterval(timer);
    i = (i + 1) % U.tips.length;
    box.lastChild.replaceWith(h("p", { text: U.tips[i] }));
  }, 4500);
  return box;
}

function inputPreview() {
  const lf = state.lastForm || {};
  if (!lf.text && !lf.preview) return null;
  return h("div", { class: "card input-preview" },
    lf.preview ? h("div", { class: "thumb scan" }, h("img", { src: lf.preview, alt: U.yours, referrerpolicy: "no-referrer" })) : null,
    lf.text ? h("p", { text: lf.text }) : h("p", { text: U.shot }));
}

function engineTag(engine) {
  const [label, ic] = ENGINES[engine] || [engine, "search"];
  return h("span", { class: `engine ${engine}` }, icon(ic), label);
}

function renderError(title, message, retryable = true) {
  const view = $("#view-report");
  view.replaceChildren(h("div", { class: "card error-card" },
    h("h2", { text: title }), h("p", { text: message }),
    h("div", { class: "report-actions" },
      retryable && state.lastForm ? h("button", { class: "btn primary", type: "button", onclick: () => run(state.lastForm.fd) }, icon("refresh"), U.again) : null,
      h("button", { class: "btn ghost", type: "button", onclick: () => show("view-home") }, U.back))));
  show("view-report");
  setMood("UNVERIFIED");
}

// ------------------------------------------------------------------ report motion
function gauge(score, label) {
  const C = 2 * Math.PI * 52;
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 120 120");
  svg.setAttribute("aria-hidden", "true");
  const circle = (cls) => {
    const c = document.createElementNS(SVG_NS, "circle");
    for (const [k, v] of Object.entries({ cx: 60, cy: 60, r: 52, class: cls })) c.setAttribute(k, v);
    return c;
  };
  const arc = circle("arc");
  arc.setAttribute("stroke-dasharray", C.toFixed(2));
  const still = REDUCED || QUIET;
  arc.style.strokeDashoffset = still ? C * (1 - score / 100) : C;
  svg.append(circle("track"), arc);
  const num = h("b", { text: still ? String(score) : "0" });
  if (!still) {
    requestAnimationFrame(() => requestAnimationFrame(() => { arc.style.strokeDashoffset = C * (1 - score / 100); }));
    const t0 = performance.now();
    const tick = (t) => {
      const k = Math.min(1, (t - t0) / 1300);
      num.textContent = String(Math.round(score * (1 - Math.pow(1 - k, 3))));
      if (k < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  }
  return h("div", { class: "gauge", role: "img", "aria-label": `${score} ${label} / 100` }, svg,
    h("div", { class: "gauge-num", "aria-hidden": "true" }, num, h("small", { text: label })));
}

// Meteors for risky verdicts, sparkles for the rest (after Aceternity's "Meteors" and "Sparkles").
function verdictFx(level) {
  const box = h("div", { class: "verdict-fx", "aria-hidden": "true" });
  if (REDUCED) return box;
  const rnd = (a, b) => a + Math.random() * (b - a);
  const meteors = level === "HIGH_RISK" ? 16 : level === "SUSPICIOUS" ? 8 : 0;
  for (let i = 0; i < meteors; i++) {
    const m = h("span", { class: "meteor" });
    m.style.setProperty("--t", `${rnd(-15, 35).toFixed(1)}%`);
    m.style.setProperty("--l", `${rnd(-10, 90).toFixed(1)}%`);
    m.style.setProperty("--d", `${rnd(0, 7).toFixed(2)}s`);
    m.style.setProperty("--dur", `${rnd(4, 9).toFixed(2)}s`);
    box.append(m);
  }
  for (let i = 0; i < (meteors ? 0 : 28); i++) {
    const s = h("span", { class: "sparkle" });
    s.style.setProperty("--t", `${rnd(4, 96).toFixed(1)}%`);
    s.style.setProperty("--l", `${rnd(2, 98).toFixed(1)}%`);
    s.style.setProperty("--s", `${rnd(1.5, 3.4).toFixed(1)}px`);
    s.style.setProperty("--d", `${rnd(0, 4).toFixed(2)}s`);
    s.style.setProperty("--dur", `${rnd(2, 4.5).toFixed(2)}s`);
    box.append(s);
  }
  return box;
}

// Words fade in from a blur, one after another (after Aceternity's "Text Generate Effect").
function textGenerate(text, cls) {
  const p = h("p", { class: cls });
  if (REDUCED) { p.textContent = text; return p; }
  let n = 0;
  for (const part of text.split(/(\s+)/)) {
    if (!part) continue;
    if (/^\s+$/.test(part)) { p.append(part); continue; }
    const s = h("span", { class: "tg", text: part });
    s.style.setProperty("--d", `${(0.3 + n++ * 0.045).toFixed(3)}s`);
    p.append(s);
  }
  return p;
}

function reveal(el, delay = 0) {
  if (!el || REDUCED) return el;
  el.classList.add("reveal");
  if (delay) el.style.setProperty("--d", `${delay.toFixed(2)}s`);
  return el;
}

function observeReveals(root) {
  const els = root.querySelectorAll(".reveal:not(.in)");
  if (!("IntersectionObserver" in window)) { els.forEach((e) => e.classList.add("in")); return; }
  const io = new IntersectionObserver((entries) => {
    for (const en of entries) if (en.isIntersecting) { en.target.classList.add("in"); io.unobserve(en.target); }
  }, { rootMargin: "0px 0px -6% 0px" });
  els.forEach((e) => io.observe(e));
}

// ------------------------------------------------------------------ report
function localize(r, code, orig) {
  const tr = r.translations[code];
  return {
    ...r, _orig: orig, language: code, level_title: tr.level_title, level_subtitle: tr.level_subtitle,
    headline: tr.headline, confidence_reason: tr.confidence_reason,
    flags: r.flags.map((f) => ({ ...f, ...(tr.flags[f.signal_id] || {}) })),
    recommendations: r.recommendations.map((x) => ({ ...x, text: tr.recommendations[x.id] ?? x.text })),
  };
}

function langSwitch(r) {
  const orig = r._orig || r.language;
  const langs = ["en", "hi", ...(orig === "hinglish" ? ["hinglish"] : [])].filter((c) => r.translations?.[c]);
  if (langs.length < 2) return null;
  return h("div", { class: "lang-switch", role: "group", "aria-label": "Report language" }, icon("globe"),
    langs.map((c) => h("button", {
      type: "button", lang: LANG_TAG[c], "aria-pressed": String(c === r.language),
      onclick: () => {
        if (c === r.language) return;
        QUIET = true;
        try { renderReport(localize(r, c, orig)); } finally { QUIET = false; }
        $("#view-report .lang-switch [aria-pressed=true]")?.focus();
      },
    }, LANG_NAME[c])));
}

function renderReport(r) {
  if (location.hash !== `#r=${r.id}`) history.replaceState(null, "", `#r=${r.id}`);
  const t = { ...T.en, ...(T[r.language] || {}), sev: SEVERITY[r.language] || SEVERITY.en };
  const ev = Object.fromEntries((r.evidence || []).map((e) => [e.id, e]));
  const view = $("#view-report");
  view.lang = r.language === "hi" ? "hi" : r.language === "hinglish" ? "hi-Latn" : "en"; // right voice for screen readers
  const risk = r.flags.filter((f) => f.polarity === "risk");
  const trust = r.flags.filter((f) => f.polarity === "trust");

  const verdict = h("div", { class: `verdict ${r.level}` },
    verdictFx(r.level),
    h("div", { class: "verdict-main" },
      gauge(r.score, t.points),
      h("div", {},
        h("div", { class: "verdict-kicker" }, icon(VERDICT_ICON[r.level]), h("span", { text: r.level_subtitle })),
        h("h2", { text: r.level_title, tabindex: "-1" }))),
    textGenerate(r.headline, "headline"),
    h("div", { class: "confidence" },
      h("span", {}, `${t.confidence}: `, h("span", { class: "conf-badge", text: t.conf[r.confidence] || r.confidence })),
      h("span", { text: r.confidence_reason }),
      r.mode === "replay" ? h("span", { class: "mode-note", text: `${t.recorded}${r.recorded_at ? " · " + r.recorded_at.slice(0, 10) : ""}` }) : null));

  const todo = reveal(h("section", { class: "section" }, h("h3", { text: t.now }),
    h("div", { class: "card todo" }, h("ol", {}, r.recommendations.map((rec) =>
      h("li", {}, rec.text, rec.link ? [" ", h("a", { href: rec.link, target: "_blank", rel: "noopener noreferrer", "aria-label": "Open link" }, icon("external"))] : null))))));

  const why = risk.length ? h("section", { class: "section" }, reveal(h("h3", { text: t.why })),
    h("div", { class: "flags" }, risk.map((f, i) => reveal(flagCard(f, ev, t), Math.min(i, 6) * 0.06)))) : null;
  const ok = trust.length ? h("section", { class: "section" }, reveal(h("h3", { text: t.ok })),
    h("div", { class: "flags" }, trust.map((f, i) => reveal(flagCard(f, ev, t), Math.min(i, 6) * 0.06)))) : null;

  const checked = reveal(h("section", { class: "section" }, h("h3", { text: t.checked }),
    h("div", { class: "card checks" }, h("ol", { class: "timeline" },
      r.checks.length ? r.checks.map((c) => {
        const status = c.status === "done" ? "done" : c.status === "no_results" ? "empty" : "failed";
        return h("li", { class: `step ${status}` }, h("span", { class: "ic" }, status === "done" ? icon("check") : status === "empty" ? icon("dash") : icon("x")),
          h("div", { class: "label" }, engineTag(c.engine), (r.language === "hi" && c.label_hi) || c.label), h("span", { class: "meta", text: checkMeta(c) }));
      }) : h("li", { class: "step empty" }, h("span", { class: "ic" }, icon("dash")), h("div", { class: "label", text: r.confidence_reason }), h("span"))))));

  const decided = reveal(h("section", { class: "section" }, h("details", { class: "card decided" },
    h("summary", {}, icon("chevron"), t.how),
    h("div", { class: "decided-body" },
      h("p", { text: t.howText }),
      h("div", { class: "formula-term" },
        h("div", { class: "term-bar" }, h("i"), h("i"), h("i"), h("span", { text: "scamurai · risk engine" })),
        h("div", { class: "formula", text: `trust  = 1 − Π(1 − w·c)   over confirmations of the same item\nrisk   = w · c · (1 − 0.75 · trust)\npoints = 100 · (1 − Π(1 − risk)) = ${r.score}` })),
      h("div", { class: "table-wrap" }, h("table", {},
        h("thead", {}, h("tr", {}, h("th", { text: t.signal }), h("th", { class: "num", text: "w" }), h("th", { class: "num", text: "c" }), h("th", { class: "num", text: "w·c" }))),
        h("tbody", {}, r.flags.map((f) => h("tr", {},
          h("td", {}, h("span", { class: "code", text: f.code }), f.title),
          h("td", { class: "num", text: f.weight.toFixed(2) }), h("td", { class: "num", text: f.confidence.toFixed(2) }),
          h("td", { class: "num", text: (f.polarity === "trust" ? "−" : "+") + f.contribution.toFixed(2) })))))),
      h("p", { text: t.total(r.score) }),
      (r.caps_applied || []).map((c) => h("p", { text: CAPS[c] || c })),
      h("p", { class: "mode-note", text: t.stats(r.stats) })))));

  const read = r.claims_summary.length ? reveal(h("section", { class: "section" }, h("details", { class: "card decided" },
    h("summary", {}, icon("chevron"), t.read),
    h("div", { class: "decided-body" }, h("div", { class: "claim-chips" },
      r.claims_summary.map((c) => h("span", { class: "claim" }, h("b", { text: chipLabel(c.label) }), c.value))))))) : null;

  const copyBtn = h("button", { class: "btn ghost", type: "button" }, icon("copy"), h("span", { text: t.copy }));
  copyBtn.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(summaryText(r, ev)); copyBtn.lastChild.textContent = t.copied; } catch { /* clipboard blocked */ }
  });
  const again = h("span", { class: "cta-wrap" }, h("button", { class: "btn primary", type: "button",
    onclick: () => { clearForm(); history.replaceState(null, "", "/"); show("view-home"); $("#text").focus(); } }, t.again, icon("arrow")));
  const stored = state.health?.stores_reports !== false;
  const actions = reveal(h("div", { class: "report-actions" }, again, copyBtn, stored ? deleteButton(r, t) : null));

  const rulesOnly = r.stats.extraction !== "llm";
  const llmDown = rulesOnly && (r.notes || []).some((n) => n.startsWith("llm:"));
  const notice = r.mode === "replay" && rulesOnly ? h("p", { class: "notice", text: t.basicOnly })
    : llmDown ? h("p", { class: "notice", text: t.busyAi }) : null;
  if (notice) verdict.append(notice);
  const urgentFirst = r.level === "HIGH_RISK" || r.level === "SUSPICIOUS";
  const tools = langSwitch(r);
  view.replaceChildren(...[tools ? h("div", { class: "report-tools" }, tools) : null, verdict, urgentFirst ? todo : null, why, ok,
    urgentFirst ? null : todo, checked, decided, read, stored ? voteRow(r, t) : null, actions].filter(Boolean));
  show("view-report");
  setMood(r.level);
  observeReveals(view);
  if (!QUIET) $(".verdict h2", view).focus({ preventScroll: true }); // screen readers and keyboards continue from the verdict
}

// Votes are how wrong verdicts get noticed. They carry the verdict, never the message.
function voteRow(r, t) {
  const row = h("div", { class: "vote", role: "group", "aria-label": t.vote }, h("span", { text: t.vote }));
  const send = async (vote) => {
    const body = new FormData();
    body.append("vote", vote);
    try {
      const res = await fetch(`/api/investigations/${r.id}/feedback`, { method: "POST", body });
      if (res.ok) row.replaceChildren(h("span", { role: "status", text: t.thanks }));
    } catch { /* offline: leave the buttons for another try */ }
  };
  row.append(h("button", { class: "btn ghost small", type: "button", onclick: () => send("right") }, t.right),
    h("button", { class: "btn ghost small", type: "button", onclick: () => send("wrong") }, t.wrong));
  return row;
}

function deleteButton(r, t) {
  let armed = false;
  const btn = h("button", { class: "btn ghost", type: "button" }, t.del);
  btn.addEventListener("click", async () => {
    if (!armed) { armed = true; btn.textContent = t.sure; btn.classList.add("danger"); return; }
    try {
      const res = await fetch(`/api/investigations/${r.id}`, { method: "DELETE" });
      if (!res.ok && res.status !== 404) throw new Error();
    } catch { btn.textContent = U.wrong; armed = false; return; }
    clearForm();
    history.replaceState(null, "", "/");
    $("#view-report").replaceChildren();
    show("view-home");
    formError(t.deleted);
  });
  return btn;
}

function flagCard(f, ev, t) {
  const items = f.evidence_ids.map((id) => ev[id]).filter(Boolean);
  const products = items.filter((e) => (e.kind === "lens_match" || e.kind === "shopping_offer") && e.thumbnail);
  const others = items.filter((e) => !products.includes(e));
  const list = h("div", { hidden: true },
    products.length ? h("ul", { class: "products" }, products.map(productCard)) : null,
    others.length ? h("ul", { class: "evidence" }, others.map((e) => evidenceItem(e, t))) : null);
  const toggle = h("button", { class: "toggle", type: "button", "aria-expanded": "false" }, icon("chevron"), t.sources(items.length));
  toggle.addEventListener("click", () => {
    list.hidden = !list.hidden;
    toggle.setAttribute("aria-expanded", String(!list.hidden));
  });
  // The strongest visual evidence is open by default.
  if (products.length || f.severity === "critical") { list.hidden = false; toggle.setAttribute("aria-expanded", "true"); }
  return h("article", { class: `card flag spot-card ${f.severity}` },
    h("div", { class: "flag-head" }, h("span", { class: "flag-title", text: f.title }), h("span", { class: "sev", text: (t.sev || SEVERITY.en)[f.severity] || f.severity })),
    h("p", { text: f.explanation }),
    items.length ? toggle : null, list);
}

function productCard(e) {
  const price = e.data?.price_inr ? "₹" + Math.round(e.data.price_inr).toLocaleString("en-IN") : (e.data?.price_text || "");
  const body = [h("img", { src: e.thumbnail, alt: "", loading: "lazy", referrerpolicy: "no-referrer" }),
    h("div", { class: "p-body" }, h("div", { class: "p-price", text: price || "—" }), h("div", { class: "p-src", text: e.data?.source || e.domain || "" }))];
  return h("li", {}, e.clickable && e.url
    ? h("a", { class: "product", href: e.url, target: "_blank", rel: "noopener noreferrer nofollow", title: e.title }, body)
    : h("div", { class: "product", title: e.title }, body));
}

function evidenceItem(e, t = T.en) {
  if (e.kind === "message_span") {
    return h("li", { class: "ev quote" }, h("div", { class: "ev-top" }, h("span", { class: "src message", text: t.fromMessage })),
      h("div", { class: "ev-title", text: `“${e.title}”` }));
  }
  if (e.kind === "search") { // cited by "not found" findings: let the reader re-run the exact search
    return h("li", { class: "ev" },
      h("div", { class: "ev-top" }, h("span", { class: "src search", text: t.ran }),
        h("span", { class: "ev-site", text: (ENGINES[e.engine] || ["Google Search"])[0] })),
      h("a", { class: "ev-title mono", href: e.url, target: "_blank", rel: "noopener noreferrer nofollow" }, e.title, icon("external")),
      h("p", { class: "ev-snippet", text: t.rerun }));
  }
  const site = e.data?.source || e.domain || "";
  const date = e.published_at ? new Date(e.published_at).toLocaleDateString("en-IN", { year: "numeric", month: "short", day: "numeric" }) : "";
  const title = e.clickable && e.url
    ? h("a", { class: "ev-title", href: e.url, target: "_blank", rel: "noopener noreferrer nofollow" }, e.title, icon("external"))
    : h("div", { class: "ev-title" }, e.title, e.url ? h("div", { class: "defanged", text: "Not linked: " + defang(e.url) }) : null);
  const extra = e.kind === "place" ? [e.data?.type, e.snippet].filter(Boolean).join(" · ")
    : e.kind === "job" ? [e.data?.company, e.data?.location, e.data?.via].filter(Boolean).join(" · ")
    : e.snippet;
  return h("li", { class: "ev" },
    h("div", { class: "ev-top" }, h("span", { class: `src ${e.source_class}`, text: (t.src || SOURCE)[e.source_class] || "Web" }),
      h("span", { class: "ev-site", text: [site, date].filter(Boolean).join(" · ") })),
    title, extra ? h("p", { class: "ev-snippet", text: extra }) : null);
}

function defang(url) {
  try { const u = new URL(url); return u.hostname.replace(/\.(?=[^.]+$)/, "[.]"); } catch { return "link"; }
}

function summaryText(r, ev) {
  const lines = [`Scamurai check: ${r.level_title.toUpperCase()}`, r.headline, ""];
  for (const f of r.flags.filter((x) => x.polarity === "risk").slice(0, 5)) {
    const src = f.evidence_ids.map((id) => ev[id]).find((e) => e && e.url && e.clickable && (e.data?.source || e.domain));
    lines.push(`• ${f.title}${src ? ` (${src.data?.source || src.domain})` : ""}`);
  }
  if (r.recommendations.length) { lines.push(""); for (const rec of r.recommendations.slice(0, 4)) lines.push(`→ ${rec.text}`); }
  const end = { ...T.en, ...(T[r.language] || {}) }.copyEnd;
  lines.push("", r.mode !== "replay" ? end.live : r.stats.extraction === "llm" ? end.replay : end.rules);
  return lines.join("\n");
}
