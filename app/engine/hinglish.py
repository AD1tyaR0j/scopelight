"""Hinglish and Devanagari text normalization for voice notes and client requests.

Converts spoken/transcribed Devanagari Hindi-English code-switching into Romanized Hinglish
and builds offset-mapped views so rules can extract from Devanagari text while citing
exact verbatim substrings from the original input.
"""
from __future__ import annotations

import re

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097f]")

# Domain-accurate Hindi/Devanagari -> Romanized Hinglish tokens matching Scopelight's lexicon.
_VOCAB: dict[str, str] = {
    # Digits
    "०": "0", "१": "1", "२": "2", "३": "3", "४": "4",
    "५": "5", "६": "6", "७": "7", "८": "8", "९": "9",
    # Project types & platforms
    "वेबसाइट": "website", "वेबसाईट": "website", "वेबसाइटें": "website", "वेबसाइट्स": "website",
    "साइट": "site", "साईट": "site", "साइट्स": "site",
    "ऐप": "app", "एप": "app", "ऍप": "app", "ऐप्स": "app", "एप्स": "app",
    "एप्लीकेशन": "application", "ऐप्लीकेशन": "application", "एप्लिकेशन": "application",
    "मोबाइल": "mobile", "एंड्रॉयड": "android", "एंड्रॉइड": "android", "आईओएस": "ios", "आयओएस": "ios",
    "डैशबोर्ड": "dashboard", "ई-कॉमर्स": "ecommerce", "ईकॉमर्स": "ecommerce", "पोर्टफोलियो": "portfolio",
    "स्टोर": "store", "ऑनलाइन": "online", "शॉप": "shop", "दुकान": "shop",
    "वर्डप्रेस": "wordpress", "शॉपिफाई": "shopify", "शॉपिफ़ाई": "shopify", "विक्स": "wix", "वेबफ्लो": "webflow",
    "रिएक्ट": "react", "नेक्स्टजेएस": "nextjs", "व्यू": "vue", "एंगुलर": "angular",
    "लारावेल": "laravel", "जेंगो": "django", "नोड": "nodejs",
    "फ्लटर": "flutter", "पीएचपी": "php", "पायथन": "python", "डेटाबेस": "database",
    "फायरबेस": "firebase", "फ़ायरबेस": "firebase", "सुपाबेस": "supabase",
    "मोंगोडीबी": "mongodb", "मायएसक्यूएल": "mysql", "पोस्टग्रेस": "postgres", "फिग्मा": "figma", "फ़िग्मा": "figma",
    # Pages & sections
    "पेज": "pages", "पेज़": "pages", "पेजेस": "pages", "पेजों": "pages", "पन्ने": "pages",
    "स्क्रीन": "screens", "स्क्रीन्स": "screens", "स्क्रीनों": "screens",
    "होम": "home", "होमपेज": "homepage", "अबाउट": "about", "एबाउट": "about",
    "कॉन्टैक्ट": "contact", "कांटेक्ट": "contact", "संपर्क": "contact",
    "गैलरी": "gallery", "मेनू": "menu", "मेन्यू": "menu",
    "सर्विसेज": "services", "सर्विस": "service", "प्रोडक्ट्स": "products", "प्रोडक्ट": "product",
    "प्राइसिंग": "pricing", "टीम": "team", "ब्लॉग": "blog", "इवेंट्स": "events",
    "करियर": "careers", "करियर्स": "careers", "शेड्यूल": "schedule", "क्लासेस": "classes",
    "कोर्स": "course", "कोर्सेस": "courses", "टेस्टिमोनियल्स": "testimonials",
    # Features
    "बुकिंग": "booking", "अपोइंटमेंट": "appointment", "अपॉइंटमेंट": "appointment",
    "पेमेंट": "payment", "पेमेंट्स": "payments", "पेमेन्ट": "payment",
    "गेटवे": "gateway", "चेकआउट": "checkout", "कार्ट": "cart", "ऑर्डर": "order", "ऑर्डर्स": "orders",
    "लॉगिन": "login", "लॉग-इन": "login", "साइनअप": "signup", "साइन-अप": "signup",
    "रजिस्ट्रेशन": "registration", "रजिस्टर": "registration", "अकाउंट": "account", "ओटीपी": "otp",
    "फॉर्म": "form", "फ़ॉर्म": "form", "फॉर्म्स": "forms", "फ़ॉर्म्स": "forms",
    "इंक्वायरी": "inquiry", "इन्क्वायरी": "inquiry", "एडमिन": "admin", "पैनल": "panel",
    "चैट": "chat", "चैटबॉट": "chatbot", "व्हाट्सएप": "whatsapp", "व्हाट्सऐप": "whatsapp", "वॉट्सऐप": "whatsapp",
    "ईमेल": "email", "सर्च": "search", "फिल्टर": "filters", "फिल्टर्स": "filters",
    "रिव्यू": "reviews", "रिव्यूज": "reviews", "रेटिंग": "ratings",
    "मैप": "map", "मैप्स": "maps", "कैलेंडर": "calendar", "नोटिफिकेशन": "notifications", "नोटिफिकेशन्स": "notifications",
    "सब्सक्रिप्शन": "subscriptions", "सब्सक्रिप्शन्स": "subscriptions", "मेम्बरशिप": "membership", "मेंबरशिप": "membership",
    "इन्वेंटरी": "inventory", "ट्रैकिंग": "tracking", "डिलीवरी": "delivery",
    "रेजरपे": "razorpay", "रेज़रपे": "razorpay", "यूपीआई": "upi", "स्ट्राइप": "stripe", "पेपाल": "paypal",
    "सीओडी": "cod", "कूपन": "coupons", "कूपन्स": "coupons", "विशलिस्ट": "wishlist", "इनवॉइस": "invoice",
    "रिस्पॉन्सिव": "responsive", "रिस्पांसिव": "responsive", "डार्क": "dark", "मोड": "mode",
    "एसईओ": "seo", "एनालिटिक्स": "analytics", "गूगल": "google", "इंस्टाग्राम": "instagram",
    "न्यूज़लेटर": "newsletter", "न्यूजलेटर": "newsletter", "अपलोड": "upload",
    # Budget & numbers
    "बजट": "budget", "बज़ट": "budget", "खर्च": "budget", "खर्चा": "budget", "कीमत": "budget",
    "पैसा": "budget", "पैसे": "budget",
    "रुपये": "rupees", "रुपए": "rupees", "रुपया": "rupees", "रुपयों": "rupees", "रुपय": "rupees",
    "हजार": "hazar", "हज़ार": "hazar", "हजारों": "hazar", "हज़ारों": "hazar",
    "लाख": "lakh", "करोड़": "crore", "डेढ़": "1.5", "ढाई": "2.5",
    "एक": "ek", "दो": "2", "तीन": "3", "चार": "4", "पांच": "5", "पाँच": "5",
    "छह": "6", "छः": "6", "सात": "7", "आठ": "8", "नौ": "9", "दस": "10",
    "ग्यारह": "11", "बारह": "12", "तेरह": "13", "चौदह": "14", "पंद्रह": "15",
    "सोलह": "16", "सत्रह": "17", "अठारह": "18", "उन्नीस": "19", "बीस": "20",
    "इक्कीस": "21", "बाईस": "22", "तेईस": "23", "चौबीस": "24", "पच्चीस": "25",
    "छब्बीस": "26", "सत्ताईस": "27", "अट्ठाईस": "28", "उनतीस": "29", "तीस": "30",
    "इकतीस": "31", "बत्तीस": "32", "तैंतीस": "33", "चौंतीस": "34", "पैंतीस": "35",
    "छत्तीस": "36", "सैंतीस": "37", "अड़तीस": "38", "उनतालीस": "39", "चालीस": "40",
    "इकतालीस": "41", "बयालीस": "42", "तैंतालीस": "43", "चवालीस": "44", "पैंतालीस": "45",
    "छियालीस": "46", "सैंतालीस": "47", "अड़तालीस": "48", "उनचास": "49", "पचास": "50",
    "इक्यावन": "51", "बावन": "52", "तिरपन": "53", "चौवन": "54", "पचपन": "55",
    "छप्पन": "56", "सत्तावन": "57", "अट्ठावन": "58", "उनसठ": "59", "साठ": "60",
    "इकसठ": "61", "बासठ": "62", "तिरसठ": "63", "चौंसठ": "64", "पैंसठ": "65",
    "छियासठ": "66", "सरसठ": "67", "अड़सठ": "68", "उनहत्तर": "69", "सत्तर": "70",
    "इकहत्तर": "71", "बहत्तर": "72", "तिहत्तर": "73", "चौहत्तर": "74", "पचहत्तर": "75",
    "छिहत्तर": "76", "सतहत्तर": "77", "अठहत्तर": "78", "उनासी": "79", "अस्सी": "80",
    "इक्यासी": "81", "बयासी": "82", "तिरासी": "83", "चौरासी": "84", "पचासी": "85",
    "छियासी": "86", "सतासी": "87", "अठासी": "88", "नवासी": "89", "नब्बे": "90",
    "इक्यानवे": "91", "बानवे": "92", "तिरानवे": "93", "चौरानवे": "94", "पचानवे": "95",
    "छियानवे": "96", "सत्तानवे": "97", "अट्ठानवे": "98", "निन्यानवे": "99", "सौ": "100",
    "सस्ता": "sasta", "कम": "kam", "अफोर्डेबल": "affordable", "अफ़ोर्डेबल": "affordable", "रीज़नेबल": "reasonable",
    # Dates & deadlines
    "डेडलाइन": "deadline", "टाइमलाइन": "timeline", "लॉन्च": "launch", "जल्दी": "jaldi",
    "फटाफट": "jaldi", "तुरंत": "urgent", "अर्जेंट": "urgent", "अगले": "agle", "अगला": "agle", "इस": "is",
    "कल": "tomorrow", "परसों": "parso", "हफ्ते": "hafte", "हफ़्ते": "hafte", "हफ्ता": "hafte", "हफ़्ता": "hafte",
    "सप्ताह": "hafte", "महीने": "mahine", "महीना": "mahine", "दिन": "din", "दिनों": "din", "साल": "saal", "अंदर": "andar",
    "जनवरी": "january", "फरवरी": "february", "मार्च": "march", "अप्रैल": "april",
    "मई": "may", "जून": "june", "जुलाई": "july", "अगस्त": "august",
    "सितंबर": "september", "अक्टूबर": "october", "नवंबर": "november", "दिसंबर": "december",
    # Design, content, hosting, revisions, approval
    "डिज़ाइन": "design", "डिजाइन": "design", "मॉडर्न": "modern", "सिंपल": "simple",
    "साफ": "clean", "क्लीन": "clean", "प्रोफेशनल": "professional", "अच्छा": "acha", "अच्छी": "acha", "अच्छे": "ache",
    "थीम": "theme", "लेआउट": "layout", "प्रीमियम": "premium",
    "फोटो": "photos", "फ़ोटो": "photos", "फोटोज": "photos", "फ़ोटोज़": "photos",
    "तस्वीरें": "photos", "तस्वीर": "photos", "इमेज": "images", "इमेजेस": "images",
    "वीडियो": "videos", "वीडियोज": "videos", "कंटेंट": "content", "लोगो": "logo", "टेक्स्ट": "text",
    "डोमेन": "domain", "होस्टिंग": "hosting", "सर्वर": "server", "गोडैडी": "godaddy", "होस्टिंगर": "hostinger",
    "रिवीजन": "revisions", "रिविजन": "revisions", "रिवीजन्स": "revisions", "रिविजन्स": "revisions",
    "बदलाव": "revisions", "चेंज": "changes", "चेंजेस": "changes", "राउंड": "rounds", "राउंड्स": "rounds",
    "अप्रूवल": "approval", "अप्रूव": "approve", "फाइनल": "final", "ओनर": "owner",
    # Common business / domain English loanwords spoken in Hinglish
    "योगा": "yoga", "स्टूडियो": "studio", "बिजनेस": "business", "कंपनी": "company", "कम्पनी": "company",
    "स्टार्टअप": "startup", "कस्टमर": "customer", "कस्टमर्स": "customers", "क्लाइंट": "client", "क्लाइंट्स": "clients",
    "यूजर": "user", "यूजर्स": "users", "मेंबर": "member", "मेंबर्स": "members", "स्टूडेंट": "student", "स्टूडेंट्स": "students",
    "रेस्टोरेंट": "restaurant", "कैफे": "cafe", "बेकरी": "bakery", "क्लिनिक": "clinic", "क्लीनिक": "clinic",
    "हॉस्पिटल": "hospital", "होटल": "hotel", "सलून": "salon", "सैलून": "salon", "जिम": "gym", "फिटनेस": "fitness",
    "कोचिंग": "coaching", "स्कूल": "school", "कॉलेज": "college", "बुटीक": "boutique", "फैशन": "fashion",
    "ज्वेलरी": "jewellery", "फर्नीचर": "furniture", "फोटोग्राफी": "photography", "एजेंसी": "agency",
    "प्रॉपर्टी": "property", "इंश्योरेंस": "insurance", "सॉफ्टवेयर": "software", "सिस्टम": "system",
    "प्लेटफॉर्म": "platform", "प्लेटफ़ॉर्म": "platform", "पोर्टल": "portal", "फीचर": "feature", "फीचर्स": "features",
    "प्रोफाइल": "profile", "प्रोफ़ाइल": "profile", "डिटेल": "detail", "डिटेल्स": "details", "मैसेज": "message",
    "सपोर्ट": "support", "हेल्प": "help", "डिस्काउंट": "discount", "ऑफर": "offer", "ऑफ़र": "offer",
    "कैटलॉग": "catalog", "प्राइवेसी": "privacy", "सिक्योरिटी": "security", "डेमो": "demo", "मीटिंग": "meeting",
    "कॉल": "call", "आइडिया": "idea", "कोटेशन": "quotation", "एस्टिमेट": "estimate", "प्रपोजल": "proposal",
    "बिलिंग": "billing", "जीएसटी": "gst", "टैक्स": "tax", "एड्रेस": "address", "पासवर्ड": "password",
    "लॉगआउट": "logout", "डाउनलोड": "download", "अपडेट": "update", "क्रिएट": "create", "एडिट": "edit",
    "डिलीट": "delete", "मैनेज": "manage", "मैनेजमेंट": "management", "इंटीग्रेट": "integrate", "इंटीग्रेशन": "integration",
    "कस्टम": "custom", "कस्टमाइज": "customize", "बेसिक": "basic", "एडवांस्ड": "advanced", "स्टैंडर्ड": "standard",
    "फ्री": "free", "फास्ट": "fast", "फ़ास्ट": "fast", "यूनिक": "unique", "बटन": "button",
    "हेडर": "header", "फुटर": "footer", "बैनर": "banner", "स्लाइडर": "slider", "लिस्ट": "list",
    "लिस्टिंग": "listing", "लिस्टिंग्स": "listings", "सेक्शन": "section", "सेक्शन्स": "sections",
    "रिपोर्ट": "report", "रिपोर्ट्स": "reports", "फीडबैक": "feedback", "ऑडियो": "audio", "कमेंट": "comment",
    "कमेंट्स": "comments", "शेयर": "share", "सेव": "save", "नंबर": "number", "ब्रांड": "brand",
    "कलर": "color", "कलर्स": "colors", "फॉन्ट": "font", "फ़ॉन्ट": "font", "वायरफ्रेम": "wireframe", "मॉकअप": "mockup",
    # Hedges, negations, pronouns, verbs & connectors (kept in natural Hinglish)
    "चाहिए": "chahiye", "चाहिये": "chahiye", "बनानी": "banwani", "बनवानी": "banwani", "बनवाना": "banwani",
    "बनाना": "banana", "बनाओ": "banao", "बनाएं": "banayen", "बनाएंगे": "banayenge", "बनाऊंगा": "banaunga",
    "चाहते": "chahte", "चाहता": "chahta", "चाहती": "chahti",
    "कर": "kar", "करना": "karna", "करनी": "karni", "करने": "karne", "करें": "karen", "करेंगे": "karenge", "करूंगा": "karunga",
    "सकता": "sakta", "सकती": "sakti", "सकते": "sakte", "सकें": "saken",
    "रखना": "rakhna", "रखो": "rakho", "रखें": "rakhen", "लगेगा": "lagega", "मिलेगा": "milega",
    "महंगा": "mehnga", "महंगी": "mehngi", "बढ़िया": "badhiya", "आसान": "aasaan", "तैयार": "taiyar",
    "जरूरी": "zaroori", "ज़रूरी": "zaroori", "जरूरत": "zaroorat", "ज़रूरत": "zaroorat",
    "शायद": "shayad", "लगभग": "lagbhag", "करीब": "kareeb", "क़रीब": "kareeb",
    "आसपास": "aas paas", "आस-पास": "aas paas",
    "वगैरह": "etc", "वगैरा": "etc", "इत्यादि": "etc", "आदि": "etc",
    "नहीं": "nahi", "नही": "nahi", "ना": "nahi", "बिना": "without", "मत": "mat",
    "छोड़": "chhod", "हटा": "hata", "रहने": "rehne", "बता": "bata", "बताना": "batana", "बताओ": "batao",
    "भेज": "bhej", "भेजना": "bhejna", "भेजो": "bhejo", "भेजेंगे": "bhejenge", "डिस्कस": "discuss",
    "और": "aur", "या": "ya", "भी": "bhi", "तो": "toh", "अगर": "agar", "लेकिन": "lekin", "मगर": "magar", "ताकि": "taaki",
    "बाद": "baad", "में": "mein", "से": "se", "का": "ka", "की": "ki", "के": "ke", "को": "ko", "पे": "pe",
    "लिए": "liye", "साथ": "saath", "है": "hai", "हैं": "hain", "हो": "ho", "पर": "par", "कि": "ki",
    "मैं": "main", "हम": "hum", "हमें": "humein", "मुझे": "mujhe", "मेरा": "mera", "मेरी": "meri", "मेरे": "mere",
    "हमारा": "humara", "हमारी": "humari", "हमारे": "humare", "अपना": "apna", "अपनी": "apni", "अपने": "apne",
    "आप": "aap", "आपका": "aapka", "आपकी": "aapki", "आपके": "aapke",
    "अभी": "abhi", "दे": "de", "देना": "dena", "देंगे": "denge", "दूंगा": "dunga", "दूंगी": "dungi",
    "पास": "paas", "दोनों": "dono", "कुछ": "kuch", "सब": "sab", "बहुत": "bahut", "थोड़ा": "thoda", "ज्यादा": "zyada", "ज़्यादा": "zyada",
    "क्या": "kya", "कब": "kab", "कैसे": "kaise", "क्यों": "kyon", "क्योंकि": "kyonki", "सिर्फ": "sirf", "सिर्फ़": "sirf",
    "सोच": "soch", "रहे": "rahe", "रहा": "raha", "रही": "rahi", "हूं": "hoon", "हूँ": "hoon", "देखते": "dekhte",
    "भाई": "bhai", "यार": "yaar", "ये": "ye", "वो": "wo", "इसकी": "iski", "इसमें": "isme", "उसमें": "usme",
    "नया": "naya", "नई": "nai", "नए": "naye", "वाला": "wala", "वाली": "wali", "वाले": "wale",
    "जैसा": "jaisa", "जैसी": "jaisi", "शुरू": "shuru", "तारीख": "tareekh", "फेसबुक": "facebook",
    "प्राइस": "price", "कॉस्ट": "cost", "होगा": "hoga", "होगी": "hogi", "जाएगा": "jayega", "जाएगी": "jayegi",
    "करके": "karke", "करवा": "karwa", "करवानी": "karwani", "लगाना": "lagana", "डालना": "daalna",
    "चाहूंगा": "chahunga", "चाहूंगी": "chahungi",
    # English function words transcribed phonetically in Devanagari by Chrome hi-IN
    "आई": "I", "आइ": "I", "वी": "we", "यू": "you", "ए": "a", "एन": "an", "द": "the",
    "नीड": "need", "वांट": "want", "वॉन्ट": "want", "वुड": "would", "लाइक": "like", "हैव": "have",
    "फॉर": "for", "फ़ॉर": "for", "विद": "with", "अबाउट": "about", "एंड": "and", "इन": "in", "ऑन": "on",
    "माई": "my", "माय": "my", "अवर": "our", "योर": "your", "दिस": "this", "दैट": "that",
    "इज़": "is", "इज": "is", "आर": "are", "कैन": "can", "विल": "will", "बिल्ड": "build", "मेक": "make",
    "क्रिएट": "create", "डॉलर": "dollar", "डॉलर्स": "dollars", "प्लीज": "please", "प्लीज़": "please",
    "हैलो": "hello", "हाय": "hi", "थैंक्स": "thanks", "ग्रे": "gray", "कलर": "color",
}

