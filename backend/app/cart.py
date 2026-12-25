"""The cart: one per user. It may hold dishes from several restaurants; each becomes its own order."""

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, joinedload

from .catalog import eta_minutes
from .config import MAX_QUANTITY
from .errors import ServiceError
from .guardrails import dish_problems, normalize_allergens, request_problems
from .models import CartItem, Dish, Restaurant, User
from .schemas import CartOut, LineItem


def lock_user(db: Session, user_id: str) -> User:
    """Lock the user's row so two requests cannot change one cart at once.

    populate_existing re-reads the profile, so guardrails never use a stale one.
    """
    return db.get(User, user_id, with_for_update=True, populate_existing=True)


def load_items(db: Session, user: User) -> list[CartItem]:
    stmt = (
        select(CartItem).where(CartItem.user_id == user.id).order_by(CartItem.dish_id)
        .options(joinedload(CartItem.dish).joinedload(Dish.restaurant))
    )
    return list(db.scalars(stmt))


def by_restaurant(items: list[CartItem]) -> list[list[CartItem]]:
    groups: dict[str, list[CartItem]] = {}
    for item in items:
        groups.setdefault(item.dish.restaurant_id, []).append(item)
    return list(groups.values())


def restaurant_problems(user: User, r: Restaurant) -> list[str]:
    problems = []
    if not r.is_open:
        problems.append(f"RESTAURANT_CLOSED: {r.name} is closed and cannot take orders")
    if r.city != user.city:
        problems.append(f"OUT_OF_AREA: {r.name} is in {r.city} and does not deliver to {user.city}")
    return problems


def cart_problems(user: User, items: list[CartItem]) -> list[str]:
    """Every rule again on the whole cart: the profile or a restaurant may have changed."""
    if not items:
        return ["CART_EMPTY: the cart is empty"]
    problems = []
    for group in by_restaurant(items):
        problems += restaurant_problems(user, group[0].dish.restaurant)
    for item in items:
        problems += [f"{p} ({item.dish.name})" for p in dish_problems(item.dish, user.diet, user.allergens)]
    return problems


def cart_out(user: User, items: list[CartItem]) -> CartOut:
    groups = by_restaurant(items)
    restaurants = [group[0].dish.restaurant for group in groups]
    lines = [
        LineItem(dish_id=i.dish_id, name=i.dish.name, quantity=i.quantity,
                 unit_price=i.dish.price, line_total=i.dish.price * i.quantity,
                 restaurant_id=i.dish.restaurant_id, restaurant_name=i.dish.restaurant.name)
        for group in groups for i in group
    ]
    return CartOut(
        restaurant_id=restaurants[0].id if restaurants else None,
        restaurant_name=" and ".join(r.name for r in restaurants) or None,
        items=lines,
        total=sum(line.line_total for line in lines),
        # Everything cooks in parallel, so the slowest dish and restaurant decide.
        eta_minutes=max((eta_minutes(user, i.dish.restaurant, i.dish.prep_minutes) for i in items), default=None),
        problems=cart_problems(user, items) if items else [],
    )


def view(db: Session, user: User) -> CartOut:
    return cart_out(user, load_items(db, user))


def raise_first(problems: list[str]) -> None:
    """Turn 'CODE: text' problems into one error that lists them all."""
    if problems:
        code = problems[0].split(": ")[0]
        raise ServiceError(code, "; ".join(p.split(": ", 1)[1] for p in problems) + ".", 409)


def add(
    db: Session, user_id: str, dish_id: str, quantity: int = 1, mode: str = "add", replace_cart: bool = False,
    diet: str | None = None, exclude_allergens: list[str] | None = None,
) -> CartOut:
    """mode 'add' increases the quantity, 'set' makes it exact, and 'set' to 0 removes the dish."""
    user = lock_user(db, user_id)
    dish = db.get(Dish, dish_id.strip().upper())
    if dish is None:
        raise ServiceError("DISH_NOT_FOUND", f"No dish with id {dish_id}.", 404)
    if quantity < 0 or (mode == "add" and quantity == 0):
        raise ServiceError("INVALID_QUANTITY", "Quantity must be at least 1. Use mode 'set' with 0 to remove a dish.")

    items = load_items(db, user)
    current = next((i for i in items if i.dish_id == dish.id), None)

    if mode == "set" and quantity == 0:  # Removing is always allowed.
        if current:
            db.delete(current)
        db.commit()
        return view(db, user)

    avoid = normalize_allergens(exclude_allergens or [])
    raise_first(restaurant_problems(user, dish.restaurant) + request_problems(dish, user, diet, avoid))

    if replace_cart:
        db.execute(delete(CartItem).where(CartItem.user_id == user.id))
        current = None

    new_quantity = quantity + (current.quantity if current and mode == "add" else 0)
    if new_quantity > MAX_QUANTITY:
        raise ServiceError("INVALID_QUANTITY", f"At most {MAX_QUANTITY} of one dish per order.")
    if current:
        current.quantity = new_quantity
    else:
        db.add(CartItem(user_id=user.id, dish_id=dish.id, quantity=new_quantity))
    db.commit()
    return view(db, user)
