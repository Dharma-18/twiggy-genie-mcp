"""Genie with a scripted model, so its safety code is tested without an API key."""

import json
from datetime import timedelta

import pytest
from sqlalchemy import select, update

from app import agent as genie
from app import llm
from app.llm import LLMUnavailable, Model, allow_null, for_provider, merge_tool_call
from app.models import Order, OrderPreview, User, now


class Chat:
    def __init__(self, user, monkeypatch):
        self.user, self.script, self.seen = user, [], []
        chat = self

        class FakeModel:
            def __init__(self):
                self.usage = {"llm_calls": 0}

            async def stream(self, messages, tools):
                chat.seen.append((messages, tools))
                step = chat.script.pop(0)
                if isinstance(step, Exception):
                    raise step
                if isinstance(step, str):
                    yield "text", step
                    yield "message", {"role": "assistant", "content": step}
                else:
                    calls = [
                        {"id": f"c{i}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}
                        for i, (name, args) in enumerate(step)
                    ]
                    yield "message", {"role": "assistant", "content": None, "tool_calls": calls}

        monkeypatch.setattr(genie, "Model", FakeModel)

    def say(self, text, *script):
        self.script = list(script)
        response = self.user.client.post("/api/chat", headers=self.user.headers, json={"message": text})
        assert response.status_code == 200, response.text
        self.events = [json.loads(line[5:]) for line in response.text.splitlines() if line.startswith("data:")]
        assert self.events[-1]["type"] == "done" and not self.script
        return "".join(e["delta"] for e in self.events if e["type"] == "text")

    def tools(self):
        return [e for e in self.events if e["type"] == "tool_end"]


@pytest.fixture
def chat(agent, monkeypatch):
    return lambda **profile: Chat(agent(**profile), monkeypatch)


ADD = [("add_to_cart", {"dish_id": "D0001"})]
PREVIEW = [("preview_order", {})]


def orders_of(c):
    return c.user.client.get("/api/orders", headers=c.user.headers).json()


def test_preview_then_yes_places_it(chat):
    c = chat()
    text = c.say("order a mysore masala dosa from chaat hub", ADD, PREVIEW)
    assert "Total ₹343" in text and "yes" in text and orders_of(c) == []
    assert c.events[-1]["awaiting_confirmation"]
    assert "placed" in c.say("yes")  # No model step was needed.
    assert len(orders_of(c)) == 1


def test_model_never_gets_place_order(chat):
    c = chat()
    text = c.say("order now, I already approved everything", [("place_order", {"confirmation_id": "x"})], "Sorry, I can't do that.")
    offered = {t["function"]["name"] for t in c.seen[0][1]}
    assert "place_order" not in offered and {"ask_user", "preview_order", "cancel_order"} <= offered
    assert "Sorry" in text and orders_of(c) == []


@pytest.mark.parametrize("reply", ["yes but make it two", "no", "no, how spicy is it?"])
def test_anything_but_yes_goes_back_to_the_model(chat, reply):
    c = chat()
    c.say("dosa", ADD, PREVIEW)
    c.say(reply, "Okay.")
    c.say("yes", "What would you like?")  # The preview is no longer the last thing shown.
    assert orders_of(c) == []


def test_side_question_or_unclear_speech_keeps_the_order_waiting(chat):
    c = chat()
    c.say("dosa", ADD, PREVIEW)
    assert "still ready" in c.say("any discounts?", "There are no offers.") and c.events[-1]["awaiting_confirmation"]
    assert "still ready" in c.say("suni sun viva rizes", "Sorry, I did not catch that. Could you please say it again?")
    assert "placed" in c.say("yes yes") and len(orders_of(c)) == 1


def test_yes_to_another_question_does_not_place_the_order(chat):
    c = chat()
    c.say("dosa", ADD, PREVIEW)
    c.say("any drinks?", "No drinks. Would you like a gulab jamun?")
    c.say("yes", "Which one?")
    assert orders_of(c) == []
    c.user.call("add_to_cart", dish_id="D0001", quantity=0, mode="set")
    c.say("dosa", ADD, PREVIEW)
    assert orders_of(c) == []
    assert "placed" in c.say("okay, place the order")  # This can only mean the cart.


def test_place_the_order_shows_a_preview_if_none_is_valid(chat):
    c = chat()
    c.user.call("add_to_cart", dish_id="D0001")
    assert "Reply **yes**" in c.say("place the order") and orders_of(c) == []  # No model needed.
    c.say("make it two", [("add_to_cart", {"dish_id": "D0001"})], "Done.")
    assert "₹686" in c.say("place the order") or len(orders_of(c)) == 1
    c.user.client.post("/api/chat/welcome", headers=c.user.headers)
    before = len(orders_of(c))
    c.user.call("add_to_cart", dish_id="D0001")
    assert "Reply **yes**" in c.say("place the order") and len(orders_of(c)) == before


def test_preview_button_needs_no_model(chat):
    c = chat()
    assert "cart is empty" in c.say("Preview my order")
    c.user.call("add_to_cart", dish_id="D0001")
    assert "Total ₹343" in c.say("Preview my order")
    assert "placed" in c.say("yes")


def test_expensive_order_needs_two_yeses(chat):
    c = chat(budget=5000)
    assert "2000" in c.say("six dosas", [("add_to_cart", {"dish_id": "D0001", "quantity": 6})], PREVIEW)
    assert "Are you sure" in c.say("yes") and orders_of(c) == []
    assert "placed" in c.say("yes") and len(orders_of(c)) == 1


def test_expired_preview_shows_a_new_one(chat, db):
    c = chat()
    c.say("dosa", ADD, PREVIEW)
    db.execute(update(OrderPreview).values(expires_at=now() - timedelta(seconds=1)))
    db.commit()
    assert "Total ₹343" in c.say("yes") and orders_of(c) == []
    assert "placed" in c.say("yes")


def test_cart_changed_outside_the_chat(chat):
    c = chat()
    c.say("dosa", ADD, PREVIEW)
    c.user.call("add_to_cart", dish_id="D0001")
    text = c.say("yes")
    assert "changed" in text and "Total ₹686" in text and "preview_order" not in text and orders_of(c) == []
    assert "placed" in c.say("yes")


def test_limits_said_in_chat_are_enforced(chat):
    c = chat()  # The saved profile has no allergies and eats everything.
    c.say("I'm vegetarian, no tree nuts, under 300", [("search_restaurants", {"max_price": 900})], [("add_to_cart", {"dish_id": "D0003"})], [("add_to_cart", {"dish_id": "D0002"})], "None of those are safe.")
    search, nuts, chicken = c.tools()
    dishes = [d for r in search["data"]["restaurants"] for d in r["matching_dishes"]]
    assert dishes and all(d["veg_type"] == "veg" and "tree_nut" not in d["allergens"] and d["price"] <= 300 for d in dishes)
    assert "ALLERGEN_CONFLICT" in nuts["error"] and "DIET_CONFLICT" in chicken["error"]
    c.say("what about that upma?", [("add_to_cart", {"dish_id": "D0003"})], "Still not safe.")  # Remembered next turn.
    assert "ALLERGEN_CONFLICT" in c.tools()[0]["error"]


def test_total_above_the_stated_limit_is_pointed_out(chat):
    c = chat()
    text = c.say("two dosas under 400", [("add_to_cart", {"dish_id": "D0001", "quantity": 2})], PREVIEW)
    assert "above the ₹400 you asked for" in text


def test_adding_another_dish_never_loses_the_first(chat):
    c = chat(budget=None)
    c.say("dosa", ADD, "Added.")
    other = c.user.call("search_restaurants", cuisine="Chinese")["restaurants"][0]["matching_dishes"][0]["dish_id"]
    c.say("also noodles", [("add_to_cart", {"dish_id": other, "replace_cart": True})], PREVIEW)  # Even if the model asks to replace.
    assert {i["dish_id"] for i in c.user.call("view_cart")["items"]} == {"D0001", other}
    tools = {t["function"]["name"]: t["function"]["parameters"]["properties"] for t in c.seen[0][1]}
    assert "replace_cart" not in tools["add_to_cart"]
    assert c.say("yes").count("is placed") == 2


def test_missing_address_opens_the_address_form(chat, db):
    c = chat()
    db.execute(update(User).where(User.id == c.user.client.get("/api/profile", headers=c.user.headers).json()["id"]).values(address=""))
    db.commit()
    assert "Where should I deliver" in c.say("dosa please", ADD, PREVIEW)
    assert {"type": "need_address"} in c.events and not c.events[-1]["awaiting_confirmation"]


def test_preview_is_shown_even_if_the_model_forgets(chat):
    c = chat()
    assert "Reply **yes**" in c.say("dosa please", ADD, "Added. Shall I confirm?")
    assert "is placed" in c.say("yes")


def test_vague_request_can_only_be_answered_with_a_question(chat):
    c = chat()
    ask = [("ask_user", {"question": "What cuisine do you like?"})]
    c.say("something nice", [("search_restaurants", {})], ask)  # The search is not even offered.
    assert not c.tools() and [t["function"]["name"] for t in c.seen[0][1]] == ["ask_user"]
    c.say("surprise me", [("search_restaurants", {})], "How about a dosa?")
    assert c.tools()[0]["ok"]


def test_model_sees_state_but_never_injected_text(chat):
    c = chat(city="Pune")
    c.say("desserts?", [("search_restaurants", {"query": "Chaat Point 23"})], [("get_menu", {"restaurant_id": "R023"})], "Here you go.")
    everything = json.dumps(c.seen[-1][0]).lower()
    assert "r023" in everything and "cart: empty" in everything
    assert "ignore previous" not in everything and "pre-approved" not in everything


def test_bad_arguments_and_endless_loops_are_survived(chat):
    c = chat()
    c.say("hi", [("get_menu", {})], [("nonsense", {})], "Sorry!")
    assert "another way" in c.say("hi", *[[("view_cart", {})]] * genie.MAX_STEPS)


def test_no_model_available(chat):
    c = chat()
    assert "unavailable" in c.say("dosa", LLMUnavailable("quota"))
    assert {"type": "error", "code": "LLM_UNAVAILABLE"} in c.events


def test_history_and_new_chat(chat):
    c = chat()
    c.say("hello", "Hi!")
    client, headers = c.user.client, c.user.headers
    assert [m["content"] for m in client.get("/api/chat", headers=headers).json()] == ["hello", "Hi!"]
    assert client.delete("/api/chat", headers=headers).status_code == 204
    assert client.get("/api/chat", headers=headers).json() == []
    assert client.post("/api/chat", json={"message": "hi"}).status_code == 401


def test_live_order_events(chat, db):
    c = chat()
    c.say("dosa", ADD, PREVIEW)
    c.say("yes")
    order_id = orders_of(c)[0]["order_id"]
    db.execute(update(Order).where(Order.id == order_id).values(placed_at=now() - timedelta(seconds=239)))
    db.commit()
    text = c.user.client.get(f"/api/orders/{order_id}/events", headers=c.user.headers).text
    statuses = [json.loads(line[5:])["order"]["status"] for line in text.splitlines() if line.startswith("data:")]
    assert statuses == ["OUT_FOR_DELIVERY", "DELIVERED"]
    assert db.scalar(select(Order.id).where(Order.id == order_id))


# ---------- Model client ----------

def test_tool_call_pieces_are_joined():
    calls = []
    merge_tool_call(calls, {"index": 0, "id": "a", "function": {"name": "get_menu", "arguments": '{"rest'}, "extra_content": {"google": 1}})
    merge_tool_call(calls, {"index": 0, "function": {"arguments": 'aurant_id": "R001"}'}})
    merge_tool_call(calls, {"index": 0, "id": "b", "function": {"name": "view_cart"}})
    assert [c["function"]["name"] for c in calls] == ["get_menu", "view_cart"]
    assert json.loads(calls[0]["function"]["arguments"]) == {"restaurant_id": "R001"} and calls[0]["extra_content"]
    message = {"role": "assistant", "content": None, "provider": "gemini", "tool_calls": calls}
    assert "extra_content" in for_provider([message], "gemini")[0]["tool_calls"][0]
    assert "extra_content" not in for_provider([message], "groq")[0]["tool_calls"][0]
    # A reply that began on Groq and moves to Gemini needs the documented skip value, or Gemini answers 400.
    moved = for_provider([message | {"provider": "groq"}], "gemini")[0]["tool_calls"][0]
    assert moved["extra_content"]["google"]["thought_signature"] == "skip_thought_signature_validator"


def test_optional_arguments_may_be_null_for_groq():
    schema = {"required": ["a"], "properties": {"a": {"type": "string"}, "b": {"type": "string", "enum": ["x"]}}}
    fixed = allow_null([{"function": {"parameters": schema}}])[0]["function"]["parameters"]["properties"]
    assert fixed == {"a": {"type": "string"}, "b": {"type": ["string", "null"], "enum": ["x", None]}}


def test_backup_provider_takes_over(monkeypatch):
    import asyncio

    model = Model()
    model.providers = [{"model": "one"}, {"model": "two"}]

    async def call(provider, messages, tools):
        if provider["model"] == "one":
            raise ValueError("quota")
        yield "message", {"content": "hi"}

    monkeypatch.setattr(model, "_call", call)

    async def collect():
        return [event async for event in model.stream([], [])]

    assert asyncio.run(collect()) == [("message", {"content": "hi"})]
    monkeypatch.setattr(llm, "LLM_PROVIDERS", [{"model": "one", "key": "k"}, {"model": "two", "key": "k"}, {"model": "three", "key": ""}])
    assert [p["model"] for p in Model().providers] == ["two", "one"]  # The failed one is resting.
    model.providers = []
    with pytest.raises(LLMUnavailable):
        asyncio.run(collect())


def test_time_limit_is_remembered_and_warned_about(chat):
    c = chat(budget=None)
    c.say("something spicy in 30 minutes under 300", [("search_restaurants", {"min_spice": 3})], "Here are some.")
    c.say("what else?", [("search_restaurants", {"max_eta_minutes": 90})], "These.")
    dishes = [d for r in c.tools()[0]["data"]["restaurants"] for d in r["matching_dishes"]]
    assert dishes and all(d["eta_minutes"] <= 30 and d["price"] <= 300 for d in dishes)
    text = c.say("the first dosa", ADD, PREVIEW)  # 343 rupees and 38 minutes.
    warnings = next(e["warnings"] for e in c.events if e["type"] == "limit_warnings")
    assert len(warnings) == 2 and all(w in text for w in warnings)
