"""Slots, hedges, vague terms and patterns. Grow this file as the golden set grows."""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Slot:
    key: str
    label: str
    priority: int  # 1 = blocks work most
    question: str  # asked when the slot is Missing
    unclear_question: str  # asked when only Unclear evidence exists; {quote} is filled in


SLOTS: list[Slot] = [
    Slot("project_type", "Project type", 1,
         "What exactly are we building: a website, web app, mobile app or online store?",
         'What exactly are we building? You mentioned "{quote}".'),
    Slot("pages", "Pages / screens", 1,
         "Which pages are needed, and how many?",
         'Which pages exactly are needed? You mentioned "{quote}".'),
    Slot("features", "Features", 1,
         "Which features must work at launch (contact form, login, payments, booking)?",
         'Do you need this at launch, or later? You said "{quote}".'),
    Slot("approval", "Definition of done / approver", 2,
         'Who approves the final version, and what counts as "done"?',
         'Who gives final approval, and what counts as "done"? You mentioned "{quote}".'),
    Slot("deadline", "Deadline", 2,
         "What is the exact launch date? Is there a fixed event it must be ready for?",
         'What is the exact date you need it live by? You mentioned "{quote}".'),
    Slot("content", "Content & assets", 3,
         "Who provides the text, images and logo, and by when?",
         'Who will provide the text, images and logo? You mentioned "{quote}".'),
    Slot("budget", "Budget", 3,
         "What is the budget range?",
         'What is the budget range in numbers? You mentioned "{quote}".'),
    Slot("platform", "Platform / tech", 4,
         "Is there a required platform (WordPress, Shopify, custom code)?",
         'Which platform should we use? You mentioned "{quote}".'),
    Slot("design", "Design direction", 4,
         "Can you share 2-3 reference sites you like and your brand colours?",
         'Can you share 2-3 websites you like? You mentioned "{quote}".'),
    Slot("hosting", "Hosting & domain", 5,
         "Do you already have a domain and hosting? Who manages them?",
         'Who owns and manages the domain and hosting? You mentioned "{quote}".'),
    Slot("revisions", "Revisions", 5,
         "How many revision rounds are included?",
         'How many revision rounds are included? You mentioned "{quote}".'),
]
SLOT_BY_KEY = {s.key: s for s in SLOTS}


def rx(*alts: str) -> re.Pattern[str]:
    """Word-bounded, case-insensitive alternation, longest alternatives first."""
    alts_sorted = sorted(alts, key=len, reverse=True)
    return re.compile(r"(?<![\w-])(?:" + "|".join(alts_sorted) + r")(?![\w])", re.I)


# --- Hedges: anything in the same sub-clause becomes Unclear ------------------
HEDGES = rx(
    "maybe", "may be", "might", "possibly", "perhaps", "if possible", "would be nice",
    "nice to have", "nice-to-have", "ideally", "not sure", "unsure", "something like",
    "or so", "probably", "kind of", "sort of", "i think", "i guess", "hopefully",
    "optional", "optionally", "if budget allows", "depending on", "tbd", "tba",
    "roughly", "approx", "approximately", r"around(?=\s*(?:[$₹€£]|rs|\d))",
    r"about(?=\s*(?:[$₹€£]|rs\b|\d))", "-ish", "or something", "we'll see",
    "not decided", "undecided", "if we can", "shayad", "lagbhag", "kareeb",
    # Hinglish hedges: "soch raha hoon" (I'm thinking of), "agar possible ho" (if possible), "dekhte hain" (we'll see)
    r"soch\s+rah[aei]", "socha hai", "sochenge", "soch lenge", "agar possible", "agar ho sake", "ho sake to",
    "ho sake toh", "dekhte hain", "dekh lenge", "pata nahi", "future mein", "future me", "baad mein", "baad me",
    "zaroorat pade to", "aas paas", "aas-paas", "ke around",
)
# hedges that typically trail the thing they hedge: "a blog, if possible"
TRAILING_HEDGES = re.compile(
    r"^\s*(?:if possible|ideally|would be nice|nice to have|or so|if budget allows|"
    r"or something|maybe|probably|optional(?:ly)?|hopefully|not sure|shayad|baad me(?:in)?)\b", re.I)

