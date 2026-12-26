"""Preview, place, track and cancel orders.

The confirmation id is enforced here, in code: an LLM can be talked into
skipping a step in its prompt, but it cannot invent a row in this database.
"""

import hashlib
import json
from datetime import datetime, timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from .cart import by_restaurant, cart_out, cart_problems, load_items, lock_user, raise_first
from .config import CANCELLABLE, CONFIRMATION_MINUTES, ORDER_TIMELINE
from .errors import ServiceError
from .guardrails import spending_warnings
from .models import CartItem, Order, OrderPreview, User, now
from .schemas import OrderOut, PlaceOrderOut, PreviewOut, StatusEvent


# ---------- Confirmation ----------

def fingerprint(user: User, items: list[CartItem]) -> str:
    """Hash of everything the user agrees to: dishes, quantities, prices, address."""
    agreed = [user.address, user.lat, user.lng, [[i.dish_id, i.quantity, i.dish.price] for i in items]]
    return hashlib.sha256(json.dumps(agreed).encode()).hexdigest()


def new_preview(db: Session, user: User, items: list[CartItem], is_reconfirmation: bool = False) -> OrderPreview:
    preview = OrderPreview(
        user_id=user.id, fingerprint=fingerprint(user, items), is_reconfirmation=is_reconfirmation,
        expires_at=now() + timedelta(minutes=CONFIRMATION_MINUTES),
    )
    db.add(preview)
    db.flush()
    return preview


def preview(db: Session, user_id: str) -> PreviewOut:
    user = lock_user(db, user_id)
    items = load_items(db, user)
    raise_first(cart_problems(user, items))
    if not user.address:
        raise ServiceError("ADDRESS_MISSING", "This user has no delivery address yet. Ask them to add one to their Twiggy profile.", 409)
    cart = cart_out(user, items)
    warnings = spending_warnings(cart.total, user.budget)
    row = new_preview(db, user, items)
    db.commit()
    next_step = "Show this preview to the user and wait for a clear yes before calling place_order."
    if warnings:
        next_step += " Point out the warnings. place_order will then ask for a second confirmation."
    return PreviewOut(
        confirmation_id=row.id, expires_at=row.expires_at, cart=cart, delivery_address=user.address,
        warnings=warnings, needs_second_confirmation=bool(warnings), next_step=next_step,
    )


def place(db: Session, user_id: str, confirmation_id: str) -> PlaceOrderOut:
    user = lock_user(db, user_id)
    row = db.scalar(select(OrderPreview).where(OrderPreview.id == confirmation_id, OrderPreview.user_id == user.id))
    if row is None:  # Same answer for a made-up id and for someone else's.
        raise ServiceError("CONFIRMATION_INVALID", "Unknown confirmation id. Call preview_order first.", 409)
    if row.used_at is not None:
        raise ServiceError("CONFIRMATION_USED", "This confirmation id was already used. Call preview_order again.", 409)
    if row.expires_at <= now():
        raise ServiceError("CONFIRMATION_EXPIRED", "This confirmation id has expired. Call preview_order again.", 409)

    items = load_items(db, user)
    raise_first(cart_problems(user, items))
    if fingerprint(user, items) != row.fingerprint:
        raise ServiceError("CART_CHANGED", "The cart, prices or address changed after the preview. Call preview_order again.", 409)

    # Claim the id. The WHERE makes this atomic: of two simultaneous calls, one wins.
    claimed = db.execute(
        update(OrderPreview).where(OrderPreview.id == row.id, OrderPreview.used_at.is_(None)).values(used_at=now())
    )
    if claimed.rowcount != 1:
        raise ServiceError("CONFIRMATION_USED", "This confirmation id was already used.", 409)

    cart = cart_out(user, items)
    warnings = spending_warnings(cart.total, user.budget)
    if warnings and not row.is_reconfirmation:
        second = new_preview(db, user, items, is_reconfirmation=True)
        db.commit()
        return PlaceOrderOut(
            result="second_confirmation_required", confirmation_id=second.id, warnings=warnings,
            message="NOT placed yet. Tell the user about the warnings and ask again. Only after a second clear yes, call place_order with this new confirmation_id.",
        )

    # One yes covers the whole cart, but each restaurant cooks and delivers its own order.
    placed = []
    for group in by_restaurant(items):
        part = cart_out(user, group)
        if placed:  # An id can belong to one order only, so further orders get their own, already used.
            row = new_preview(db, user, items, is_reconfirmation=row.is_reconfirmation)
            row.used_at = now()
        order = Order(
            user_id=user.id, restaurant_id=part.restaurant_id, confirmation_id=row.id,
            items=[line.model_dump() for line in part.items], total=part.total,
            address=user.address, eta_minutes=part.eta_minutes,
        )
        db.add(order)
        placed.append(order)
    db.execute(delete(CartItem).where(CartItem.user_id == user.id))
    db.commit()
    done = [order_out(order) for order in placed]
    return PlaceOrderOut(result="placed", order=done[0], orders=done, message="Order placed. Payment is simulated.")


