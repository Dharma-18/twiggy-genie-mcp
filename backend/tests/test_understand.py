import pytest

from app.understand import asks_to_place, is_clear_yes, is_vague, offers_to_place, reply_language, stated_limits


@pytest.mark.parametrize("text", ["yes", "Yes!", "yes please", "ok place the order", "Confirm", "haan ji", "haan kar do", "हाँ", "go ahead, yes", "yes yes", "Okay, place the order.", "yes that's all, place the order", "seri", "aama place the order"])
def test_yes(text):
    assert is_clear_yes(text)


@pytest.mark.parametrize("text", [
    "", "no", "yes but make it two", "yes?", "yes 2", "not sure", "don't place it", "yes, no onions",
    "the order", "please do that", "maybe", "yes and add a dessert", "👍", "nahi",
])
def test_not_a_clear_yes(text):
    assert not is_clear_yes(text)


@pytest.mark.parametrize("text, avoid, diet, max_total", [
    ("order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I'm vegetarian", ["peanut"], "veg", 300),
    ("order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian", ["peanut"], "veg", 300),
    ("chinese food, I am allergic to soy", ["soy"], None, None),
    ("jain food, gluten free", ["gluten"], None, None),
    ("a vegetarian dinner without dairy under 350", ["dairy"], None, 350),
    ("allergic to eggs, milk and tree nuts", ["dairy", "egg", "tree_nut"], None, None),
    ("deliver within 30 minutes, budget is Rs. 1,000", [], None, 1000),
    ("no paneer please", [], None, None),
    ("egg fried rice please", [], None, None),
    ("I'm not allergic to peanuts", [], None, None),
])
def test_stated_limits(text, avoid, diet, max_total):
    assert stated_limits(text, {}) == {"avoid": avoid, "diet": diet, "max_total": max_total, "max_minutes": 30 if "30 minutes" in text else None}


def test_limits_carry_over():
    first = stated_limits("no peanuts, under 300", {})
    later = stated_limits("something without dairy, up to 500", first)
    assert later == {"avoid": ["dairy", "peanut"], "diet": None, "max_total": 500, "max_minutes": None}


@pytest.mark.parametrize("text, language", [
    ("order 10 paneer biryanis for the office", "English"),
    ("do you have dal?", "English"),
    ("kuch spicy, ₹300 ke andar", "Hinglish (Hindi in Latin letters)"),
    ("मुझे खाना चाहिए", "Hindi"),
])
def test_reply_language(text, language):
    assert reply_language(text) == language


def test_vague_requests():
    assert all(is_vague(t) for t in ("something nice", "I'm hungry", "Order me dinner", "lunch please", "Surprise me!", "Hey Genie, let's order something", "kuch accha khana chahiye"))
    assert not any(is_vague(t) for t in ("something spicy", "make it two", "a light jain lunch", "dinner under 300", "a dessert", "under 300", "", "हाँ", "nice biryani"))


def test_asking_to_place_the_order():
    assert all(asks_to_place(t) for t in ("okay place the order", "Confirm my order", "place it"))
    assert not any(asks_to_place(t) for t in ("yes", "place the order but remove the dosa", "don't place the order", "place the order?"))


def test_which_questions_a_yes_may_answer():
    assert offers_to_place("No coupons right now. Shall we go ahead and place your order?")
    assert not any(offers_to_place(t) for t in (
        "Would you like a gulab jamun?", "Shall I add a drink and place it?", "Would you like to remove a dish or place it as is?",
        "Did you like it? Shall I place it?", "Your order is placed.",
    ))