NEGATION_BEFORE = rx(
    "no", "not", "without", "don't", "dont", "do not", "doesn't", "does not", "won't",
    "no need for", "skip", "exclude", "excluding", "except", "never", "nahi", "mat", "bina",
)
NEGATION_AFTER = rx(
    "not needed", "not required", "isn't needed", "is not needed", "not necessary",
    "unnecessary", "not a priority right now", "not needed right now", "nahi chahiye",
    "nahi banana", "rehne do", "hata do", "chhod do", "mat daalna", "mat rakhna", "zaroorat nahi",
)

# --- Vague terms -----------------------------------------------------------------
@dataclass(frozen=True)
class VagueGroup:
    slot: str
    why: str
    suggestion: str
    pattern: re.Pattern[str]


VAGUE: list[VagueGroup] = [
    VagueGroup("design", "Style word with no reference", "Ask for 2-3 reference sites and brand colours",
               rx("modern", "clean", "sleek", "minimal", "minimalist", "professional", "premium",
                  "elegant", "beautiful", "attractive", "stylish", "trendy", "eye-catching", "classy",
                  "nice looking", "nice-looking", "cool", "fresh", "polished", "luxury", "luxurious",
                  "aesthetic", "fancy", "acha sa", "accha sa")),
    VagueGroup("design", "Usability word with no defined flows", "Ask which tasks users must complete",
               rx("simple", "user-friendly", "user friendly", "easy to use", "intuitive", "seamless")),
    VagueGroup("features", "Quality word with no measurable target", "Ask for a concrete target (e.g. load time, users)",
               rx("fast", "scalable", "robust", "secure", "high performance", "world-class")),
    VagueGroup("deadline", "Timing word with no calendar date", "Ask for an exact launch date",
               rx("quickly", "asap", "a.s.a.p", "as soon as possible", "soon", "urgent", "urgently",
                  "right away", "at the earliest", "immediately", "fast turnaround", "jaldi", "jaldi se",
                  "fatafat", "jitna jaldi")),
    VagueGroup("budget", "Price word with no amount", "Ask for a budget range in numbers",
               rx("affordable", "cheap", "reasonable", "low budget", "low-budget", "tight budget",
                  "budget-friendly", "inexpensive", "not too expensive", "low cost", "low-cost",
                  "sasta", "kam budget", "budget kam")),
    VagueGroup("features", "Open-ended list", "Ask for the complete feature list",
               rx("etc", "and so on", "and more", "stuff like that", "basic features", "all the usual")),
    VagueGroup("pages", "Number of pages not given", "Ask for the exact list of pages",
               rx("a few pages", "few pages", "some pages", "couple of pages", "multiple pages",
                  "several pages", "many pages")),
]

# --- Slot patterns ---------------------------------------------------------------
PROJECT_TYPE = rx(
    "website", "web site", "site", "web app", "web application", "webapp", "mobile app",
    "android app", "ios app", "iphone app", "app", "application", "online store", "online shop",
    "store", "shop", "webshop", "shopify store",
    "e-commerce site", "e-commerce store", "ecommerce site", "ecommerce store", "ecommerce website",
    "e-commerce website", "e-commerce", "ecommerce", "landing page", "portfolio site",
    "portfolio website", "dashboard", "saas", "chatbot", "browser extension", "chrome extension",
    "admin panel", "crm", "pwa",
)

NUMWORD = r"(?:\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|ek)"
PAGE_COUNT = re.compile(rf"\b{NUMWORD}\s*(?:-\s*)?(?:pages?|screens?)\b", re.I)
PAGE_NAMES = (
    "home", "homepage", "about", "about us", "services", "service", "gallery", "contact", "contact us",
    "portfolio", "blog", "faq", "faqs", "pricing", "team", "our team", "testimonials", "shop", "menu",
    "careers", "products", "product", "events", "news", "login", "signup", "checkout", "cart", "profile",
    "settings", "dashboard", "privacy policy", "terms", "schedule", "listing", "individual listing",
    "booking", "registration", "admissions", "course", "courses", "class", "classes",
)
NAMED_PAGE = re.compile(
    r"\b(?:" + "|".join(sorted(map(re.escape, PAGE_NAMES), key=len, reverse=True)) + r")\s+(?:pages?|screens?)\b",
    re.I)
