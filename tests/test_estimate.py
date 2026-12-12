from datetime import date

from app.engine import estimate, pipeline

T = date(2026, 12, 5)
CLEAR = ("Hi! We need a website for our bakery.\n- 5 pages: Home, About, Menu, Gallery, Contact\n"
         "- Contact form and Google Maps, online payments via Razorpay\nLaunch by 15 March 2027. Budget is Rs. 40,000.\n"
         "We will provide all photos and the logo. Use WordPress.\nFinal approval by our owner Priya. "
         "2 rounds of revisions included. We already have the domain sweetcrumbs.in.")
VAGUE = "Hey! Need a modern website for my yoga studio asap, maybe with online booking. Budget should be affordable."


def est(text, rate=800, cur="INR"):
    return estimate.estimate(pipeline.review(text), rate, cur, 30, today=T)


def test_vague_request_gives_wider_range_and_lower_confidence():
    clear, vague = est(CLEAR), est(VAGUE)
    assert vague.high_h / vague.low_h > clear.high_h / clear.low_h
    assert vague.confidence == "low" and clear.confidence in ("high", "medium")
    assert vague.assumptions and any("pages" in a for a in vague.assumptions)


def test_lines_are_quoted_or_marked_as_assumptions():
    for e in (est(CLEAR), est(VAGUE)):
        for line in e.lines:
            assert line.quote or line.assumption or line.kind == "platform"
            if line.quote:
                assert line.quote in e.review.original


def test_same_feature_counted_once():
    e = est(CLEAR)
    assert [line.label for line in e.lines].count("Payments and checkout") == 1


def test_unsure_feature_only_in_high_end():
    e = est(VAGUE)
    booking = next(line for line in e.lines if line.label.startswith("Booking"))
    assert booking.low_h == 0 and booking.high_h > 0 and booking.assumption


def test_budget_and_deadline_checks():
    e = est(CLEAR)
    assert e.budget["amount"] == 40000 and e.budget["verdict"] in ("fits", "tight", "below")
    assert e.timeline["deadline"] == "2027-03-15" and e.timeline["verdict"] == "fits"
    assert est(CLEAR, rate=10, cur="USD").budget["verdict"] == "unknown"  # rupee budget vs dollar rate


def test_money_and_date_parsing():
    assert estimate.money("Rs. 40,000") == (40000, "INR")
    assert estimate.money("around $1.5k") == (1500, "USD")
    assert estimate.money("2 lakh rupees") == (200000, "INR")
    assert estimate.money("35 hazar rupaye") == (35000, "INR")
    assert estimate.money("35 हजार रुपये") == (35000, "INR")
    assert estimate.parse_date("15th March 2027", T) == date(2027, 3, 15)
    assert estimate.parse_date("in 3 weeks", T) == date(2026, 12, 26)
    assert estimate.parse_date("next quarter", T) is None


def test_hinglish_and_devanagari_estimate_match():
    rom = est("Mujhe website chahiye, 5 pages, online booking aur contact form, login nahi chahiye, budget 35 hazar rupaye")
    dev = est("हमें वेबसाइट चाहिए, 5 पेज, ऑनलाइन बुकिंग और कॉन्टैक्ट फॉर्म, लॉगिन नहीं चाहिए, बजट 35 हजार रुपये")
    assert rom.low_h == dev.low_h and rom.high_h == dev.high_h
    assert rom.budget["amount"] == 35000 and dev.budget["amount"] == 35000
    assert rom.budget["currency"] == "INR" and dev.budget["currency"] == "INR"
