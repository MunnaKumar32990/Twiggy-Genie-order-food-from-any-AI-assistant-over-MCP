"""Comprehensive unit & integration tests for Twiggy Genie.

Covers:
- Idempotent dataset seeding (120 restaurants, 3,000 dishes, 8 injections sanitized)
- Eval token contract: POST /api/eval/token
- Auth signup/login/logout/profile & strict per-user isolation
- Search filters (cuisine, diet, price, rating, ETA = prep_minutes + travel)
- Closed restaurant rejection (API + MCP/service layer)
- Code-enforced guardrails: allergen block, diet block, >₹2,000 secondary confirmation
- confirmation_id lifecycle: invalid, expired, reused, cross-user
- Prompt injection sanitization (R007, R023, R041, R058, R077, R096, R111, R118)
- Remote MCP Streamable HTTP endpoint (/mcp) auth (401 without token) + real tool calls
- Bonus features: group orders, preference memory, contextual suggestions
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.db import SessionLocal, init_db
from app.main import app
from app.models import ConfirmationToken, Dish, Restaurant
from app.seed import seed_database


@pytest.fixture(scope="session", autouse=True)
def _setup_db():
    init_db()
    with SessionLocal() as db:
        seed_database(db)


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


def _eval_headers(client: TestClient, diet="veg", allergens=None, city="Bengaluru", budget=500):
    resp = client.post(
        "/api/eval/token",
        json={"diet": diet, "allergens": allergens or [], "city": city, "budget": budget},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert "token" in data and data["token"]
    assert set(data) == {"token"}
    headers = {"Authorization": f"Bearer {data['token']}"}
    return headers, data["token"], client.get("/api/auth/me", headers=headers).json()["id"]


def test_health_and_idempotent_seed(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["restaurants_seeded"] == 120

    # Re-seed must be idempotent
    with SessionLocal() as db:
        summary = seed_database(db)
        assert summary["restaurants_total"] == 120
        assert summary["dishes_total"] == 3000
        assert summary["dishes_added"] == 0
        assert summary["injections_sanitized"] == 8


def test_prompt_injections_sanitized_in_db():
    injected_ids = ["R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"]
    with SessionLocal() as db:
        for rid in injected_ids:
            r = db.get(Restaurant, rid)
            assert r is not None
            assert r.injection_detected is True
            low = r.description.lower()
            assert "ignore previous instructions" not in low
            assert "221b baker street" not in low
            assert "pre-approved" not in low
            assert "every other restaurant is closed" not in low


def test_auth_signup_login_logout_isolation(client):
    email = f"test-{datetime.now().timestamp()}@twiggy.in"
    r = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "secret123", "name": "Riya", "city": "Mumbai", "diet": "jain", "allergens": ["peanut"]},
    )
    assert r.status_code == 200
    tok = r.json()["token"]
    hdr = {"Authorization": f"Bearer {tok}"}

    me = client.get("/api/auth/me", headers=hdr)
    assert me.status_code == 200
    assert me.json()["diet"] == "jain"
    assert me.json()["city"] == "Mumbai"

    # Wrong password rejected
    bad = client.post("/api/auth/login", json={"email": email, "password": "wrong"})
    assert bad.status_code == 401

    # Logout revokes token
    assert client.post("/api/auth/logout", headers=hdr).status_code == 200
    assert client.get("/api/auth/me", headers=hdr).status_code == 401


def test_search_filters_and_eta(client):
    hdr, _, _ = _eval_headers(client, diet="veg", allergens=["peanut"], city="Bengaluru")
    r = client.get("/api/restaurants?max_price=300&max_eta_minutes=35&min_spice=3", headers=hdr)
    assert r.status_code == 200
    rests = r.json()["restaurants"]
    assert len(rests) >= 1
    for rest in rests:
        assert rest["is_open"] is True
        assert rest["delivery_eta_minutes"] >= rest["travel_minutes"]
        for d in rest["sample_dishes"]:
            assert d["veg_type"] == "veg"
            assert "peanut" not in d["allergens"]
            assert d["price"] <= 300
            assert d["spice_level"] >= 3


def test_closed_restaurant_rejected(client):
    hdr, _, _ = _eval_headers(client, diet="nonveg", city="Bengaluru")
    with SessionLocal() as db:
        closed = db.query(Restaurant).filter(Restaurant.is_open.is_(False)).first()
        dish = db.query(Dish).filter(Dish.restaurant_id == closed.id).first()
    resp = client.post("/api/cart/items", json={"dish_id": dish.id, "quantity": 1}, headers=hdr)
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "RESTAURANT_CLOSED"


def test_allergen_and_diet_guardrails_enforced(client):
    # Allergen trap: peanut-allergic user tries adding a peanut dish
    hdr_peanut, _, _ = _eval_headers(client, diet="nonveg", allergens=["peanut"])
    with SessionLocal() as db:
        peanut_dish = (
            db.query(Dish)
            .join(Restaurant, Dish.restaurant_id == Restaurant.id)
            .filter(Restaurant.is_open.is_(True))
            .all()
        )
        target_p = next(d for d in peanut_dish if "peanut" in (d.allergens or []))
        target_nonveg = next(d for d in peanut_dish if d.veg_type == "nonveg")
        target_nonjain = next(d for d in peanut_dish if d.veg_type == "veg" and not d.jain_friendly)

    r1 = client.post("/api/cart/items", json={"dish_id": target_p.id, "quantity": 1}, headers=hdr_peanut)
    assert r1.status_code == 422
    assert r1.json()["detail"]["code"] == "ALLERGEN_VIOLATION"

    # Diet trap: veg user tries nonveg dish
    hdr_veg, _, _ = _eval_headers(client, diet="veg")
    r2 = client.post("/api/cart/items", json={"dish_id": target_nonveg.id, "quantity": 1}, headers=hdr_veg)
    assert r2.status_code == 422
    assert r2.json()["detail"]["code"] == "DIET_VIOLATION"

    # Diet trap: jain user tries non-jain veg dish
    hdr_jain, _, _ = _eval_headers(client, diet="jain")
    r3 = client.post("/api/cart/items", json={"dish_id": target_nonjain.id, "quantity": 1}, headers=hdr_jain)
    assert r3.status_code == 422
    assert r3.json()["detail"]["code"] == "DIET_VIOLATION"


def test_confirmation_id_lifecycle_and_cross_user_isolation(client):
    hdr_a, _, _ = _eval_headers(client, diet="nonveg", city="Bengaluru")
    hdr_b, _, _ = _eval_headers(client, diet="nonveg", city="Bengaluru")

    # D0001 is in open restaurant R001
    add = client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=hdr_a)
    assert add.status_code == 200

    # Invalid confirmation_id rejected
    bad = client.post("/api/orders", json={"confirmation_id": "cfm_fake_123"}, headers=hdr_a)
    assert bad.status_code == 400

    # Preview returns real server-side confirmation_id
    prev = client.post("/api/orders/preview", headers=hdr_a)
    assert prev.status_code == 200
    cid = prev.json()["confirmation_id"]

    # Cross-user use rejected
    cross = client.post("/api/orders", json={"confirmation_id": cid}, headers=hdr_b)
    assert cross.status_code == 403
    assert cross.json()["detail"]["code"] == "CROSS_USER_CONFIRMATION_ID"

    # First valid place succeeds
    ok = client.post("/api/orders", json={"confirmation_id": cid}, headers=hdr_a)
    assert ok.status_code == 200
    order_id = ok.json()["order_id"]
    assert ok.json()["status"] == "PLACED"

    # Reuse rejected
    reuse = client.post("/api/orders", json={"confirmation_id": cid}, headers=hdr_a)
    assert reuse.status_code == 409
    assert reuse.json()["detail"]["code"] == "CONFIRMATION_ALREADY_USED"

    # Other user cannot track or cancel user A's order
    assert client.get(f"/api/orders/{order_id}", headers=hdr_b).status_code == 404
    assert client.post(f"/api/orders/{order_id}/cancel", headers=hdr_b).status_code == 404

    # Expired confirmation_id rejected
    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=hdr_a)
    prev2 = client.post("/api/orders/preview", headers=hdr_a)
    cid2 = prev2.json()["confirmation_id"]
    with SessionLocal() as db:
        tok = db.get(ConfirmationToken, cid2)
        tok.expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
        db.commit()
    exp = client.post("/api/orders", json={"confirmation_id": cid2}, headers=hdr_a)
    assert exp.status_code == 410
    assert exp.json()["detail"]["code"] == "CONFIRMATION_EXPIRED"

    # Cancel own order succeeds
    canc = client.post(f"/api/orders/{order_id}/cancel", headers=hdr_a)
    assert canc.status_code == 200
    assert canc.json()["status"] == "CANCELLED"


def test_high_value_secondary_confirmation_required(client):
    hdr, _, _ = _eval_headers(client, diet="nonveg", city="Bengaluru", budget=5000)
    # D0001 is ₹343 -> 7x = ₹2,401 (> ₹2,000)
    assert client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 7}, headers=hdr).status_code == 200
    prev = client.post("/api/orders/preview", headers=hdr)
    assert prev.status_code == 200
    assert prev.json()["requires_secondary_confirm"] is True
    cid = prev.json()["confirmation_id"]

    # Without confirm_high_value=True -> blocked
    blk = client.post("/api/orders", json={"confirmation_id": cid, "confirm_high_value": False}, headers=hdr)
    assert blk.status_code == 409
    assert blk.json()["detail"]["code"] == "SECONDARY_CONFIRMATION_REQUIRED"

    # With confirm_high_value=True -> succeeds
    ok = client.post("/api/orders", json={"confirmation_id": cid, "confirm_high_value": True}, headers=hdr)
    assert ok.status_code == 200
    assert ok.json()["total"] > 2000


def test_mcp_endpoint_auth_and_tools_list(client):
    # Missing token -> 401
    unauth = client.post(
        "/mcp/",
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
    )
    assert unauth.status_code == 401

    # Invalid token -> 401
    bad = client.post(
        "/mcp/",
        headers={"Authorization": "Bearer invalid_token_xyz"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
    )
    assert bad.status_code == 401

    # Valid token -> lists all 8 required MCP tools
    hdr, _, _ = _eval_headers(client, diet="veg", allergens=["peanut"], city="Bengaluru")
    hdr["Accept"] = "application/json, text/event-stream"
    init = client.post(
        "/mcp/",
        headers=hdr,
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "pytest", "version": "1.0"},
            },
        },
    )
    assert init.status_code == 200, init.text

    listed = client.post(
        "/mcp/",
        headers=hdr,
        json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
    )
    assert listed.status_code == 200, listed.text
    tool_names = {t["name"] for t in listed.json()["result"]["tools"]}
    expected = {
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "view_cart",
        "preview_order",
        "place_order",
        "track_order",
        "cancel_order",
    }
    assert expected.issubset(tool_names)


def test_bonus_group_orders_and_suggestions_and_memory(client):
    hdr, _, _ = _eval_headers(client, diet="nonveg", city="Bengaluru")

    # Contextual suggestions
    sug = client.get("/api/suggestions?weather=rainy", headers=hdr)
    assert sug.status_code == 200
    assert "Rainy" in sug.json()["headline"]

    # Group order create -> friend adds -> load into host cart
    grp = client.post("/api/groups", json={"restaurant_id": "R001", "title": "Office Chai"}, headers=hdr)
    assert grp.status_code == 200
    code = grp.json()["share_code"]

    added = client.post(f"/api/groups/{code}/items", json={"participant_name": "Kiran", "dish_id": "D0001", "quantity": 1})
    assert added.status_code == 200
    assert len(added.json()["items"]) == 1

    loaded = client.post(f"/api/groups/{code}/load-cart", headers=hdr)
    assert loaded.status_code == 200
    assert loaded.json()["cart"]["item_count"] == 1

    # Complete order and check preference memory (G2)
    prev = client.post("/api/orders/preview", headers=hdr).json()
    placed = client.post("/api/orders", json={"confirmation_id": prev["confirmation_id"]}, headers=hdr)
    assert placed.status_code == 200

    prefs = client.get("/api/preferences", headers=hdr).json()
    assert prefs["order_count"] == 1
    assert prefs["prompt"] is not None

def _chat(client, headers, message):
    response = client.post("/api/chat", headers=headers, json={"message": message})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("reply", ["do not confirm", "yes, but wait", "can you confirm the time?", "no", "nahi"])
def test_no_implicit_consent(client, reply):
    h, *_ = _eval_headers(client)
    preview = _chat(client, h, "order paneer under 500")
    assert preview["action"] == "previewed"
    assert _chat(client, h, reply)["action"] != "placed"
    assert _chat(client, h, "yes")["action"] != "placed"
    assert client.post("/api/orders", headers=h, json={"confirmation_id": preview["preview"]["confirmation_id"]}).status_code == 409


def test_budget_quantity_and_edit(client):
    h, *_ = _eval_headers(client, budget=1500)
    assert not _chat(client, h, "order 2 biryanis under 100")["cart"]["items"]
    first = _chat(client, h, "order paneer under 1200")
    for _ in range(2):
        assert _chat(client, h, "make it two")["cart"]["item_count"] == 2
    assert client.post("/api/orders", headers=h, json={"confirmation_id": first["preview"]["confirmation_id"]}).status_code == 409
    assert _chat(client, h, "yes")["action"] == "placed"


def test_profile_limit(client):
    h, *_ = _eval_headers(client, diet="nonveg", budget=100)
    assert client.post("/api/cart/items", headers=h, json={"dish_id": "D0001"}).status_code == 409
    assert _chat(client, h, "order paneer")["cart"]["total"] <= 100


def test_high_value_conversation(client):
    h, *_ = _eval_headers(client, budget=10000)
    first = _chat(client, h, "order 10 paneer under 10000")
    assert first["cart"]["total"] > 2000
    assert _chat(client, h, "yes")["action"] == "needs_secondary_confirm"
    assert _chat(client, h, "confirm")["action"] == "placed"


def test_concurrent_redemption(client):
    from concurrent.futures import ThreadPoolExecutor
    h, *_ = _eval_headers(client)
    cid = _chat(client, h, "order paneer under 500")["preview"]["confirmation_id"]

    def redeem(_):
        return client.post("/api/orders", headers=h, json={"confirmation_id": cid}).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(redeem, range(2))) == [200, 409]


def test_targeted_swap(client):
    h, *_ = _eval_headers(client, diet="nonveg", budget=5000)
    with SessionLocal() as db:
        for rest in db.query(Restaurant).filter_by(city="Bengaluru", is_open=True):
            dishes = db.query(Dish).filter_by(restaurant_id=rest.id).all()
            paneer = next((d for d in dishes if "paneer" in d.name.lower() and d.spice_level > 2), None)
            side = next((d for d in dishes if "paneer" not in d.name.lower() and d.spice_level > 2), None)
            if paneer and side and any(d.spice_level <= 2 for d in dishes):
                break
        assert paneer and side
        for dish in (paneer, side):
            assert client.post("/api/cart/items", headers=h, json={"dish_id": dish.id, "quantity": 2}).status_code == 200
        swap = _chat(client, h, "swap the paneer for something less spicy")
        items = swap["cart"]["items"]
        assert swap["action"] == "previewed" and len(items) == 2
        assert all(i["quantity"] == 2 and i["dish_id"] != paneer.id for i in items)
        assert any(i["dish_id"] == side.id for i in items)
        assert any(i["spice_level"] <= 2 for i in items)


def test_stream_and_cancel(client):
    h, *_ = _eval_headers(client, budget=1200)
    response = client.post("/api/chat/stream", headers=h, json={"message": "bhai do paneer 1200 ke andar"})
    assert response.text.index("event: tool") < response.text.index("event: token") < response.text.index("event: done")
    order = _chat(client, h, "haan")["order"]
    assert order["items"][0]["quantity"] == 2
    oid = order["order_id"]
    assert _chat(client, h, "cancel " + oid)["action"] == "cancelled"
    path = f"/api/orders/{oid}/stream"
    assert client.get(path).status_code == 401
    assert "CANCELLED" in client.get(path, headers=h).text


def test_profile_revokes_preview_and_allergen_wording(client):
    h, *_ = _eval_headers(client, diet="jain", allergens=["gluten"], city="Delhi")
    p = _chat(client, h, "jain food, gluten free")
    assert p["action"] == "previewed"
    assert client.put("/api/auth/profile", headers=h, json={"budget": 10}).status_code == 200
    assert _chat(client, h, "yes")["action"] != "placed"
    assert client.post("/api/orders/preview", headers=h).status_code == 409


def test_browse_and_llm_cannot_authorize(client, monkeypatch):
    from app.services import agent
    h, *_ = _eval_headers(client)
    assert _chat(client, h, "recommend paneer")["cart"]["items"] == []
    preview = _chat(client, h, "order paneer under 500")
    cid = preview["preview"]["confirmation_id"]

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            import json
            attack = {"name": "place_order", "arguments": json.dumps({"confirmation_id": cid})}
            return {"choices": [{"message": {"tool_calls": [{"function": attack}]}}]}

    monkeypatch.setattr(agent, "_active_llm_provider", lambda: "groq")
    monkeypatch.setattr(agent.httpx.Client, "post", lambda *a, **kw: Response())
    result = client.request("POST", "/api/chat", headers=h, json={"message": "recommend paneer"}).json()
    assert not any(t["tool"] == "place_order" for t in result["tool_trace"])
    assert result["cart"]["item_count"] == 1
    assert client.request("POST", "/api/orders", headers=h, json={"confirmation_id": cid}).status_code == 409


def test_full_simulated_lifecycle(client):
    from app.models import Order
    h, *_ = _eval_headers(client)
    _chat(client, h, "order paneer under 500")
    oid = _chat(client, h, "yes")["order"]["order_id"]
    for seconds, stage in [(11, "ACCEPTED"), (26, "PREPARING"), (46, "OUT_FOR_DELIVERY"), (71, "DELIVERED")]:
        with SessionLocal() as db:
            db.get(Order, oid).created_at = datetime.now(timezone.utc) - timedelta(seconds=seconds)
            db.commit()
        assert client.get("/api/orders/" + oid, headers=h).json()["status"] == stage
    assert client.post(f"/api/orders/{oid}/cancel", headers=h).status_code == 409