# When "दो" follows these Hindi verbs ("हटा दो", "छोड़ दो", "बता दो"), it is the auxiliary verb "do", not the number 2.
_DO_VERB_PREV = {"हटा", "छोड़", "रहने", "बता", "भेज", "कर", "बना", "लगा", "डाल", "जोड़", "रख", "ले", "दे"}

# Phonetic Devanagari fallback for words outside _VOCAB
_VOWELS = {"अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo", "ऋ": "ri",
           "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऑ": "o"}
_MATRAS = {"ा": "a", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo", "ृ": "ri",
           "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ॉ": "o", "ं": "n", "ँ": "n", "ः": "h", "्": ""}
_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "ng",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "ny",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
    "ष": "sh", "स": "s", "ह": "h", "ड़": "d", "ढ़": "dh",
    "क़": "q", "ख़": "kh", "ग़": "g", "ज़": "z", "फ़": "f",
}
_DEV_TOKEN_RE = re.compile(r"[\u0900-\u0963\u0966-\u097f]+(?:[\u093c\u094d-\u094f-][\u0900-\u0963\u0966-\u097f]+)*|।")


def has_devanagari(text: str) -> bool:
    return bool(_DEVANAGARI_RE.search(text))


_VOWEL_MATRAS = {"ा", "ि", "ी", "ु", "ू", "ृ", "े", "ै", "ो", "ौ", "ॉ"}
_LABIALS = {"प", "फ", "ब", "भ", "म", "फ़"}


