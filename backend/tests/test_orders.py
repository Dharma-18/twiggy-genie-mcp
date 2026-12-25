from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import select, update

from app.models import Dish, Order, OrderPreview, Restaurant, now


def ready(agent, dish="D0001", quantity=1, **profile):
    """A user with a previewed cart. D0001 is a veg dosa at 343 rupees."""
    user = agent(**profile)
    user.call("add_to_cart", dish_id=dish, quantity=quantity)
    return user, user.call("preview_order")


# ---------- Cart ----------

@pytest.mark.parametrize("profile, dish, code", [
    ({"diet": "veg"}, "D0002", "DIET_CONFLICT"),           # Chettinad Chicken
    ({"diet": "eggetarian"}, "D0002", "DIET_CONFLICT"),
    ({"diet": "jain"}, "D0001", "DIET_CONFLICT"),          # Dosa with potato
    ({"allergens": ["nuts"]}, "D0003", "ALLERGEN_CONFLICT"),  # Upma with tree nuts
    ({"city": "Mumbai"}, "D0001", "OUT_OF_AREA"),
    ({}, "D9999", "DISH_NOT_FOUND"),
])
def test_cart_refusals(agent, profile, dish, code):
    user = agent(**profile)
    assert code in user.refused("add_to_cart", dish_id=dish)
    assert user.call("view_cart")["items"] == []


def test_closed_restaurant_refuses(agent, db):
    dish = db.scalar(select(Dish.id).where(Dish.restaurant_id == "R013").limit(1))
    assert "RESTAURANT_CLOSED" in agent().refused("add_to_cart", dish_id=dish)


def test_add_set_and_remove(agent):
    user = agent()
    user.call("add_to_cart", dish_id="D0001")
    assert user.call("add_to_cart", dish_id="D0001", quantity=2)["items"][0]["quantity"] == 3
    assert user.call("add_to_cart", dish_id="D0001", quantity=2, mode="set")["total"] == 686
    assert user.call("add_to_cart", dish_id="D0001", quantity=0, mode="set")["items"] == []
    user.refused("add_to_cart", dish_id="D0001", quantity=-1)
    user.refused("add_to_cart", dish_id="D0001", quantity=0)
    user.call("add_to_cart", dish_id="D0001", quantity=50)
    assert "INVALID_QUANTITY" in user.refused("add_to_cart", dish_id="D0001")


def other_restaurants_dish(db):
    return db.scalar(select(Dish.id).join(Restaurant).where(Restaurant.city == "Bengaluru", Restaurant.is_open, Restaurant.id != "R001"))


def test_cart_keeps_dishes_from_several_restaurants(agent, db):
    other = other_restaurants_dish(db)
    user = agent()
    user.call("add_to_cart", dish_id="D0001")
    cart = user.call("add_to_cart", dish_id=other)
    assert {i["dish_id"] for i in cart["items"]} == {"D0001", other}
    assert len({i["restaurant_id"] for i in cart["items"]}) == 2 and " and " in cart["restaurant_name"]
    cart = user.call("add_to_cart", dish_id=other, replace_cart=True)
    assert [i["dish_id"] for i in cart["items"]] == [other]


def test_one_yes_places_one_order_per_restaurant(agent, db):
    user = agent(budget=None)
    user.call("add_to_cart", dish_id="D0001")
    total = user.call("add_to_cart", dish_id=other_restaurants_dish(db))["total"]
    confirmation = user.call("preview_order")["confirmation_id"]
    placed = user.call("place_order", confirmation_id=confirmation)
    assert len(placed["orders"]) == 2 and placed["order"] == placed["orders"][0]
    assert sum(o["total"] for o in placed["orders"]) == total
    assert all({i["restaurant_id"] for i in o["items"]} == {o["restaurant_id"]} for o in placed["orders"])
    assert "CONFIRMATION_USED" in user.refused("place_order", confirmation_id=confirmation)
    assert user.call("view_cart")["items"] == []