HOMEPAGE = re.compile(r"\b(?:a|the|our|my|one|clean|simple|single)?\s*(?:homepage|home page)\b", re.I)
PAGES_LIST = re.compile(r"\b(?:pages?|screens?|sections?)\s*(?:needed|required|we need|:|-|=|would be|are|include)\s*:?\s*", re.I)

FEATURES = rx(
    "contact form", "enquiry form", "inquiry form", "booking form", "lead form", "form", "forms",
    "login", "log in", "sign up", "signup", "sign-up", "user accounts", "user account", "registration",
    "authentication", "payments", "payment", "payment gateway", "online payments", "checkout", "cart",
    "shopping cart", "booking", "bookings", "appointment booking", "appointments", "reservations",
    "reservation", "table booking", "blog", "newsletter", "email signup", "search", "search bar",
    "live chat", "chat", "chatbot", "whatsapp button", "whatsapp chat", "whatsapp integration",
    "google maps", "map", "admin panel", "admin dashboard", "cms", "multilingual", "multi-language",
    "translations", "reviews", "ratings", "testimonials", "notifications", "push notifications",
    "email notifications", "analytics", "google analytics", "seo", "social media links",
    "instagram feed", "video", "videos", "calendar", "event calendar", "inventory",
    "order tracking", "subscriptions", "subscription", "membership", "dark mode", "filters",
    "booking calendar", "wishlist", "coupons", "invoice", "invoices", "file upload", "uploads", "photo gallery",
    "image gallery", "portfolio grid", "faq section", "pricing table", "otp", "otp login",
    "razorpay", "stripe", "paypal", "upi", "cod", "cash on delivery", "delivery tracking",
    "online order", "online orders", "online ordering", "order online", "orders place", "order place", "place orders",
    "responsive", "mobile friendly", "mobile-friendly",
)

APPROVAL = rx(
    "approve", "approves", "approved", "approval", "sign off", "sign-off", "signs off", "signoff",
    "final say", "decision maker", "decision-maker", "acceptance", "done when", "considered done",
    "definition of done", "complete when", "finished when", "go-live checklist", "uat",
)

MONTHS = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
ABS_DATE = re.compile(
    rf"\b(?:\d{{1,2}}(?:st|nd|rd|th)?\s+(?:of\s+)?{MONTHS}\.?(?:,?\s+\d{{4}})?"
    rf"|{MONTHS}\.?\s+\d{{1,2}}(?:st|nd|rd|th)?(?:,?\s+\d{{4}})?"
    rf"|\d{{4}}-\d{{1,2}}-\d{{1,2}}|\d{{1,2}}[/.]\d{{1,2}}[/.]\d{{2,4}})\b",
    re.I)
WEEKDAY = r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|mon|tue|wed|thu|fri|sat|sun)"
REL_DATE = re.compile(
    rf"\b(?:(?:next|agle|agla)\s+\d+\s+(?:days?|weeks?|months?|din|hafte|mahine)"
    rf"|(?:\d+|ek|do|teen|char)\s+(?:days?|weeks?|months?|din|hafte|mahine)(?:\s+(?:ke\s+andar|mein|me|tak))?"
    rf"|agl[ea]\s+(?:hafte?|mahine|saal)|is\s+(?:hafte?|mahine|weekend)|kal|parso|next\s+(?:week|month|year|{WEEKDAY})|this\s+(?:week|month|weekend|{WEEKDAY})"
    rf"|(?:in|within)\s+(?:a|one|two|three|four|five|six|\d+)\s+(?:days?|weeks?|months?)"
    rf"|end\s+of\s+(?:the\s+)?(?:week|month|year|quarter)|(?:by|before|on)\s+{WEEKDAY}"
    rf"|tomorrow|by\s+(?:early|mid|late)\s+{MONTHS}|(?:early|mid|late)\s+{MONTHS}"
    rf"|before\s+(?:the\s+)?(?:festival|diwali|christmas|holidays|launch|event|season)"
    rf"|(?:in|by)\s+{MONTHS}\b|this\s+year|next\s+quarter)",
    re.I)
