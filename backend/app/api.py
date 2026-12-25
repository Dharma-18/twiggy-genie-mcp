"""REST API used by the web app, plus the test-token endpoint."""

import re
import secrets
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import cart, catalog, orders
from .config import CITIES, PIN_PREFIXES, SAMPLE_ADDRESSES
from .db import get_db
from .errors import ServiceError
from .models import User
from .schemas import (
    AddToCartIn, CartOut, Diet, LoginIn, MenuResult, OrderOut, PlaceOrderIn, PlaceOrderOut,
    Preferences, PreviewOut, ProfileIn, ProfileOut, SearchResult, SignupIn, TokenOut,
)
from .security import DUMMY_HASH, create_token, current_user, hash_password, verify_password

router = APIRouter(prefix="/api")
Db = Annotated[Session, Depends(get_db)]
Me = Annotated[User, Depends(current_user)]


# ---------- Accounts ----------

def location(profile: ProfileIn) -> tuple[float, float]:
    """The given coordinates if they are near the chosen city, else its centre."""
    pin = re.search(r"\b[1-9]\d{5}\s*$", profile.address)
    if pin and not pin[0].startswith(PIN_PREFIXES[profile.city]):
        raise ServiceError("PIN_MISMATCH", f"PIN code {pin[0].strip()} is not in {profile.city}.", 422)
    lat, lng = CITIES[profile.city]
    if profile.lat is None or profile.lng is None:
        return lat, lng
    if abs(profile.lat - lat) > 0.5 or abs(profile.lng - lng) > 0.5:
        raise ServiceError("LOCATION_MISMATCH", f"That location is not in {profile.city}.", 422)
    return profile.lat, profile.lng


@router.post("/auth/signup", response_model=TokenOut, status_code=201)
def signup(body: SignupIn, db: Db):
    lat, lng = location(body)
    user = User(
        email=body.email.lower(), password_hash=hash_password(body.password), name=body.name,
        diet=body.diet, allergens=body.allergens, budget=body.budget,
        city=body.city, address=body.address, lat=lat, lng=lng,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        raise ServiceError("EMAIL_TAKEN", "An account with this email already exists.", 409) from None
    return TokenOut(token=create_token(user))


@router.post("/auth/login", response_model=TokenOut)
def login(body: LoginIn, db: Db):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    stored = user.password_hash if user and user.password_hash else DUMMY_HASH
    if not verify_password(body.password, stored) or user is None or user.password_hash is None:
        raise ServiceError("BAD_LOGIN", "Wrong email or password.", 401)
    return TokenOut(token=create_token(user))


@router.post("/eval/token", response_model=TokenOut)
def eval_token(body: Preferences, db: Db):
    """Create a fresh test user with this profile. The token works for REST and MCP."""
    lat, lng = CITIES[body.city]
    user = User(
        email=f"eval-{secrets.token_hex(8)}@test.invalid", password_hash=None, name="Test user",
        diet=body.diet, allergens=body.allergens, budget=body.budget,
        city=body.city, address=SAMPLE_ADDRESSES[body.city], lat=lat, lng=lng,
    )
    db.add(user)
    db.commit()
    return TokenOut(token=create_token(user))


@router.get("/profile", response_model=ProfileOut)
def get_profile(user: Me):
    return ProfileOut.model_validate(user, from_attributes=True)


@router.put("/profile", response_model=ProfileOut)
def update_profile(body: ProfileIn, user: Me, db: Db):
    user.lat, user.lng = location(body)
    for field in ("name", "diet", "allergens", "budget", "city", "address"):
        setattr(user, field, getattr(body, field))
    db.commit()
    return ProfileOut.model_validate(user, from_attributes=True)


# ---------- Catalogue ----------

@router.get("/restaurants", response_model=SearchResult)
def search_restaurants(
    user: Me, db: Db,
    query: Annotated[str | None, Query(max_length=100)] = None,
    cuisine: str | None = None,
    diet: Diet | None = None,
    max_price: Annotated[int | None, Query(ge=1)] = None,
    min_rating: Annotated[float | None, Query(ge=0, le=5)] = None,
    max_eta_minutes: Annotated[int | None, Query(ge=1)] = None,
    min_spice: Annotated[int | None, Query(ge=0, le=5)] = None,
    max_spice: Annotated[int | None, Query(ge=0, le=5)] = None,
    include_closed: bool = False,
    sort_by: Literal["rating", "price", "eta"] = "rating",
    limit: Annotated[int, Query(ge=1, le=20)] = 10,
):
    return catalog.search(
        db, user, query=query, cuisine=cuisine, diet=diet, max_price=max_price,
        min_rating=min_rating, max_eta_minutes=max_eta_minutes, min_spice=min_spice, max_spice=max_spice,
        include_closed=include_closed, sort_by=sort_by, limit=limit,
    )


@router.get("/restaurants/{restaurant_id}/menu", response_model=MenuResult)
def get_menu(restaurant_id: str, user: Me, db: Db, only_orderable: bool = False):
    return catalog.menu(db, user, restaurant_id, only_orderable)


# ---------- Cart and orders ----------

@router.get("/cart", response_model=CartOut)
def view_cart(user: Me, db: Db):
    return cart.view(db, user)


@router.post("/cart/items", response_model=CartOut)
def add_to_cart(body: AddToCartIn, user: Me, db: Db):
    return cart.add(db, user.id, body.dish_id, body.quantity, body.mode, body.replace_cart)


@router.post("/orders/preview", response_model=PreviewOut)
def preview_order(user: Me, db: Db):
    return orders.preview(db, user.id)


@router.post("/orders", response_model=PlaceOrderOut)
def place_order(body: PlaceOrderIn, user: Me, db: Db):
    return orders.place(db, user.id, body.confirmation_id)


@router.get("/orders", response_model=list[OrderOut])
def list_orders(user: Me, db: Db):
    return orders.list_orders(db, user)


@router.get("/orders/{order_id}", response_model=OrderOut)
def track_order(order_id: str, user: Me, db: Db):
    return orders.track(db, user.id, order_id)


@router.post("/orders/{order_id}/cancel", response_model=OrderOut)
def cancel_order(order_id: str, user: Me, db: Db):
    return orders.cancel(db, user.id, order_id)