def _next_has_vowel(word: str, idx: int) -> bool:
    """True when the consonant starting at ``idx`` is followed by a vowel matra (Ohala schwa-deletion check)."""
    if idx >= len(word):
        return False
    if word[idx:idx + 2] in _CONSONANTS:
        j = idx + 2
    elif word[idx] in _CONSONANTS:
        j = idx + 1
    else:
        return False
    return j < len(word) and word[j] in _VOWEL_MATRAS


def _translit_word(word: str) -> str:
    if word in _VOCAB:
        return _VOCAB[word]
    if word in _MATRAS or word == "़":
        return ""
    out: list[str] = []
    i = 0
    had_vowel = False
    after_cluster = False
    while i < len(word):
        ch = word[i]
        pair = word[i:i + 2]
        if word[i:i + 3] == "ज्ञ":
            cons = "gy"
            i += 3
        elif pair in _CONSONANTS:
            cons = _CONSONANTS[pair]
            i += 2
        elif ch in _CONSONANTS:
            cons = _CONSONANTS[ch]
            i += 1
        elif ch in _VOWELS:
            out.append(_VOWELS[ch])
            had_vowel = True
            after_cluster = False
            i += 1
            continue
        elif ch in _MATRAS:
            if ch in ("ं", "ँ"):
                nxt_c = word[i + 1] if i + 1 < len(word) else ""
                out.append("m" if nxt_c in _LABIALS else "n")
                after_cluster = True
            else:
                out.append(_MATRAS[ch])
                after_cluster = False
            i += 1
            continue
        elif ch in _VOCAB:
            out.append(_VOCAB[ch])
            had_vowel = True
            after_cluster = False
            i += 1
            continue
        else:
            out.append(ch if ch.isascii() else "")
            after_cluster = False
            i += 1
            continue

        out.append(cons)
        nxt = word[i] if i < len(word) else ""
        if nxt == "्":
            after_cluster = True
            i += 1
        elif nxt in _VOWEL_MATRAS:
            out.append(_MATRAS[nxt])
            had_vowel = True
            after_cluster = False
            i += 1
        elif nxt in ("ं", "ँ", "ः"):
            out.append("a")
            had_vowel = True
            after_cluster = False
        elif nxt == "अ":
            had_vowel = True
            after_cluster = False
        elif nxt and i < len(word):
            if had_vowel and not after_cluster and _next_has_vowel(word, i):
                after_cluster = False
            else:
                out.append("a")
                had_vowel = True
                after_cluster = False
    return "".join(out) or word


