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
    "वेबसाइट": "website", "वेबसाईट": "website", "साइट": "site", "साईट": "site",
    "ऐप": "app", "एप": "app", "एप्लीकेशन": "application", "ऐप्लीकेशन": "application",
    "मोबाइल": "mobile", "एंड्रॉयड": "android", "आईओएस": "ios", "डैशबोर्ड": "dashboard",
    "ई-कॉमर्स": "ecommerce", "ईकॉमर्स": "ecommerce", "पोर्टफोलियो": "portfolio",
    "स्टोर": "store", "ऑनलाइन": "online", "शॉप": "shop", "दुकान": "shop",
    "वर्डप्रेस": "wordpress", "शॉपिफाई": "shopify", "रिएक्ट": "react",
    "फ्लटर": "flutter", "पीएचपी": "php", "पायथन": "python", "डेटाबेस": "database",
    # Pages & sections
    "पेज": "pages", "पेजेस": "pages", "पन्ने": "pages", "स्क्रीन": "screens",
    "स्क्रीन्स": "screens", "होम": "home", "होमपेज": "homepage", "अबाउट": "about",
    "कॉन्टैक्ट": "contact", "संपर्क": "contact", "गैलरी": "gallery", "मेनू": "menu",
    "मेन्यू": "menu", "सर्विसेज": "services", "प्रोडक्ट्स": "products", "प्रोडक्ट": "product",
    "प्राइसिंग": "pricing", "टीम": "team", "ब्लॉग": "blog", "इवेंट्स": "events",
    # Features
    "बुकिंग": "booking", "अपोइंटमेंट": "appointment", "पेमेंट": "payment", "पेमेंट्स": "payments",
    "गेटवे": "gateway", "चेकआउट": "checkout", "कार्ट": "cart", "लॉगिन": "login",
    "लॉग-इन": "login", "साइनअप": "signup", "रजिस्ट्रेशन": "registration", "अकाउंट": "account",
    "फॉर्म": "form", "फॉर्म्स": "forms", "एडमिन": "admin", "पैनल": "panel",
    "चैट": "chat", "चैटबॉट": "chatbot", "व्हाट्सएप": "whatsapp", "व्हाट्सऐप": "whatsapp",
    "ईमेल": "email", "सर्च": "search", "फिल्टर": "filters", "रिव्यू": "reviews",
    "मैप": "map", "मैप्स": "maps", "नोटिफिकेशन": "notifications", "सब्सक्रिप्शन": "subscriptions",
    "इन्वेंटरी": "inventory", "रेजरपे": "razorpay", "यूपीआई": "upi", "स्ट्राइप": "stripe",
    "रिस्पॉन्सिव": "responsive", "एसईओ": "seo", "गूगल": "google", "न्यूज़लेटर": "newsletter",
    # Budget & numbers
    "बजट": "budget", "खर्च": "budget", "खर्चा": "budget", "कीमत": "budget",
    "पैसा": "budget", "पैसे": "budget", "रुपये": "rupees", "रुपए": "rupees", "रुपया": "rupees",
    "हजार": "hazar", "हज़ार": "hazar", "लाख": "lakh", "करोड़": "crore",
    "एक": "1", "दो": "2", "तीन": "3", "चार": "4", "पांच": "5", "पाँच": "5",
    "छह": "6", "छः": "6", "सात": "7", "आठ": "8", "नौ": "9", "दस": "10",
    "पंद्रह": "15", "बीस": "20", "पच्चीस": "25", "तीस": "30", "चालीस": "40",
    "पचास": "50", "साठ": "60", "सत्तर": "70", "अस्सी": "80", "नब्बे": "90", "सौ": "100",
    "सस्ता": "sasta", "कम": "low", "अफोर्डेबल": "affordable",
    # Dates & deadlines
    "डेडलाइन": "deadline", "टाइमलाइन": "timeline", "लॉन्च": "launch", "जल्दी": "jaldi",
    "फटाफट": "jaldi", "तुरंत": "urgent", "अगले": "agle", "अगला": "agle", "इस": "is",
    "कल": "tomorrow", "हफ्ते": "hafte", "हफ्ता": "hafte", "सप्ताह": "hafte",
    "महीने": "mahine", "महीना": "mahine", "दिन": "din", "साल": "saal", "अंदर": "andar",
    "जनवरी": "january", "फरवरी": "february", "मार्च": "march", "अप्रैल": "april",
    "मई": "may", "जून": "june", "जुलाई": "july", "अगस्त": "august",
    "सितंबर": "september", "अक्टूबर": "october", "नवंबर": "november", "दिसंबर": "december",
    # Design, content, hosting, revisions, approval
    "डिज़ाइन": "design", "डिजाइन": "design", "मॉडर्न": "modern", "सिंपल": "simple",
    "साफ": "clean", "क्लीन": "clean", "प्रोफेशनल": "professional", "अच्छा": "acha",
    "फोटो": "photos", "फोटोज": "photos", "तस्वीरें": "photos", "इमेज": "images",
    "वीडियो": "videos", "कंटेंट": "content", "लोगो": "logo", "टेक्स्ट": "text",
    "डोमेन": "domain", "होस्टिंग": "hosting", "सर्वर": "server",
    "रिवीजन": "revisions", "रिवीजन्स": "revisions", "बदलाव": "revisions", "चेंजेस": "changes",
    "अप्रूवल": "approval", "फाइनल": "final", "ओनर": "owner",
    # Hedges, negations & connectors
    "चाहिए": "chahiye", "बनानी": "banwani", "बनवानी": "banwani", "बनवाना": "banwani",
    "शायद": "shayad", "लगभग": "around", "करीब": "around", "आसपास": "around",
    "नहीं": "nahi", "ना": "nahi", "बिना": "without", "मत": "mat", "छोड़": "skip",
    "हटा": "skip", "और": "aur", "या": "ya", "भी": "bhi", "तो": "toh", "अगर": "agar",
    "बाद": "baad", "में": "mein", "से": "se", "का": "ka", "की": "ki", "के": "ke",
    "लिए": "liye", "है": "hai", "हैं": "hai", "हो": "ho", "पर": "par",
    "हम": "we", "हमें": "we", "मुझे": "i", "मेरा": "my", "हमारा": "our", "हमारी": "our",
    "आप": "you", "अभी": "right now", "दे": "give", "देंगे": "will provide", "पास": "have",
    "सोच": "soch", "रहे": "rahe", "रहा": "raha", "रही": "rahi", "देखते": "dekhte",
}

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


