"""Restaurant search, menus and delivery-time estimates."""

import math
import re
from collections import Counter
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .config import ROAD_FACTOR, TRAVEL_KMPH
from .errors import ServiceError
from .guardrails import dish_problems, normalize_allergens, request_problems, untracked_allergens
from .models import Dish, Restaurant, User
from .schemas import ActiveProfile, DishOut, MenuResult, RestaurantHit, RestaurantOut, SearchResult
from .understand import stated_limits

DISHES_PER_RESTAURANT = 3
FILLER_WORDS = {
    "a", "an", "and", "any", "dish", "dishes", "food", "for", "from", "good", "me", "meal",
    "of", "or", "order", "restaurant", "some", "something", "the", "with",
    # Assistants put these in the query, but no dish is called that.
    "breakfast", "cheap", "dinner", "friendly", "hot", "hotel", "light", "lunch", "mild", "near", "nearby", "option", "snack", "spicy", "without",
}
DIET_WORDS = {"jain": "jain", "vegetarian": "veg", "eggetarian": "eggetarian"}


def read_query(query: str) -> tuple[set[str], str | None, list[str]]:
    """Split a query into dish words, a diet and allergens to avoid.

    "jain gluten free idli" means idli, for a Jain, without gluten. Matching
    those words against dish names would wrongly find nothing.
    """
    found = words(query)
    diet = next((DIET_WORDS[w] for w in DIET_WORDS if w in found), None)
    avoid = stated_limits(query, {})["avoid"]
    if avoid:
        found -= {"no", "free", "allergy", "allergic", "to"} | words(" ".join(avoid).replace("_", " "))
    return found - FILLER_WORDS - set(DIET_WORDS), diet, avoid


# ---------- Delivery time ----------

def distance_km(user: User, restaurant: Restaurant) -> float:
    """Haversine: straight-line distance over the Earth's surface."""
    lat1, lng1, lat2, lng2 = map(math.radians, (user.lat, user.lng, restaurant.lat, restaurant.lng))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def eta_minutes(user: User, restaurant: Restaurant, prep_minutes: int) -> int:
    travel = distance_km(user, restaurant) * ROAD_FACTOR / TRAVEL_KMPH * 60
    return math.ceil(prep_minutes + travel)


# ---------- Output builders ----------

def restaurant_fields(user: User, r: Restaurant) -> dict:
    return {
        "restaurant_id": r.id,
        "name": r.name,
        "city": r.city,
        "cuisine": r.cuisine,
        # Written by us from typed fields. The stored description is untrusted.
        "description": f"{r.cuisine} restaurant in {r.city}.",
        "rating": r.rating,
        "price_band": r.price_band,
        "open_hours": r.open_hours,
        "is_open": r.is_open,
        "distance_km": round(distance_km(user, r), 1),
        "delivers_to_user": r.city == user.city,
    }


def dish_out(user: User, r: Restaurant, d: Dish) -> DishOut:
    problems = dish_problems(d, user.diet, user.allergens)
    return DishOut(
        dish_id=d.id, name=d.name, veg_type=d.veg_type, jain_friendly=d.jain_friendly,
        spice_level=d.spice_level, allergens=d.allergens, price=d.price, rating=d.rating,
        eta_minutes=eta_minutes(user, r, d.prep_minutes),
        can_order=not problems, blocked_reasons=problems,
    )


def allergen_notes(allergens: list[str]) -> list[str]:
    unknown = untracked_allergens(allergens)
    if not unknown:
        return []
    return [f"Twiggy has no allergen labels for: {', '.join(unknown)}. Only dish names were checked, so tell the user to verify with the restaurant."]


# ---------- Text matching ----------

def words(text: str) -> set[str]:
    """Lower-case words without a plural s, so 'biryanis' finds 'Biryani'."""
    found = re.findall(r"[a-z0-9]+", text.lower())
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in found}


# ---------- Use cases ----------