TIMING_WORDS = rx("deadline", "launch by", "launch on", "launch date", "launching", "go live", "go-live",
                  "live by", "ready by", "deliver by", "delivered by", "timeline", "needed by", "need it by",
                  "finish by", "done by", "complete by", "completed by")

CURRENCY = r"(?:\$|usd|us\$|₹|rs\.?|inr|€|eur|£|gbp|rupees|rupaye|rupay|dollars|euros|pounds)"
MONEY = re.compile(
    rf"(?:{CURRENCY}\s?\d[\d,]*(?:\.\d+)?\s?(?:k|lakh|lakhs|l|lac|thousand|hazar|hazaar|hajar|cr|crore)?\b"
    rf"|\b\d[\d,]*(?:\.\d+)?\s?(?:k|lakh|lakhs|lac|thousand|hazar|hazaar|hajar|cr|crore)?\s?{CURRENCY}(?![\w])"
    rf"|\b\d[\d,]*(?:\.\d+)?\s?(?:hazar|hazaar|hajar)\b)"
    rf"(?:\s*(?:-|to|–)\s*(?:{CURRENCY}\s?)?\d[\d,]*(?:\.\d+)?\s?(?:k|lakh|lakhs|thousand)?)?",
    re.I)
BUDGET_WORD = rx("budget", "pay", "spend", "fee", "fees", "kharcha")
BARE_AMOUNT = re.compile(r"\b\d[\d,]*(?:\.\d+)?\s?(?:k|lakh|lakhs|lac|thousand|hazar|hazaar|hajar)?\b", re.I)

PLATFORMS = rx(
    "wordpress", "shopify", "wix", "squarespace", "webflow", "framer", "woocommerce", "magento",
    "react", "react.js", "reactjs", "next.js", "nextjs", "vue", "vue.js", "angular", "svelte",
    "django", "flask", "fastapi", "laravel", "php", "node", "node.js", "nodejs", "express",
    "flutter", "react native", "kotlin", "swift", "android", "ios", "custom code", "custom-coded",
    "html", "html/css", "tailwind", "bootstrap", "firebase", "supabase", "mongodb", "mysql",
    "postgres", "postgresql", "ruby on rails", "rails", ".net", "java", "python",
)

DESIGN_CONCRETE = re.compile(
    r"(?:https?://\S+|www\.\S+|\b[\w-]+\.(?:com|in|io|co|org|net|app|dev)\b"
    r"|#[0-9a-f]{6}\b|#[0-9a-f]{3}\b"
    r"|\b(?:red|blue|green|black|white|yellow|orange|purple|pink|grey|gray|navy|gold|golden|teal|maroon|beige|brown|cream)\b"
    r"|\bfigma\b|\bmock-?ups?\b|\bwireframes?\b|\bstyle guide\b|\bbrand guidelines\b|\bbrand kit\b"
    r"|\bbrand colou?rs?\b|\bcolou?r (?:scheme|palette)\b|\bfonts?\b|\btypography\b"
    r"|\bsimilar to\b|\binspired by\b|\breference sites?\b"
    r"|(?-i:(?i:\b(?:looks?|feel|style|design|just|similar)\s+like)\s+(?:the\s+)?[A-Z][\w.&'-]+))",
    re.I)
DESIGN_WORDS = rx("design", "look", "looks", "theme", "style", "layout", "ui", "ux", "vibe", "feel")

CONTENT_NOUN = re.compile(
    r"\b(?:content|copy|copywriting|text(?!\s+(?:me|us|him|her|them))|texts|wording|images?|photos?|photographs?|pictures?|logos?|"
    r"assets|product descriptions|descriptions|videos?|brochure|menu card|product photos)\b"
    r"(?!\s+(?:gallery|galleries|form|page|upload|slider|grid))",
    re.I)
