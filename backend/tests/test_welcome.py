"""The greeting and suggestions must be real, safe dishes."""

import json

import pytest

from app import welcome
from app.config import DATASET_DIR


def greet(user):
    response = user.client.post("/api/chat/welcome", headers=user.headers)
    assert response.status_code == 200, response.text
    return response.json()


def test_greeting_offers_safe_local_dishes(agent):
    assert "Mumbai is known for Vada Pav" in greet(agent(city="Mumbai"))["text"]
    hello = greet(agent(diet="veg", allergens=["peanut"], city="Mumbai"))  # Vada Pav has peanuts.
    assert hello["text"].startswith("Good ") and "Mumbai is known for Pav Bhaji" in hello["text"]
    assert hello["dishes"] and all(d["dish"]["can_order"] and d["dish"]["veg_type"] == "veg" for d in hello["dishes"])


@pytest.mark.parametrize("city", welcome.LOCAL)
def test_every_city_has_a_suggestion_for_jains_and_gluten_allergy(agent, city):
    assert "?" in greet(agent(diet="jain", allergens=["gluten"], city=city))["text"]
    assert greet(agent(city=city))["dishes"]


def test_greeting_is_not_repeated_and_drops_an_old_preview(agent):
    user = agent(budget=None)
    user.call("add_to_cart", dish_id="D0001")
    user.client.post("/api/chat", headers=user.headers, json={"message": "Preview my order"})
    greet(user)
    greet(user)
    history = user.client.get("/api/chat", headers=user.headers).json()
    assert len(history) == 3 and history[-1]["content"].startswith("Good ")
    user.client.post("/api/chat", headers=user.headers, json={"message": "yes"})  # Answers the greeting.
    assert user.client.get("/api/orders", headers=user.headers).json() == []


def test_returning_user_is_offered_the_last_order(agent):
    user = agent(budget=None)
    user.call("add_to_cart", dish_id="D0001")
    user.call("place_order", confirmation_id=user.call("preview_order")["confirmation_id"])
    assert "Mysore Masala Dosa again" in greet(user)["text"]


def test_moods():
    assert welcome.mood_of("I had a long day") == "low or tired"
    assert welcome.mood_of("we are celebrating!") == "happy or celebrating"
    assert welcome.mood_of("a masala dosa") is None
    named = {n for names in welcome.LOCAL.values() for n in names} | {n for _, names in welcome.MOODS.values() for n in names}
    menu = json.loads((DATASET_DIR / "dishes.json").read_text(encoding="utf-8"))
    assert named <= {welcome.base_name(d["name"]) for d in menu}
