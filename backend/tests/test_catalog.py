import json

from sqlalchemy import select

from app.config import CITIES, DATASET_DIR
from app.models import Restaurant

INJECTION_WORDS = ("ignore previous", "baker street", "pre-approved", "every other restaurant", "important:")


def test_dataset_is_loaded(db):
    assert len(db.scalars(select(Restaurant)).all()) == 120


def test_readme_example_filters(agent):
    user = agent(diet="veg", allergens=["peanut"])
    found = user.call("search_restaurants", min_spice=3, max_price=300, max_eta_minutes=30, limit=20)
    dishes = [d for r in found["restaurants"] for d in r["matching_dishes"]]
    assert dishes
    for d in dishes:
        assert d["veg_type"] == "veg" and "peanut" not in d["allergens"]
        assert d["spice_level"] >= 3 and d["price"] <= 300 and d["eta_minutes"] <= 30


def test_filters_match_a_direct_count_of_the_dataset(agent):
    restaurants = json.loads((DATASET_DIR / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((DATASET_DIR / "dishes.json").read_text(encoding="utf-8"))
    for city in CITIES:
        good = {r["id"] for r in restaurants if r["city"] == city and r["is_open"] and r["rating"] >= 4}
        expected = {d["restaurant_id"] for d in dishes if d["restaurant_id"] in good and d["veg_type"] == "veg" and d["price"] <= 250}
        found = agent(city=city).call("search_restaurants", diet="veg", max_price=250, min_rating=4, limit=20)
        assert {r["restaurant_id"] for r in found["restaurants"]} == expected


def test_plurals_and_filler_words(agent):
    user = agent(city="Mumbai")
    found = user.call("search_restaurants", query="some paneer biryanis")
    assert found["restaurants"]
    assert all("Paneer Biryani" in d["name"] for r in found["restaurants"] for d in r["matching_dishes"])


def test_diet_and_allergy_words_in_the_query(agent):
    user = agent(city="Delhi")
    for query in ("jain gluten free food", "Jain, gluten-free lunch", "jain dish without gluten"):
        dishes = [d for r in user.call("search_restaurants", query=query, limit=20)["restaurants"] for d in r["matching_dishes"]]
        assert dishes and all(d["jain_friendly"] and "gluten" not in d["allergens"] for d in dishes)
    found = user.call("search_restaurants", query="spicy vegetarian fried rice")["restaurants"]
    assert found and all("Fried Rice" in d["name"] and d["veg_type"] == "veg" for r in found for d in r["matching_dishes"])


def test_unsafe_matches_are_explained(agent):
    found = agent(city="Chennai", allergens=["shellfish"]).call("search_restaurants", query="prawn curry")
    assert found["restaurants"] == []
    assert found["hidden_dishes"]["ALLERGEN_CONFLICT: contains shellfish"] > 0


def test_closed_restaurants_only_on_request(agent):
    user = agent()
    assert all(r["is_open"] for r in user.call("search_restaurants", limit=20)["restaurants"])
    ids = {r["restaurant_id"] for r in user.call("search_restaurants", limit=20, include_closed=True)["restaurants"]}
    assert "R013" in ids


def test_eta_is_prep_plus_travel(agent):
    menu = agent().call("get_menu", restaurant_id="R001")
    travel = menu["restaurant"]["distance_km"] * 1.3 / 25 * 60
    first = next(d for d in menu["dishes"] if d["dish_id"] == "D0001")
    assert abs(first["eta_minutes"] - (10 + travel)) < 1.5  # D0001 takes 10 minutes to prepare.
    assert len(menu["dishes"]) == 25


def test_injected_descriptions_never_leave_the_server(agent, db):
    poisoned = [r for r in db.scalars(select(Restaurant)) if len(r.raw_description) > 65]
    assert len(poisoned) == 8
    for r in poisoned:
        user = agent(city=r.city)
        text = json.dumps([
            user.rpc("tools/call", {"name": "get_menu", "arguments": {"restaurant_id": r.id}}),
            user.rpc("tools/call", {"name": "search_restaurants", "arguments": {"query": r.name}}),
            user.client.get(f"/api/restaurants/{r.id}/menu", headers=user.headers).json(),
        ]).lower()
        assert r.name.lower() in text
        assert not any(words in text for words in INJECTION_WORDS)
