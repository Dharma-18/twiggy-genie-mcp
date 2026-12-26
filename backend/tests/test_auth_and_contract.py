import secrets
from datetime import timedelta

import jwt
import pytest

from app.config import JWT_SECRET
from app.models import now

TOOLS = {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "place_order", "track_order", "cancel_order"}


def signup_body(**changes):
    return {
        "email": f"{secrets.token_hex(6)}@example.com", "password": "correct horse", "name": "Asha",
        "address": "12 MG Road", "city": "Bengaluru", "diet": "veg", "allergens": ["peanut"], "budget": 400,
    } | changes


def test_signup_login_profile(client):
    body = signup_body()
    assert client.post("/api/auth/signup", json=body).status_code == 201
    assert client.post("/api/auth/signup", json=body | {"email": body["email"].upper()}).status_code == 409
    assert client.post("/api/auth/login", json={"email": body["email"], "password": "wrong"}).status_code == 401
    token = client.post("/api/auth/login", json={"email": body["email"], "password": body["password"]}).json()["token"]
    profile = client.get("/api/profile", headers={"Authorization": f"Bearer {token}"}).json()
    assert profile["diet"] == "veg" and profile["budget"] == 400 and "password_hash" not in profile


@pytest.mark.parametrize("changes", [{"password": "short"}, {"email": "nope"}, {"diet": "keto"}, {"city": "Paris"}, {"lat": 0, "lng": 0}])
def test_bad_signup(client, changes):
    assert client.post("/api/auth/signup", json=signup_body(**changes)).status_code == 422


def test_eval_token_contract(client):
    body = {"diet": "jain", "allergens": ["gluten"], "city": "bangalore", "budget": 500}
    first, second = (client.post("/api/eval/token", json=body).json() for _ in range(2))
    assert set(first) == {"token"}
    profiles = [client.get("/api/profile", headers={"Authorization": f"Bearer {t['token']}"}).json() for t in (first, second)]
    assert profiles[0]["id"] != profiles[1]["id"]  # A fresh user every time.
    assert profiles[0]["city"] == "Bengaluru" and profiles[0]["allergens"] == ["gluten"]


def test_every_diet_in_the_contract(client):
    for diet in ("veg", "jain", "eggetarian", "nonveg"):
        assert client.post("/api/eval/token", json={"diet": diet}).status_code == 200


def test_bad_tokens_are_rejected(client):
    expired = jwt.encode({"sub": "usr_x", "exp": now() - timedelta(minutes=1)}, JWT_SECRET, algorithm="HS256")
    forged = jwt.encode({"sub": "usr_x", "exp": now() + timedelta(days=1)}, "another-secret-of-a-decent-length", algorithm="HS256")
    for header in (None, "Bearer", "Bearer nonsense", f"Bearer {expired}", f"Bearer {forged}"):
        headers = {"Authorization": header} if header else {}
        assert client.post("/mcp", headers=headers, json={}).status_code == 401
        assert client.get("/api/cart", headers=headers).status_code == 401


def test_exactly_the_required_tools_with_schemas(agent):
    tools = agent().rpc("tools/list", {})["tools"]
    assert {t["name"] for t in tools} == TOOLS
    for tool in tools:
        assert tool["description"] and tool["inputSchema"]["type"] == "object"
        assert tool["outputSchema"]["properties"]
        assert "ctx" not in tool["inputSchema"].get("properties", {})


def test_pin_code_must_match_the_city(agent):
    user = agent()
    profile = user.client.get("/api/profile", headers=user.headers).json()
    assert profile["address"].endswith("560025")  # Test users get a realistic address too.
    wrong = user.client.put("/api/profile", headers=user.headers, json=profile | {"address": "Flat 2, Linking Road, Bengaluru 400050"})
    assert wrong.status_code == 422 and wrong.json()["error"]["code"] == "PIN_MISMATCH"
    assert user.client.put("/api/profile", headers=user.headers, json=profile | {"address": "Flat 2, 100 Feet Road, Bengaluru 560038"}).status_code == 200


def test_signup_without_address_blocks_the_preview(client):
    body = {"email": "later@example.com", "password": "a-long-password", "name": "Asha", "city": "Bengaluru", "diet": "nonveg"}
    headers = {"Authorization": f"Bearer {client.post('/api/auth/signup', json=body).json()['token']}"}
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001"}).status_code == 200
    assert client.post("/api/orders/preview", headers=headers).json()["error"]["code"] == "ADDRESS_MISSING"
    profile = client.get("/api/profile", headers=headers).json()
    assert client.put("/api/profile", headers=headers, json=profile | {"address": "x"}).status_code == 422
    client.put("/api/profile", headers=headers, json=profile | {"address": "Flat 2, 100 Feet Road, Bengaluru 560038"})
    assert client.post("/api/orders/preview", headers=headers).status_code == 200


def test_browser_clients_and_security_headers(client):
    ask = {"Origin": "https://inspector.example", "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "authorization,content-type,mcp-protocol-version"}
    for path in ("/mcp", "/api/eval/token"):
        reply = client.options(path, headers=ask)
        assert reply.status_code == 200 and reply.headers["access-control-allow-origin"] == "*"
    refused = client.post("/mcp", json={}, headers={"Origin": "https://inspector.example"})
    assert refused.status_code == 401 and refused.headers["access-control-allow-origin"] == "*"
    assert "access-control-allow-credentials" not in refused.headers
    assert refused.headers["x-content-type-options"] == "nosniff" and "content-security-policy" in refused.headers
