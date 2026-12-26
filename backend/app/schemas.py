"""Typed inputs and outputs, shared by the REST API and the MCP tools."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from .config import CITIES, CITY_ALIASES
from .guardrails import DIETS, normalize_allergens, normalize_diet

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
OrderStatus = Literal["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"]


# ---------- Profile ----------

class Preferences(BaseModel):
    diet: Diet
    allergens: list[str] = Field(default_factory=list, max_length=30)
    city: str = "Bengaluru"
    budget: int | None = Field(default=None, gt=0, le=100_000, description="Default budget per order, in rupees")

    @field_validator("diet", mode="before")
    @classmethod
    def clean_diet(cls, value):
        diet = normalize_diet(value) if isinstance(value, str) else None
        if diet is None:
            raise ValueError(f"diet must be one of {', '.join(DIETS)}")
        return diet

    @field_validator("allergens", mode="before")
    @classmethod
    def allow_null_allergens(cls, value):
        return [] if value is None else value

    @field_validator("allergens")
    @classmethod
    def clean_allergens(cls, value):
        return normalize_allergens(value)

    @field_validator("city")
    @classmethod
    def clean_city(cls, value):
        key = value.strip().lower()
        city = CITY_ALIASES.get(key) or next((c for c in CITIES if c.lower() == key), None)
        if city is None:
            raise ValueError(f"city must be one of {', '.join(CITIES)}")
        return city


class ProfileIn(Preferences):
    name: str = Field(min_length=1, max_length=80)
    address: str = Field(default="", max_length=300, description="May be added later, but no order can be previewed without it")
    lat: float | None = Field(default=None, description="Leave empty to use the city centre")
    lng: float | None = None

    @field_validator("address")
    @classmethod
    def clean_address(cls, value):
        value = value.strip()
        if 0 < len(value) < 3:
            raise ValueError("address is too short")
        return value


class SignupIn(ProfileIn):
    email: str = Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


class TokenOut(BaseModel):
    token: str


class ProfileOut(BaseModel):
    id: str
    email: str
    name: str
    diet: Diet
    allergens: list[str]
    budget: int | None
    city: str
    address: str
    lat: float
    lng: float


# ---------- Catalogue ----------

class DishOut(BaseModel):
    dish_id: str
    name: str
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int = Field(description="0 (mild) to 5 (very hot)")
    allergens: list[str]
    price: int = Field(description="Rupees")
    rating: float
    eta_minutes: int = Field(description="Preparation plus travel time")
    can_order: bool = Field(description="False if this dish breaks the user's diet or allergies")
    blocked_reasons: list[str] = Field(default_factory=list)


class RestaurantOut(BaseModel):
    restaurant_id: str
    name: str
    city: str
    cuisine: str
    description: str
    rating: float
    price_band: int
    open_hours: str
    is_open: bool
    distance_km: float
    delivers_to_user: bool


class RestaurantHit(RestaurantOut):
    matching_dishes: list[DishOut]


class ActiveProfile(BaseModel):
    """The rules the server is enforcing for this user."""

    diet: Diet
    allergens: list[str]
    budget: int | None
    city: str


class SearchResult(BaseModel):
    profile: ActiveProfile
    restaurants: list[RestaurantHit]
    total_restaurants: int
    hidden_dishes: dict[str, int] = Field(description="Dishes that matched but are unsafe for this user, counted by reason")
    notes: list[str]


class MenuResult(BaseModel):
    restaurant: RestaurantOut
    dishes: list[DishOut]
    notes: list[str]


# ---------- Cart and orders ----------

class LineItem(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int
    restaurant_id: str = ""  # Empty on orders saved before carts could mix restaurants.
    restaurant_name: str = ""


class CartOut(BaseModel):
    restaurant_id: str | None = Field(description="The first restaurant. Each item also names its own.")
    restaurant_name: str | None = Field(description="All restaurants in the cart, joined with 'and'")
    items: list[LineItem]
    total: int = Field(description="Rupees. There are no extra fees.")
    eta_minutes: int | None
    problems: list[str] = Field(description="Reasons this cart cannot be ordered right now")


class AddToCartIn(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=0, le=50)
    mode: Literal["add", "set"] = "add"
    replace_cart: bool = False


class PreviewOut(BaseModel):
    confirmation_id: str
    expires_at: datetime
    cart: CartOut
    delivery_address: str
    warnings: list[str]
    needs_second_confirmation: bool
    next_step: str


class PlaceOrderIn(BaseModel):
    confirmation_id: str


class StatusEvent(BaseModel):
    status: OrderStatus
    at: datetime


class OrderOut(BaseModel):
    order_id: str
    status: OrderStatus
    restaurant_id: str
    restaurant_name: str
    items: list[LineItem]
    total: int
    delivery_address: str
    eta_minutes: int
    placed_at: datetime
    can_cancel: bool
    history: list[StatusEvent]


class PlaceOrderOut(BaseModel):
    result: Literal["placed", "second_confirmation_required"]
    order: OrderOut | None = Field(default=None, description="The first of `orders`")
    orders: list[OrderOut] = Field(default_factory=list, description="One order per restaurant in the cart")
    confirmation_id: str | None = Field(default=None, description="New id, only set when a second confirmation is required")
    warnings: list[str] = Field(default_factory=list)
    message: str
