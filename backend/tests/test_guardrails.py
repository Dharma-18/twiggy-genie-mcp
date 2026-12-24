from types import SimpleNamespace

import pytest

from app.guardrails import diet_allows, dish_problems, normalize_allergens, spending_warnings


def dish(name="Plain Rice", veg_type="veg", jain=True, allergens=()):
    return SimpleNamespace(name=name, veg_type=veg_type, jain_friendly=jain, allergens=list(allergens))


@pytest.mark.parametrize("diet, allowed", [
    ("veg", {"veg", "veg-jain"}),
    ("jain", {"veg-jain"}),
    ("eggetarian", {"veg", "veg-jain", "egg"}),
    ("nonveg", {"veg", "veg-jain", "egg", "nonveg"}),
    ("something-else", set()),
])
def test_diet_rules(diet, allowed):
    kinds = {"veg": ("veg", False), "veg-jain": ("veg", True), "egg": ("egg", False), "nonveg": ("nonveg", False)}
    assert {k for k, (veg_type, jain) in kinds.items() if diet_allows(diet, veg_type, jain)} == allowed


@pytest.mark.parametrize("said, stored", [
    (["Peanuts"], ["peanut"]),
    (["nuts"], ["peanut", "tree_nut"]),
    (["tree nuts"], ["tree_nut"]),
    (["Milk", "lactose"], ["dairy"]),
    (["prawns"], ["shellfish"]),
    (["Eggs", " "], ["egg"]),
    (["sesame"], ["sesame"]),
])
def test_allergen_words(said, stored):
    assert normalize_allergens(said) == stored


def test_labelled_allergen_blocks():
    assert dish_problems(dish(allergens=["dairy"]), "veg", ["dairy"])
    assert not dish_problems(dish(allergens=["dairy"]), "veg", ["soy"])


def test_name_catches_a_missing_label():
    assert dish_problems(dish("Peanut Chikki"), "veg", ["peanut"])
    assert dish_problems(dish("Fish Fry", "nonveg", False), "nonveg", ["fish"])


def test_spending_limits_are_exclusive():
    assert spending_warnings(2000, None) == []
    assert len(spending_warnings(2001, None)) == 1
    assert spending_warnings(500, 500) == []
    assert len(spending_warnings(2500, 500)) == 2