def _translit_word(word: str) -> str:
    if word in _VOCAB:
        return _VOCAB[word]
    if word in _MATRAS or word == "़":
        return ""
    out: list[str] = []
    i = 0
    while i < len(word):
        ch = word[i]
        pair = word[i:i + 2]
        if pair in _CONSONANTS:
            cons = _CONSONANTS[pair]
            i += 2
        elif ch in _CONSONANTS:
            cons = _CONSONANTS[ch]
            i += 1
        elif ch in _VOWELS:
            out.append(_VOWELS[ch])
            i += 1
            continue
        elif ch in _MATRAS:
            out.append(_MATRAS[ch])
            i += 1
            continue
        elif ch in _VOCAB:
            out.append(_VOCAB[ch])
            i += 1
            continue
        else:
            out.append(ch if ch.isascii() else "")
            i += 1
            continue

        out.append(cons)
        nxt = word[i] if i < len(word) else ""
        if nxt == "्":
            i += 1
        elif nxt in _MATRAS:
            out.append(_MATRAS[nxt])
            i += 1
        elif nxt and nxt not in ("ं", "ँ", "ः") and i < len(word):
            out.append("a")
    return "".join(out) or word


def to_latin_with_map(text: str) -> tuple[str, list[tuple[int, int]]]:
    """Return (romanized_text, char_spans) where each char j in romanized_text traces to (a, b) in text."""
    if not has_devanagari(text):
        return text, [(i, i + 1) for i in range(len(text))]

    out: list[str] = []
    spans: list[tuple[int, int]] = []
    pos = 0
    for m in _DEV_TOKEN_RE.finditer(text):
        a, b = m.start(), m.end()
        if a > pos:
            for k in range(pos, a):
                out.append(text[k])
                spans.append((k, k + 1))
        tok = m.group(0)
        rep = "." if tok == "।" else _translit_word(tok)
        if not rep:
            rep = " "
        for ch in rep:
            out.append(ch)
            spans.append((a, b))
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