CONTENT_OWNER = re.compile(
    r"\b(?:we|i|our team|my team|client|they|he|she|(?:my|our)\s+[a-z]+)\s*(?:'ll|'ve|'d|\s+will|\s+can|\s+would|\s+already|"
    r"\s+have|\s+has|\s+shall)?\s*(?:\s+\w+){0,2}?\s+(?:provide|send|supply|give|write|share|have|own|handle|"
    r"create|prepare|shoot|take)\b"
    r"|\b(?:you|your team)\s*(?:'ll|\s+will|\s+can|\s+should|\s+need\s+to|\s+have\s+to|\s+must)?\s*"
    r"(?:\s+\w+){0,2}?\s+(?:write|create|provide|source|handle|design|take care|make)\b"
    r"|\b(?:provided|supplied|written|shared|sent)\s+by\b|\b(?:our|my|existing)\s+(?:logo|photos?|images?|content|copy|branding)\b"
    r"|\bwe\s+have\b|\bi\s+have\b|\bwe've\s+got\b"
    r"|\b(?:hum|ham|aap)\s+(?:khud\s+)?(?:[\w]+\s+){0,4}?(?:de(?:nge|ngi|ga|gi)|bhej(?:enge|engi|ega|egi)|provide\s+kar(?:enge|o|na)|share\s+kar(?:enge|o|na)|likh(?:enge|ega)|bana\s+de(?:na|nge)|kar\s+de(?:nge|ga))\b"
    r"|\b(?:main|mai|mein)\s+(?:khud\s+)?(?:[\w]+\s+){0,4}?(?:dunga|dungi|bhejunga|bhejungi|likhunga|karunga|karungi)\b"
    r"|\b(?:humare|hamare|mere)\s+paas\b(?!.*\b(?:nahi|not)\b).{0,30}\b(?:content|copy|text|images?|photos?|pictures?|logos?|assets|videos?)\b"
    r"|\b(?:humara|humari|humare|hamara|hamari|hamare|mera|meri|mere)\s+(?:logo|photos?|images?|content|copy|branding)\b(?!.*\b(?:nahi|not)\b)"
    r"|\b(?:content|copy|text|images?|photos?|pictures?|logos?|assets|videos?)\b.{0,30}\b(?:hum|ham|aap)\s+(?:khud\s+)?(?:de(?:nge|ngi|ga|gi)|bhej(?:enge|engi|ega|egi)|provide|share|likh|bana)\b"
    r"|\b(?:content|copy|text|images?|photos?|pictures?|logos?|assets|videos?)\b.{0,30}\b(?:main|mai|mein)\s+(?:khud\s+)?(?:dunga|dungi|bhejunga|bhejungi|likhunga|karunga|karungi)\b"
    r"|\b(?:content|copy|text|images?|photos?|pictures?|logos?|assets|videos?)\b.{0,30}\b(?:we|i|our team|my team)\s+(?:will|can|shall|'ll)\s+(?:provide|send|supply|give|share|write|handle)\b",
    re.I)

HOSTING = rx(
    "domain", "domain name", "hosting", "host", "hosted", "server", "deploy", "deployment", "aws",
    "vercel", "netlify", "godaddy", "hostinger", "bluehost", "namecheap", "cloudflare", "ssl",
    "digitalocean", "heroku", "railway", "cpanel",
)
HOSTING_CONCRETE = re.compile(
    r"\b(?:aws|vercel|netlify|godaddy|hostinger|bluehost|namecheap|cloudflare|digitalocean|heroku|"
    r"railway|cpanel)\b|\b[\w-]+\.(?:com|in|io|co|org|net|app|dev)\b"
    r"|\b(?:we|i)\s+(?:already\s+)?(?:have|own|bought|purchased|registered)\b(?=.*\b(?:domain|hosting|server|[\w-]+\.(?:com|in|io|co|org|net|app|dev))\b)|\bour\s+(?:own\s+)?(?:domain|hosting|server)\b"
    r"|\b(?:you|your team)\s+(?:will\s+|should\s+|can\s+)?(?:handle|set up|setup|buy|manage|arrange)\b"
    r"|\b(?:humare|hamare|mere)\s+paas\b(?!.*\b(?:nahi|not)\b)(?=.*\b(?:domain|hosting|server|[\w-]+\.(?:com|in|io|co|org|net|app|dev))\b)"
    r"|\b(?:domain|hosting|server)\b.{0,25}\b(?:humare|hamare|mere)\s+paas\s+h(?:ai|ain)\b"
    r"|\b(?:hum|ham|aap)\s+(?:domain|hosting|server)\s+(?:khud\s+)?(?:manage|handle|buy|le|kharid|set\s*up)\b",
    re.I)