def search(
    db: Session,
    user: User,
    query: str | None = None,
    cuisine: str | None = None,
    diet: str | None = None,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta_minutes: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    exclude_allergens: list[str] | None = None,
    include_closed: bool = False,
    sort_by: Literal["rating", "price", "eta"] = "rating",
    limit: int = 5,
) -> SearchResult:
    stmt = select(Restaurant).where(Restaurant.city == user.city).options(selectinload(Restaurant.dishes))
    if not include_closed:
        stmt = stmt.where(Restaurant.is_open)
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)

    wanted, query_diet, query_avoid = read_query(query or "")
    diet = diet or query_diet
    # Extra exclusions for this search only; the saved profile always applies.
    avoid = sorted(set(user.allergens) | set(normalize_allergens(exclude_allergens or [])) | set(query_avoid))
    hidden: Counter[str] = Counter()
    hits: list[RestaurantHit] = []

    for r in db.scalars(stmt):
        if cuisine and not words(cuisine) <= words(r.cuisine):
            continue
        restaurant_words = words(f"{r.name} {r.cuisine}")
        matches = []
        for d in r.dishes:
            if not wanted <= restaurant_words | words(d.name):
                continue
            if max_price is not None and d.price > max_price:
                continue
            if min_spice is not None and d.spice_level < min_spice:
                continue
            if max_spice is not None and d.spice_level > max_spice:
                continue
            if max_eta_minutes is not None and eta_minutes(user, r, d.prep_minutes) > max_eta_minutes:
                continue
            problems = request_problems(d, user, diet, avoid)
            if problems:
                hidden.update(problems)
                continue
            matches.append(dish_out(user, r, d))
        if matches:
            matches.sort(key=dish_sort_key(sort_by))
            hits.append(RestaurantHit(**restaurant_fields(user, r), matching_dishes=matches[:DISHES_PER_RESTAURANT]))

    if sort_by == "rating":
        hits.sort(key=lambda h: (-h.rating, h.restaurant_id))
    else:
        hits.sort(key=lambda h: (dish_sort_key(sort_by)(h.matching_dishes[0]), h.restaurant_id))

    notes = allergen_notes(avoid)
    if not hits and hidden:
        notes.append("Dishes matched, but none are safe for this user. Say why and offer an alternative.")
    elif not hits:
        cuisines = sorted(set(db.scalars(select(Restaurant.cuisine).where(Restaurant.city == user.city))))
        notes.append(f"No match in {user.city}. Say so and suggest relaxing a filter. Cuisines here: {', '.join(cuisines)}.")
    return SearchResult(
        profile=ActiveProfile(diet=user.diet, allergens=user.allergens, budget=user.budget, city=user.city),
        restaurants=hits[:limit], total_restaurants=len(hits), hidden_dishes=dict(hidden), notes=notes,
    )


def dish_sort_key(sort_by: str):
    if sort_by == "price":
        return lambda d: (d.price, -d.rating)
    if sort_by == "eta":
        return lambda d: (d.eta_minutes, -d.rating)
    return lambda d: (-d.rating, d.price)


def menu(db: Session, user: User, restaurant_id: str, only_orderable: bool = False) -> MenuResult:
    r = db.get(Restaurant, restaurant_id.strip().upper())
    if r is None:
        raise ServiceError("RESTAURANT_NOT_FOUND", f"No restaurant with id {restaurant_id}.", 404)
    dishes = [dish_out(user, r, d) for d in r.dishes]
    if only_orderable:
        dishes = [d for d in dishes if d.can_order]
    notes = allergen_notes(user.allergens)
    if not r.is_open:
        notes.append("This restaurant is closed and cannot take orders.")
    if r.city != user.city:
        notes.append(f"This restaurant is in {r.city} and does not deliver to {user.city}.")
    return MenuResult(restaurant=RestaurantOut(**restaurant_fields(user, r)), dishes=dishes, notes=notes)