def to_latin_with_map(text: str) -> tuple[str, list[tuple[int, int]]]:
    """Return (romanized_text, char_spans) where each char j in romanized_text traces to (a, b) in text."""
    if not has_devanagari(text):
        return text, [(i, i + 1) for i in range(len(text))]

    out: list[str] = []
    spans: list[tuple[int, int]] = []
    pos = 0
    prev_tok = ""
    for m in _DEV_TOKEN_RE.finditer(text):
        a, b = m.start(), m.end()
        if a > pos:
            for k in range(pos, a):
                out.append(text[k])
                spans.append((k, k + 1))
        tok = m.group(0)
        if tok == "।":
            rep = "."
        elif tok == "दो" and prev_tok in _DO_VERB_PREV:
            rep = "do"
        else:
            rep = _translit_word(tok)
        if not rep:
            rep = " "
        for ch in rep:
            out.append(ch)
            spans.append((a, b))
        prev_tok = tok
        pos = b
    if pos < len(text):
        for k in range(pos, len(text)):
            out.append(text[k])
            spans.append((k, k + 1))
    return "".join(out), spans


def romanize_voice(text: str) -> str:
    """Convert any Devanagari in a voice-note transcript into clean Romanized Hinglish."""
    if not text or not has_devanagari(text):
        return text
    latin, _ = to_latin_with_map(text)
    return re.sub(r"\s{2,}", " ", latin).strip()