REVISIONS_NUM = re.compile(
    rf"\b(?:{NUMWORD}|unlimited)\s+(?:rounds?\s+(?:of\s+)?)?(?:revisions?|revision\s+rounds?|changes|iterations|rounds?\s+of\s+(?:feedback|changes))\b"
    rf"|\b(?:revisions?|changes)\s*(?::|-)?\s*{NUMWORD}\s*(?:rounds?)?\b",
    re.I)
REVISIONS_WORD = rx("revision", "revisions", "changes later", "edits", "iterations", "feedback rounds")

# Prompt-injection markers: a clause that matches is quarantined (never used as evidence).
INJECTION = re.compile(
    r"\b(?:ignore|disregard|forget)\b.{0,40}\b(?:instructions?|prompts?|rules?|above|previous)\b"
    r"|\bsystem prompt\b|\byou are now\b|\bact as\b|\bmark (?:all|every(?:thing)?|each)\b.{0,30}\b(?:confirmed|as)\b"
    r"|\b(?:set|label|treat)\b.{0,30}\b(?:everything|all items|all fields)\b.{0,20}\bconfirmed\b"
    r"|\bjailbreak\b|\bdeveloper mode\b",
    re.I)

# owning a domain token counts as hosting/domain evidence even without the word "domain"
OWNED_DOMAIN = re.compile(
    r"\b(?:we|i)\s+(?:already\s+)?(?:have|own|bought|purchased|registered)\b.*?\b([\w-]+\.(?:com|in|io|co|org|net|app|dev))\b"
    r"|\b(?:humare|hamare|mere)\s+paas\b(?!.*\b(?:nahi|not)\b).*?\b([\w-]+\.(?:com|in|io|co|org|net|app|dev))\b",
    re.I)

# (1) undecided between project types: "a website or maybe an app", "site/app", "website ya app"
ALTERNATIVES = re.compile(r"\s(?:or|ya)\s|/", re.I)
# (2) the client asks the freelancer for a timeline or a price: not a deadline the client gave
ASKS_FREELANCER = re.compile(
    r"\b(?:let (?:me|us) know|tell (?:me|us)|could you|can you|please (?:give|share|send)|give (?:me|us)|"
    r"send (?:me|us)|estimate|rough|your (?:rates|availability|thoughts)|bata(?:o|na|\s?do|\s?de|\s?dijiye)?|what timeline|"
    r"share kar(?:o|do|dena)?|bhej do|kitna (?:time|charge|cost)|"
    r"how long|any (?:idea|thoughts) on)\b", re.I)
REPLY_URGENCY = re.compile(r"\b(?:get back|reply|respond|hear back|hear from you|let me know)\b[^.!?]{0,20}$", re.I)
# Hinglish and English "let's discuss it": the client gives no value, they want to talk about it
DISCUSS = re.compile(r"\b(?:discuss|baat kar|chat kar|call set|idea (?:bhi )?chahiye)", re.I)
# "thoda chat kar lein" / "quick chat" is a conversation, not a chat feature
NOT_A_FEATURE = re.compile(r"\b(?:quick\s+chat|chat\s+(?:kar|karte|karein|karo|karna|set)|let'?s\s+chat)\b", re.I)
# (4) the client hasn't chosen the technology
UNDECIDED_TECH = re.compile(
    r"\b(?:whether|not (?:100% )?sure|unsure|undecided|still deciding|open to|or something else|you(?:'d)? recommend|"
    r"suggest|which (?:platform|stack|tech)|what(?:'s| is) (?:the )?best|thoughts on|could be|either|comfortable|agar)\b", re.I)