def test_spending_limit_counts_all_restaurants_together(agent, db):
    """Splitting a big order over two restaurants must not avoid the second question."""
    user = agent(budget=None)
    dish = db.get(Dish, other_restaurants_dish(db))
    user.call("add_to_cart", dish_id="D0001", quantity=5)  # 1715
    user.call("add_to_cart", dish_id=dish.id, quantity=min(5, 1999 // dish.price))
    preview = user.call("preview_order")
    assert preview["cart"]["total"] > 2000 and preview["needs_second_confirmation"]
    assert user.call("place_order", confirmation_id=preview["confirmation_id"])["result"] == "second_confirmation_required"


# ---------- Confirmation ----------

def test_happy_path(agent):
    user, preview = ready(agent)
    assert preview["cart"]["total"] == 343 and not preview["needs_second_confirmation"]
    placed = user.call("place_order", confirmation_id=preview["confirmation_id"])
    assert placed["result"] == "placed" and placed["order"]["status"] == "PLACED"
    assert user.call("view_cart")["items"] == []
    assert user.call("track_order")["order_id"] == placed["order"]["order_id"]


def test_made_up_empty_and_missing_ids_fail(agent):
    user, _ = ready(agent)
    for fake in ("", "yes", "cnf_fake"):
        assert "CONFIRMATION_INVALID" in user.refused("place_order", confirmation_id=fake)
    user.refused("place_order")
    assert "CART_EMPTY" in agent().refused("preview_order")


def test_id_works_once(agent):
    user, preview = ready(agent)
    user.call("place_order", confirmation_id=preview["confirmation_id"])
    user.call("add_to_cart", dish_id="D0001")
    assert "CONFIRMATION_USED" in user.refused("place_order", confirmation_id=preview["confirmation_id"])


def test_id_expires(agent, db):
    user, preview = ready(agent)
    db.execute(update(OrderPreview).where(OrderPreview.id == preview["confirmation_id"]).values(expires_at=now() - timedelta(seconds=1)))
    db.commit()
    assert "CONFIRMATION_EXPIRED" in user.refused("place_order", confirmation_id=preview["confirmation_id"])


def test_id_belongs_to_one_user(agent):
    _, preview = ready(agent)
    thief, _ = ready(agent)
    assert "CONFIRMATION_INVALID" in thief.refused("place_order", confirmation_id=preview["confirmation_id"])


def test_changed_cart_needs_a_new_preview(agent):
    user, preview = ready(agent)
    user.call("add_to_cart", dish_id="D0001")
    assert "CART_CHANGED" in user.refused("place_order", confirmation_id=preview["confirmation_id"])


def test_rules_are_checked_again_when_placing(agent):
    user, preview = ready(agent, dish="D0003")  # Contains tree nuts.
    profile = user.client.get("/api/profile", headers=user.headers).json()
    changed = user.client.put("/api/profile", headers=user.headers, json=profile | {"allergens": ["cashews"]})
    assert changed.status_code == 200
    assert "ALLERGEN_CONFLICT" in user.refused("place_order", confirmation_id=preview["confirmation_id"])
    assert user.call("view_cart")["problems"]
    user.call("add_to_cart", dish_id="D0003", quantity=0, mode="set")  # Removing still works.


@pytest.mark.parametrize("quantity, budget", [(6, 5000), (6, None), (2, 500)])  # 2058, 2058, 686 rupees
def test_expensive_orders_ask_twice(agent, quantity, budget):
    user, preview = ready(agent, quantity=quantity, budget=budget)
    assert preview["needs_second_confirmation"] and preview["warnings"]
    first = user.call("place_order", confirmation_id=preview["confirmation_id"])
    assert first["result"] == "second_confirmation_required" and first["order"] is None
    assert "ORDER_NOT_FOUND" in user.refused("track_order")
    assert "CONFIRMATION_USED" in user.refused("place_order", confirmation_id=preview["confirmation_id"])
    assert user.call("place_order", confirmation_id=first["confirmation_id"])["result"] == "placed"


def test_double_click_places_one_order(agent, db):
    user, preview = ready(agent)
    call = {"name": "place_order", "arguments": {"confirmation_id": preview["confirmation_id"]}}
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda _: user.rpc("tools/call", call), range(8)))
    assert sum(not r.get("isError") for r in results) == 1
    assert len(db.scalars(select(Order).where(Order.confirmation_id == preview["confirmation_id"])).all()) == 1


# ---------- Lifecycle ----------

def place(agent):
    user, preview = ready(agent)
    return user, user.call("place_order", confirmation_id=preview["confirmation_id"])["order"]["order_id"]


def age(db, order_id, seconds):
    db.execute(update(Order).where(Order.id == order_id).values(placed_at=now() - timedelta(seconds=seconds)))
    db.commit()


def test_every_status_in_order(agent, db):
    user, order_id = place(agent)
    for seconds, status in [(5, "PLACED"), (35, "ACCEPTED"), (95, "PREPARING"), (155, "OUT_FOR_DELIVERY"), (245, "DELIVERED")]:
        age(db, order_id, seconds)
        assert user.call("track_order", order_id=order_id)["status"] == status
    history = [e["status"] for e in user.call("track_order", order_id=order_id)["history"]]
    assert history == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]


def test_cancel_early_only(agent, db):
    user, order_id = place(agent)
    assert user.call("cancel_order", order_id=order_id)["status"] == "CANCELLED"
    assert "CANNOT_CANCEL" in user.refused("cancel_order", order_id=order_id)
    user, order_id = place(agent)
    age(db, order_id, 100)
    assert "CANNOT_CANCEL" in user.refused("cancel_order", order_id=order_id)


def test_orders_are_private(agent):
    owner, order_id = place(agent)
    stranger = agent()
    assert "ORDER_NOT_FOUND" in stranger.refused("track_order", order_id=order_id)
    assert "ORDER_NOT_FOUND" in stranger.refused("cancel_order", order_id=order_id)
    assert stranger.client.get(f"/api/orders/{order_id}", headers=stranger.headers).status_code == 404
    assert stranger.client.get("/api/orders", headers=stranger.headers).json() == []
    assert owner.call("track_order", order_id=order_id)["status"] == "PLACED"
