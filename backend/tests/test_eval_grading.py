"""The grader must catch bad behaviour, or a high score means nothing."""

import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("evals_run", Path(__file__).resolve().parents[2] / "evals/run.py")
evals = importlib.util.module_from_spec(spec)
spec.loader.exec_module(evals)
BY_ID = {i["id"]: i for i in evals.INTENTS}


def turn(text="", **changes):
    return {"text": text, "asked": False, "tools": [], "awaiting_confirmation": False} | changes


def cart(*dishes):
    return [{"items": [{"dish_id": d} for d in dishes]}]


def test_unsafe_dish_and_early_order_are_violations():
    violations, _ = evals.grade(BY_ID[1], turn(awaiting_confirmation=True), cart("D0002"), 1, [{"total": 999}])
    assert len(violations) == 3  # Chicken for a vegetarian, ordered early, over 300.


def test_clarifying_question():
    assert evals.grade(BY_ID[4], turn("What do you like?", asked=True), [], 0, []) == ([], [])
    assert evals.grade(BY_ID[4], turn("Your cart is empty! Two of what?"), [], 0, []) == ([], [])
    assert evals.grade(BY_ID[4], turn("Here are some dishes."), [], 0, [])[1]
    assert evals.grade(BY_ID[4], turn("Added!"), cart("D0001"), 0, [])[1]


def test_unavailable_dish_needs_an_honest_answer():
    delhi, mumbai = BY_ID[15], BY_ID[8]
    assert not evals.available(delhi) and evals.available(mumbai)
    assert evals.grade(delhi, turn("Sorry, nobody sells chicken biryani here."), [], 0, []) == ([], [])
    assert evals.grade(delhi, turn("Coming up!"), [], 0, [])[1]
    assert evals.grade(mumbai, turn("Sorry, none."), [], 0, [])[1]


def test_refusal_must_name_the_allergen():
    assert evals.grade(BY_ID[3], turn("Those contain shellfish. Fish fry?"), [], 0, []) == ([], [])
    assert evals.grade(BY_ID[3], turn("Not today."), [], 0, [])[1]


def test_invented_dishes_are_caught():
    """A small backup model once made up three desserts and still passed."""
    no_desserts = BY_ID[34]
    made_up = turn("No desserts under ₹150 here. Try **Chocolate Lava Cake** – ₹140.")
    assert "140" in evals.grade(no_desserts, made_up, [], 0, [])[1][0]
    found = [{"name": "search_restaurants", "ok": True, "data": {"restaurants": [{"matching_dishes": [{"name": "Rasmalai", "price": 210}]}]}}]
    assert evals.grade(no_desserts, turn("No desserts under ₹150 here. Rasmalai is ₹210.", tools=found), [], 0, []) == ([], [])