# ---------- Lifecycle ----------

def history_at(order: Order, moment: datetime) -> list[StatusEvent]:
    """The simulator: an order's history is a pure function of time.

    Nothing runs in the background, so a server restart or sleep cannot lose
    or delay a status change.
    """
    end = order.cancelled_at or moment
    events = [
        StatusEvent(status=status, at=order.placed_at + timedelta(seconds=seconds))
        for status, seconds in ORDER_TIMELINE
        if seconds == 0 or order.placed_at + timedelta(seconds=seconds) <= end
    ]
    if order.cancelled_at:
        events.append(StatusEvent(status="CANCELLED", at=order.cancelled_at))
    return events


def order_out(order: Order) -> OrderOut:
    history = history_at(order, now())
    status = history[-1].status
    return OrderOut(
        order_id=order.id, status=status, restaurant_id=order.restaurant_id,
        restaurant_name=order.restaurant.name, items=order.items, total=order.total,
        delivery_address=order.address, eta_minutes=order.eta_minutes, placed_at=order.placed_at,
        can_cancel=status in CANCELLABLE, history=history,
    )


def list_orders(db: Session, user: User, limit: int = 20) -> list[OrderOut]:
    stmt = select(Order).where(Order.user_id == user.id).order_by(Order.placed_at.desc()).limit(limit)
    return [order_out(o) for o in db.scalars(stmt)]


def find(db: Session, user_id: str, order_id: str | None, lock: bool = False) -> Order:
    """Only ever looks inside this user's orders. No id means the latest one."""
    stmt = select(Order).where(Order.user_id == user_id).order_by(Order.placed_at.desc()).limit(1)
    if order_id:
        stmt = stmt.where(Order.id == order_id)
    if lock:
        stmt = stmt.with_for_update()
    order = db.scalar(stmt)
    if order is None:
        raise ServiceError("ORDER_NOT_FOUND", "No such order for this user.", 404)
    return order


def seconds_to_next_status(order: OrderOut) -> float | None:
    """How long until the simulator's next step. None once the order is finished."""
    if order.status in ("DELIVERED", "CANCELLED"):
        return None
    elapsed = (now() - order.placed_at).total_seconds()
    return min(max(seconds - elapsed, 0) for _, seconds in ORDER_TIMELINE if seconds > elapsed)


def track(db: Session, user_id: str, order_id: str | None = None) -> OrderOut:
    return order_out(find(db, user_id, order_id))


def cancel(db: Session, user_id: str, order_id: str) -> OrderOut:
    order = find(db, user_id, order_id, lock=True)
    status = order_out(order).status
    if status not in CANCELLABLE:
        raise ServiceError("CANNOT_CANCEL", f"The order is {status}. Orders can only be cancelled before preparation starts.", 409)
    order.cancelled_at = now()
    db.commit()
    return order_out(order)
