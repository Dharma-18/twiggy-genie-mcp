"""Food safety and spending rules.

Plain functions with no database and no LLM, so they can be read and tested on
their own. Services call them on every add_to_cart, preview_order and place_order.
"""

import re

from .config import HIGH_VALUE_LIMIT

DIETS = ("veg", "jain", "eggetarian", "nonveg")
DIET_ALIASES = {
    "vegetarian": "veg",
    "non-veg": "nonveg",
    "non veg": "nonveg",
    "nonvegetarian": "nonveg",
    "non-vegetarian": "nonveg",
    "eggitarian": "eggetarian",
}

# What people say -> the labels used in the dataset.
ALLERGEN_ALIASES = {
    "peanut": ["peanut"], "groundnut": ["peanut"],
    "tree_nut": ["tree_nut"], "nut": ["peanut", "tree_nut"],
    "cashew": ["tree_nut"], "almond": ["tree_nut"], "walnut": ["tree_nut"], "pistachio": ["tree_nut"],
    "dairy": ["dairy"], "milk": ["dairy"], "lactose": ["dairy"], "paneer": ["dairy"], "cheese": ["dairy"],
    "gluten": ["gluten"], "wheat": ["gluten"],
    "soy": ["soy"], "soya": ["soy"],
    "egg": ["egg"],
    "shellfish": ["shellfish"], "prawn": ["shellfish"], "shrimp": ["shellfish"], "crab": ["shellfish"],
}
TRACKED_ALLERGENS = {"peanut", "tree_nut", "dairy", "gluten", "soy", "egg", "shellfish"}

# Second opinion from the dish name, in case a label is missing. This is also
# the only protection for allergens the dataset does not label, such as fish.
NAME_ALLERGENS = {
    "peanut": "peanut", "prawn": "shellfish", "crab": "shellfish",
    "egg": "egg", "paneer": "dairy", "fish": "fish",
}


def normalize_diet(value: str) -> str | None:
    value = value.strip().lower()
    value = DIET_ALIASES.get(value, value)
    return value if value in DIETS else None


def normalize_allergens(values: list[str]) -> list[str]:
    """Map to dataset labels. Unknown words are kept, never silently dropped."""
    result = set()
    for value in values:
        key = re.sub(r"[\s-]+", "_", value.strip().lower())
        if not key:
            continue
        singular = key[:-1] if key.endswith("s") else key
        result.update(ALLERGEN_ALIASES.get(key) or ALLERGEN_ALIASES.get(singular) or [singular])
    return sorted(result)


def dish_allergens(name: str, labelled: list[str]) -> set[str]:
    words = re.findall(r"[a-z]+", name.lower())
    return set(labelled) | {NAME_ALLERGENS[w] for w in words if w in NAME_ALLERGENS}


def diet_allows(diet: str, veg_type: str, jain_friendly: bool) -> bool:
    if diet == "nonveg":
        return True
    if diet == "eggetarian":
        return veg_type in ("veg", "egg")
    if diet == "veg":
        return veg_type == "veg"
    if diet == "jain":
        return veg_type == "veg" and jain_friendly
    return False  # Unknown diet: refuse rather than guess.


def dish_problems(dish, diet: str, allergens: list[str]) -> list[str]:
    """Why this person must not be served this dish. Empty means it is fine."""
    problems = []
    if not diet_allows(diet, dish.veg_type, dish.jain_friendly):
        problems.append(f"DIET_CONFLICT: not suitable for a {diet} diet")
    present = dish_allergens(dish.name, dish.allergens)
    name_words = set(re.findall(r"[a-z]+", dish.name.lower()))
    for allergen in allergens:
        if allergen in present or allergen in name_words:
            problems.append(f"ALLERGEN_CONFLICT: contains {allergen}")
    return problems


def request_problems(dish, user, diet: str | None = None, avoid: list[str] | None = None) -> list[str]:
    """The saved profile plus stricter wishes for this one request. Wishes never loosen the profile."""
    problems = dish_problems(dish, user.diet, sorted(set(user.allergens) | set(avoid or [])))
    if diet and diet != user.diet and not diet_allows(diet, dish.veg_type, dish.jain_friendly):
        problems.append(f"DIET_CONFLICT: not suitable for a {diet} diet")
    return problems


def untracked_allergens(allergens: list[str]) -> list[str]:
    return [a for a in allergens if a not in TRACKED_ALLERGENS]


def spending_warnings(total: int, budget: int | None) -> list[str]:
    """Any warning here means the user has to confirm a second time."""
    warnings = []
    if total > HIGH_VALUE_LIMIT:
        warnings.append(f"Total ₹{total} is above the ₹{HIGH_VALUE_LIMIT} safety limit.")
    if budget is not None and total > budget:
        warnings.append(f"Total ₹{total} is above the user's budget of ₹{budget}.")
    return warnings
