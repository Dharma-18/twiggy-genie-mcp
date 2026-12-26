"""What Genie says first, and what it can suggest: local food and moods.

Every suggestion is a dish this user can really order now: open, in their city,
and safe for their diet and allergies.
"""

import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from . import orders
from .catalog import dish_out, restaurant_fields
from .models import Dish, Restaurant, User

IST = timezone(timedelta(hours=5, minutes=30))

# Dishes each city is known for, from the ones on our menu.
LOCAL = {
    "Bengaluru": ["Masala Dosa", "Idli Sambar", "Rava Upma"],
    "Mumbai": ["Vada Pav", "Pav Bhaji", "Bhel Puri"],
    "Delhi": ["Chole Bhature", "Butter Chicken", "Aloo Paratha"],
    "Hyderabad": ["Hyderabadi Chicken Biryani", "Mutton Biryani", "Veg Dum Biryani"],
    "Chennai": ["Idli Sambar", "Medu Vada", "Chettinad Chicken"],
    "Pune": ["Vada Pav", "Pav Bhaji", "Dabeli"],
}

# Mood words, English and Hinglish, and the dishes that suit them.
MOODS = {
    "low or tired": (r"sad|upset|lonely|stress(?:ed|ful)|tired|exhausted|bad day|long day|comfort(?:ing)?|udaas|thak", ["Dal Makhani", "Butter Chicken", "Masala Dosa", "Millet Khichdi", "Gulab Jamun"]),
    "happy or celebrating": (r"happy|celebrat\w*|party|birthday|promotion|excited|khush", ["Hyderabadi Chicken Biryani", "Veg Dum Biryani", "Paneer Butter Masala", "Rasmalai", "Chocolate Brownie"]),
    "unwell": (r"sick|unwell|fever|upset stomach|bimar", ["Millet Khichdi", "Idli Sambar", "Rava Upma"]),
    "bored or adventurous": (r"bored|adventur\w*|something new|something different", ["Chettinad Chicken", "Schezwan Fried Rice", "Dabeli", "Crab Masala"]),
    "health-minded": (r"healthy|gym|workout", ["Quinoa Salad", "Sprouts Chaat", "Paneer Tikka Salad", "Grilled Chicken Bowl"]),
}


def mood_of(message: str) -> str | None:
    return next((mood for mood, (words, _) in MOODS.items() if re.search(rf"\b(?:{words})\b", message.lower())), None)


def base_name(name: str) -> str:
    return name.split(" (")[0]


def find_named(db: Session, user: User, names: list[str]) -> list[dict]:
    """The best-rated dish this user can order for each name, in the order given."""
    stmt = select(Restaurant).where(Restaurant.city == user.city, Restaurant.is_open).options(selectinload(Restaurant.dishes))
    best: dict[str, tuple[Restaurant, Dish]] = {}
    for r in db.scalars(stmt):
        for d in r.dishes:
            name = base_name(d.name)
            if name in names and (name not in best or d.rating > best[name][1].rating) and dish_out(user, r, d).can_order:
                best[name] = (r, d)
    return [
        {"dish": dish_out(user, *best[n]).model_dump(), "restaurant": restaurant_fields(user, best[n][0])["name"]}
        for n in names if n in best
    ]


# ---------- The greeting ----------

def greeting(db: Session, user: User) -> dict:
    """Written by code, so Genie never promises a dish that is not there."""
    hour = datetime.now(IST).hour
    hello = "Good morning" if hour < 12 else "Good afternoon" if hour < 17 else "Good evening"
    name = "" if user.password_hash is None else f", {user.name.split()[0]}"  # Test users have no real name.
    local = [x | {"why": f"{user.city} favourite"} for x in find_named(db, user, LOCAL[user.city])]
    past = orders.list_orders(db, user, limit=1)

    if past:
        usual = " and ".join(base_name(i.name) for i in past[0].items[:2])
        offer = f"Welcome back to Twiggy. Would you like {usual} again, or something new today?"
    elif local:
        offer = f"Welcome to Twiggy, I'm Genie. {user.city} is known for {base_name(local[0]['dish']['name'])}. Would you like that, or what are you in the mood for?"
    else:
        offer = "Welcome to Twiggy, I'm Genie. Can I take your order? What are you in the mood for?"
    return {"text": f"{hello}{name}! {offer}", "dishes": local}


def ideas_for_model(db: Session, user: User, message: str) -> list[str]:
    """Names only. The model still has to search, so prices always come from a tool."""
    def names(wanted):
        return ", ".join(base_name(x["dish"]["name"]) for x in find_named(db, user, wanted))

    lines = [f"{user.city} favourites on the menu now: {names(LOCAL[user.city]) or 'none'}."]
    if mood := mood_of(message):
        lines.append(f"The user sounds {mood}. Dishes that suit this: {names(MOODS[mood][1]) or 'none'}.")
    return lines