_HINGLISH_HINT_RE = re.compile(
    r"\b(?:mujhe|muje|mujay|humein|humara|hamara|mera|meri|apna|apne|apni|chahiye|chahie|chaiye|chaya|chahte|"
    r"banwani|banwana|banani|banana|karwana|karna|karo|karenge|karunga|hai|hain|hoon|aur|bhi|ya|"
    r"hazar|hazaar|hajar|hajaar|rupaye|rupay|shayad|nahi|mat|agle|hafte|mahine|din|kal|parso|"
    r"jaldi|sasta|accha|acha|thik|theek|bilkul|abhi|baad|dekh|batao|bhej|kuch|thoda|"
    r"zyada|kitna|kitne|bhai|yaar|wala|wale|wali|liye|saath|aas\s+paas|lagbhag|kareeb|humko|apko|aapko)\b",
    re.I,
)
_EN_GRAMMAR_RE = re.compile(
    r"\b(?:i|we|you|they|my|our|your|this|that|with|for|from|need|want|would|like|build|make|create|have|has|will|can|the|a|an|is|are|please)\b",
    re.I,
)
_EN_US_HINT_RE = re.compile(
    r"\$\s*\d|\busd\b|\bdollars?\b|\b(?:color|colors|customize|customized|favorite|catalog|center|program|canceled|gray)\b",
    re.I,
)
_EN_IN_HINT_RE = re.compile(
    r"₹|\b(?:rs\.?|inr|rupees|lakh|lakhs|crore|crores|kindly|revert|prepone|pincode|upi|razorpay|paytm|gst)\b",
    re.I,
)


def detect_voice_mode(text: str, *, raw_hint: str | None = None) -> tuple[str, str]:
    """Infer whether dictated/transcribed speech is Hinglish, English (IN), or English (US)."""
    if _HINGLISH_HINT_RE.search(text):
        return "hinglish", "Hinglish (Hi + En)"
    en_hits = len(_EN_GRAMMAR_RE.findall(text))
    if _EN_US_HINT_RE.search(text) and not _EN_IN_HINT_RE.search(text):
        return "en-US", "English (US)"
    if _EN_IN_HINT_RE.search(text) or en_hits >= 2:
        return "en-IN", "English (IN)"
    if (raw_hint and has_devanagari(raw_hint)) or has_devanagari(text):
        return "hinglish", "Hinglish (Hi + En)"
    return "en-IN", "English (IN)"
