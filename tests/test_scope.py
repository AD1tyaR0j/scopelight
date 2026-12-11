from datetime import date

from app.engine import scope

T = date(2026, 12, 5)
AGREED = ("We need a website for our bakery.\n- 5 pages: Home, About, Menu, Gallery, Contact, maybe a blog\n"
          "- Contact form and Google Maps\n- No login needed\nLaunch by 15 March 2027. Budget is Rs. 40,000.\n"
          "Use WordPress. 2 rounds of revisions included.")


def kinds(msg):
    r = scope.check(AGREED, msg, T)
    return r, {(c.kind, c.label) for c in r.changes}


def test_new_features_and_pages_are_flagged_with_quotes():
    r, k = kinds("Can you also add online payments with Razorpay and a careers page?")
    assert ("new", "Payments and checkout") in k and ("new", "Careers page") in k
    assert r.verdict == "change_request" and r.extra_high_h > 0
    for c in r.changes:
        if c.quote:
            assert c.quote == "Can you also add online payments with Razorpay and a careers page?"[c.start:c.end]


def test_previously_excluded_feature_is_new():
    r, k = kinds("Also customers should be able to log in.")
    assert ("new", "User accounts and login") in k
    assert any("out of scope" in c.note for c in r.changes)


def test_deadline_moved_earlier_and_budget_cut():
    r, _ = kinds("Can we launch by 1 March 2027 instead? Budget is now Rs. 35,000.")
    notes = {c.slot: c.note for c in r.changes if c.kind == "changed"}
    assert "14 days earlier" in notes["deadline"] and "reduced" in notes["budget"]


def test_maybe_becomes_confirm_and_creep_language_is_caught():
    _, k = kinds("Oh and the blog is a yes. Also a small popup for offers would be nice.")
    assert ("confirm", "Blog") in k and ("possible", "Possible extra request") in k


def test_message_within_scope():
    r, _ = kinds("Thanks! The contact form and Google Maps go on the Contact page. Launch by 15 March 2027 works.")
    assert r.verdict == "in_scope" and "within" in r.summary.lower()


def test_change_request_message_lists_every_flag():
    r, _ = kinds("Can you also add online payments and a careers page?")
    assert r.message.count("\n1. ") == 1 and "2. " in r.message and "updated quote" in r.message


def test_scope_check_respects_agreed_overrides():
    from app.engine.models import Override
    r = scope.check(
        "Need a website, maybe with online booking.",
        "Confirmed on online booking. Please also add online payments.",
        T,
        agreed_overrides=[Override(action="confirm", slot="features", match="online booking")],
    )
    k = {(c.kind, c.label) for c in r.changes}
    assert ("in_scope", "Booking and calendar") in k and ("new", "Payments and checkout") in k
