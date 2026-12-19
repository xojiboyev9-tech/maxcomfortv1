"""
Comprehensive automated tests for MAXCOMFORT SPORTSWEAR:
- Storefront catalog, live search/filter/sort, stock & size controls
- MAX10 10% promo code & Click/Payme/Naqd checkout + stock decrement/restore
- Telegram WebApp initData HMAC-SHA256 verification (valid, tampered, expired)
- Super Admin login (admin/1234 & ADMIN_IDS auto-login)
- Staff RBAC persistence in SQLite staff table
- Strict HTTP 403 blocking for Staff on Stats, Audit, Orders, Settings, Reset, Staff & Product Delete
- Audit Journal recording every Staff & Super Admin product creation/modification
- Device image upload & Telegram Bot order status notifications
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from pathlib import Path
from typing import Dict
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient

import db
import server
import telegram_bot

TEST_BOT_TOKEN = "999888777:AAFakeTestTokenForHMACVerification12345"
SUPER_ADMIN_TG_ID = 111111
STAFF_TG_ID = 222222
CUSTOMER_TG_ID = 333333


def make_telegram_init_data(
    user_id: int,
    first_name: str = "Test",
    username: str = "testuser",
    *,
    bot_token: str = TEST_BOT_TOKEN,
    auth_date: int | None = None,
    tamper_hash: bool = False,
) -> str:
    payload: Dict[str, str] = {
        "auth_date": str(auth_date if auth_date is not None else int(time.time())),
        "query_id": "AAHdF6IQAAAAAN0XohDhrOrc",
        "user": json.dumps(
            {
                "id": user_id,
                "first_name": first_name,
                "last_name": "Uz",
                "username": username,
                "language_code": "uz",
            },
            separators=(",", ":"),
        ),
    }
    data_check_string = "\n".join(f"{k}={payload[k]}" for k in sorted(payload.keys()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    calc_hash = hmac.new(
        secret_key, data_check_string.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    payload["hash"] = ("0" * 64) if tamper_hash else calc_hash
    return urlencode(payload)


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_maxcomfort.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("DB_PATH", str(db_file))
    monkeypatch.setenv("BOT_TOKEN", TEST_BOT_TOKEN)
    monkeypatch.setenv("ADMIN_IDS", str(SUPER_ADMIN_TG_ID))
    monkeypatch.setenv("ADMIN_USERNAME", "admin")
    monkeypatch.setenv("ADMIN_PASSWORD", "1234")
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-maxcomfort")
    monkeypatch.setattr(server, "UPLOAD_DIR", upload_dir)

    sent_messages = []

    async def fake_send_telegram_message(chat_id: int, text: str) -> bool:
        sent_messages.append({"chat_id": chat_id, "text": text})
        return True

    monkeypatch.setattr(server, "send_telegram_message", fake_send_telegram_message)

    db.init_db()
    with TestClient(server.app) as test_client:
        test_client.sent_messages = sent_messages  # type: ignore[attr-defined]
        yield test_client


def test_storefront_html_and_bootstrap(client: TestClient):
    res = client.get("/")
    assert res.status_code == 200
    assert "#0A1D3D" in res.text
    assert "MAXCOMFORT" in res.text
    assert "MAX10" in res.text

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    boot = client.get("/api/store/bootstrap")
    assert boot.status_code == 200
    data = boot.json()
    assert len(data["products"]) == 10
    assert data["settings"]["promo_code"] == "MAX10"


def test_search_filter_sort_products(client: TestClient):
    res = client.get("/api/products", params={"q": "Velocity"})
    assert res.status_code == 200
    prods = res.json()["products"]
    assert len(prods) == 1
    assert "Velocity" in prods[0]["title"]

    res_cat = client.get("/api/products", params={"category": "Aksessuarlar", "sort": "price_asc"})
    assert res_cat.status_code == 200
    acc = res_cat.json()["products"]
    assert len(acc) >= 2
    assert all(p["category"] == "Aksessuarlar" for p in acc)
    assert acc[0]["price"] <= acc[-1]["price"]


def test_promo_max10_and_order_stock_lifecycle(client: TestClient):
    # Validate MAX10
    valid = client.post("/api/promo/validate", json={"code": "max10", "subtotal": 1000000})
    assert valid.status_code == 200
    assert valid.json()["valid"] is True
    assert valid.json()["discount_percent"] == 10
    assert valid.json()["discount_amount"] == 100000

    invalid = client.post("/api/promo/validate", json={"code": "WRONG", "subtotal": 1000000})
    assert invalid.status_code == 200
    assert invalid.json()["valid"] is False

    # Check initial stock of product #1 size 42 (6 units) and size 44 (0 units)
    p1 = client.get("/api/products/1").json()["product"]
    initial_42 = p1["sizes"]["42"]
    assert initial_42 == 6
    assert p1["sizes"]["44"] == 0

    # Out-of-stock size should fail
    cust_init = make_telegram_init_data(CUSTOMER_TG_ID, "Mijoz", "mijoz_uz")
    bad_order = client.post(
        "/api/orders",
        headers={"X-Telegram-Init-Data": cust_init},
        json={
            "customer_name": "Olimjon",
            "customer_phone": "+998 90 555 44 33",
            "delivery_address": "Toshkent, Chilonzor 1",
            "payment_method": "Click",
            "promo_code": "MAX10",
            "items": [{"product_id": 1, "size": "44", "qty": 1}],
        },
    )
    assert bad_order.status_code == 400

    # Valid order with MAX10 & Click
    good_order = client.post(
        "/api/orders",
        headers={"X-Telegram-Init-Data": cust_init},
        json={
            "customer_name": "Olimjon",
            "customer_phone": "+998 90 555 44 33",
            "delivery_address": "Toshkent, Chilonzor 1",
            "payment_method": "Click",
            "promo_code": "MAX10",
            "items": [{"product_id": 1, "size": "42", "qty": 2}],
        },
    )
    assert good_order.status_code == 201
    order = good_order.json()["order"]
    assert order["promo_code"] == "MAX10"
    assert order["subtotal"] == p1["price"] * 2
    assert order["discount_amount"] == int(round(order["subtotal"] * 0.10))
    assert order["delivery_fee"] == 0  # >= 1,000,000 UZS
    assert order["total_amount"] == order["subtotal"] - order["discount_amount"]
    assert order["telegram_user_id"] == CUSTOMER_TG_ID

    # Stock decremented
    p1_after = client.get("/api/products/1").json()["product"]
    assert p1_after["sizes"]["42"] == initial_42 - 2

    # Customer sees their order in My Orders via Telegram initData
    my_orders = client.get("/api/orders/my", headers={"X-Telegram-Init-Data": cust_init})
    assert my_orders.status_code == 200
    assert any(o["order_code"] == order["order_code"] for o in my_orders.json()["orders"])

    # Super Admin cancels the order -> customer notified via Telegram Bot AND stock restored!
    admin_init = make_telegram_init_data(SUPER_ADMIN_TG_ID, "Boss", "boss_admin")
    cancel_res = client.patch(
        f"/api/admin/orders/{order['id']}/status",
        headers={"X-Telegram-Init-Data": admin_init},
        json={"status": "Bekor qilindi"},
    )
    assert cancel_res.status_code == 200
    assert cancel_res.json()["notified"] is True
    assert any(
        m["chat_id"] == CUSTOMER_TG_ID and "Bekor qilindi" in m["text"]
        for m in client.sent_messages  # type: ignore[attr-defined]
    )

    p1_restored = client.get("/api/products/1").json()["product"]
    assert p1_restored["sizes"]["42"] == initial_42


def test_telegram_hmac_security(client: TestClient):
    # Tampered hash must return 401
    tampered = make_telegram_init_data(SUPER_ADMIN_TG_ID, tamper_hash=True)
    res_tampered = client.get("/api/auth/me", headers={"X-Telegram-Init-Data": tampered})
    assert res_tampered.status_code == 401

    res_stats_tampered = client.get("/api/admin/stats", headers={"X-Telegram-Init-Data": tampered})
    assert res_stats_tampered.status_code == 401

    # Expired auth_date must return 401
    expired = make_telegram_init_data(SUPER_ADMIN_TG_ID, auth_date=int(time.time()) - 200000)
    res_expired = client.get("/api/admin/stats", headers={"X-Telegram-Init-Data": expired})
    assert res_expired.status_code == 401

    # Valid Super Admin via ADMIN_IDS auto-login
    valid_admin = make_telegram_init_data(SUPER_ADMIN_TG_ID, "Bosh", "super_uz")
    me = client.get("/api/auth/me", headers={"X-Telegram-Init-Data": valid_admin})
    assert me.status_code == 200
    assert me.json()["role"] == "super_admin"
    assert me.json()["permissions"]["can_manage_staff"] is True


def test_admin_login_and_strict_staff_rbac_403_and_audit(client: TestClient):
    # Wrong password rejected
    bad_login = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
    assert bad_login.status_code == 401

    # Default admin / 1234 login succeeds
    login = client.post("/api/auth/login", json={"username": "admin", "password": "1234"})
    assert login.status_code == 200
    token = login.json()["token"]
    admin_headers = {"Authorization": f"Bearer {token}"}

    # 1. Super Admin adds Staff member into SQLite staff table
    add_staff = client.post(
        "/api/admin/staff",
        headers=admin_headers,
        json={"telegram_id": STAFF_TG_ID, "name": "Azizbek Xodim", "position": "Ombor menejeri"},
    )
    assert add_staff.status_code == 201
    staff_id = add_staff.json()["staff"]["id"]

    # Duplicate staff Telegram ID rejected
    dup_staff = client.post(
        "/api/admin/staff",
        headers=admin_headers,
        json={"telegram_id": STAFF_TG_ID, "name": "Azizbek Duplicate"},
    )
    assert dup_staff.status_code == 400

    # 2. Staff opens Mini App -> automatically recognized via verified Telegram initData HMAC
    staff_init = make_telegram_init_data(STAFF_TG_ID, "Azizbek", "aziz_staff")
    staff_headers = {"X-Telegram-Init-Data": staff_init}

    me = client.get("/api/auth/me", headers=staff_headers)
    assert me.status_code == 200
    me_data = me.json()
    assert me_data["authenticated"] is True
    assert me_data["role"] == "staff"
    assert me_data["name"] == "Azizbek Xodim"
    assert me_data["permissions"]["can_manage_products"] is True
    assert me_data["permissions"]["can_view_stats"] is False
    assert me_data["permissions"]["can_view_audit"] is False
    assert me_data["permissions"]["can_manage_staff"] is False
    assert me_data["permissions"]["can_manage_settings"] is False
    assert me_data["permissions"]["can_delete_products"] is False

    # 3. Staff ALLOWED: upload image, list products, create product, edit product
    upload = client.post(
        "/api/admin/upload",
        headers=staff_headers,
        files={"file": ("sneaker.png", b"\x89PNG\r\n\x1a\nfake-image-bytes", "image/png")},
    )
    assert upload.status_code == 200
    uploaded_url = upload.json()["url"]
    assert uploaded_url.startswith("/uploads/")

    prods_list = client.get("/api/admin/products", headers=staff_headers)
    assert prods_list.status_code == 200

    created = client.post(
        "/api/admin/products",
        headers=staff_headers,
        json={
            "title": "MaxComfort Staff Special Shoe",
            "subtitle": "Yangi kelgan model",
            "category": "Krossovkalar",
            "price": 1190000,
            "color": "Navy / White",
            "badge": "Yangi",
            "description": "Xodim tomonidan qo‘shilgan krossovka",
            "image_url": uploaded_url,
            "sizes": {"40": 5, "41": 8, "42": 4},
            "is_active": True,
        },
    )
    assert created.status_code == 201
    new_prod_id = created.json()["product"]["id"]

    updated = client.put(
        f"/api/admin/products/{new_prod_id}",
        headers=staff_headers,
        json={
            "title": "MaxComfort Staff Special Shoe V2",
            "subtitle": "Yangilangan",
            "category": "Krossovkalar",
            "price": 1150000,
            "color": "Navy / White",
            "badge": "Hit",
            "description": "Qoldiq yangilandi",
            "image_url": uploaded_url,
            "sizes": {"40": 10, "41": 8, "42": 4},
            "is_active": True,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["product"]["sizes"]["40"] == 10

    # 4. Staff STRICTLY BLOCKED with HTTP 403 on ALL restricted endpoints!
    assert client.get("/api/admin/stats", headers=staff_headers).status_code == 403
    assert client.get("/api/admin/audit", headers=staff_headers).status_code == 403
    assert client.get("/api/admin/orders", headers=staff_headers).status_code == 403
    assert client.patch("/api/admin/orders/1/status", headers=staff_headers, json={"status": "Tasdiqlandi"}).status_code == 403
    assert client.get("/api/admin/staff", headers=staff_headers).status_code == 403
    assert client.post("/api/admin/staff", headers=staff_headers, json={"telegram_id": 777777, "name": "Hack"}).status_code == 403
    assert client.delete(f"/api/admin/staff/{staff_id}", headers=staff_headers).status_code == 403
    assert client.get("/api/admin/settings", headers=staff_headers).status_code == 403
    assert client.put("/api/admin/settings", headers=staff_headers, json={"settings": {"hero_title": "Hacked"}}).status_code == 403
    assert client.post("/api/admin/reset", headers=staff_headers, json={}).status_code == 403
    assert client.delete(f"/api/admin/products/{new_prod_id}", headers=staff_headers).status_code == 403

    # Regular Telegram customer gets 403 even on /api/admin/products
    cust_headers = {"X-Telegram-Init-Data": make_telegram_init_data(CUSTOMER_TG_ID, "Mijoz")}
    assert client.get("/api/admin/products", headers=cust_headers).status_code == 403

    # 5. Super Admin inspects Audit Journal -> Staff actions are logged!
    audit = client.get("/api/admin/audit", params={"role": "staff"}, headers=admin_headers)
    assert audit.status_code == 200
    staff_logs = audit.json()["logs"]
    actions = [l["action"] for l in staff_logs]
    assert "PRODUCT_CREATE" in actions
    assert "PRODUCT_UPDATE" in actions
    assert all(l["actor_telegram_id"] == STAFF_TG_ID for l in staff_logs)
    assert all(l["actor_name"] == "Azizbek Xodim" for l in staff_logs)

    # 6. Super Admin inspects Stats & Category Chart
    stats = client.get("/api/admin/stats", headers=admin_headers)
    assert stats.status_code == 200
    st_data = stats.json()
    assert st_data["kpi"]["staff_count"] == 1
    assert len(st_data["category_stats"]) >= 3

    # 7. Super Admin removes Staff -> Staff immediately loses access (403)
    del_staff = client.delete(f"/api/admin/staff/{staff_id}", headers=admin_headers)
    assert del_staff.status_code == 200
    assert client.get("/api/admin/products", headers=staff_headers).status_code == 403

    # 8. Super Admin updates Settings & triggers Reset
    upd_set = client.put(
        "/api/admin/settings",
        headers=admin_headers,
        json={"settings": {"hero_title": "YANGI BANNER 2026"}},
    )
    assert upd_set.status_code == 200
    assert upd_set.json()["settings"]["hero_title"] == "YANGI BANNER 2026"

    rst = client.post(
        "/api/admin/reset",
        headers=admin_headers,
        json={"clear_orders": False, "clear_staff": False},
    )
    assert rst.status_code == 200
    assert rst.json()["settings"]["hero_title"] == db.DEFAULT_SETTINGS["hero_title"]


def test_telegram_bot_helpers(client: TestClient):
    assert telegram_bot.detect_user_role(SUPER_ADMIN_TG_ID) == "super_admin"
    assert telegram_bot.detect_user_role(CUSTOMER_TG_ID) == "customer"

    kb = telegram_bot.build_main_keyboard("super_admin")
    assert kb.inline_keyboard[0][0].web_app is not None

    txt = telegram_bot.render_contact_text()
    assert "MAXCOMFORT" in txt


def _place_guest_order(client: TestClient, name: str, phone: str) -> dict:
    res = client.post(
        "/api/orders",
        json={
            "customer_name": name,
            "customer_phone": phone,
            "delivery_address": "Toshkent, Yunusobod <b>4</b>",
            "payment_method": "Naqd",
            "items": [{"product_id": 1, "size": "42", "qty": 1}],
        },
    )
    assert res.status_code == 201, res.text
    return res.json()["order"]


def test_my_orders_does_not_leak_other_customers(client: TestClient):
    victim = _place_guest_order(client, "Victim <script>", "+998 91 111 22 33")
    mine = _place_guest_order(client, "Me", "+998 93 444 55 66")

    # Order codes are sequential: a guessed code alone must reveal nothing
    res = client.get("/api/orders/my", params={"codes": victim["order_code"]})
    assert res.json()["orders"] == []

    # A phone (or a part of one) alone must reveal nothing
    res = client.get("/api/orders/my", params={"phone": "+998 91 111 22 33"})
    assert res.json()["orders"] == []

    # A guessed code with the wrong phone must reveal nothing
    res = client.get(
        "/api/orders/my",
        params={"codes": f"{victim['order_code']},{mine['order_code']}", "phone": "+998934445566"},
    )
    codes = [o["order_code"] for o in res.json()["orders"]]
    assert codes == [mine["order_code"]]

    # Code + matching phone (any formatting, any letter case) works
    res = client.get(
        "/api/orders/my",
        params={"codes": victim["order_code"].lower(), "phone": "91-111-22-33"},
    )
    assert [o["order_code"] for o in res.json()["orders"]] == [victim["order_code"]]


def test_order_notifications_escape_html(client: TestClient):
    _place_guest_order(client, "Ali <Valiyev> & Co", "+998 90 000 00 01")
    admin_msgs = [
        m["text"] for m in client.sent_messages if m["chat_id"] == SUPER_ADMIN_TG_ID  # type: ignore[attr-defined]
    ]
    assert admin_msgs, "admin was not notified"
    assert "Ali &lt;Valiyev&gt; &amp; Co" in admin_msgs[-1]
    assert "<b>4</b>" not in admin_msgs[-1]


def test_upload_rejects_non_images(client: TestClient):
    admin_init = make_telegram_init_data(SUPER_ADMIN_TG_ID, "Boss", "boss_admin")
    headers = {"X-Telegram-Init-Data": admin_init}

    fake = client.post(
        "/api/admin/upload",
        headers=headers,
        files={"file": ("evil.png", b"<html><script>alert(1)</script></html>", "image/png")},
    )
    assert fake.status_code == 400

    # Real type wins over the file name's extension
    gif = client.post(
        "/api/admin/upload",
        headers=headers,
        files={"file": ("photo.png", b"GIF89a-fake-gif-body", "image/png")},
    )
    assert gif.status_code == 200
    assert gif.json()["url"].endswith(".gif")


def test_admin_login_rate_limited(client: TestClient):
    server._login_failures.clear()
    try:
        for _ in range(server.LOGIN_MAX_FAILURES):
            bad = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
            assert bad.status_code == 401
        locked = client.post("/api/auth/login", json={"username": "admin", "password": "1234"})
        assert locked.status_code == 429
    finally:
        server._login_failures.clear()

    ok = client.post("/api/auth/login", json={"username": "admin", "password": "1234"})
    assert ok.status_code == 200


def _tg_order(client: TestClient, init: str, product_id: int = 1, size: str = "42", qty: int = 1, promo: str = "") -> dict:
    res = client.post(
        "/api/orders",
        headers={"X-Telegram-Init-Data": init},
        json={
            "customer_name": "Sardor",
            "customer_phone": "+998 97 777 88 99",
            "delivery_address": "Toshkent, Mirzo Ulug‘bek",
            "payment_method": "Payme",
            "promo_code": promo,
            "items": [{"product_id": product_id, "size": size, "qty": qty}],
        },
    )
    assert res.status_code == 201, res.text
    return res.json()["order"]


def test_order_timeline_and_customer_cancel(client: TestClient):
    cust_init = make_telegram_init_data(CUSTOMER_TG_ID, "Sardor", "sardor")
    stock_before = client.get("/api/products/1").json()["product"]["sizes"]["42"]
    order = _tg_order(client, cust_init)
    assert order["timeline"][0]["status"] == "Yangi"
    assert order["can_cancel"] is True

    # A stranger (other Telegram user, wrong phone) cannot cancel and learns nothing
    other_init = make_telegram_init_data(444444, "Other", "other")
    res = client.post(
        f"/api/orders/{order['order_code']}/cancel",
        headers={"X-Telegram-Init-Data": other_init},
        json={"phone": "+998 90 000 00 00"},
    )
    assert res.status_code == 404

    # Owner cancels -> stock restored, timeline updated, admins notified
    res = client.post(
        f"/api/orders/{order['order_code']}/cancel",
        headers={"X-Telegram-Init-Data": cust_init},
        json={"reason": "Fikrimni o‘zgartirdim"},
    )
    assert res.status_code == 200, res.text
    cancelled = res.json()["order"]
    assert cancelled["status"] == "Bekor qilindi"
    assert [e["status"] for e in cancelled["timeline"]] == ["Yangi", "Bekor qilindi"]
    assert "Fikrimni" in cancelled["timeline"][-1]["note"]
    assert cancelled["can_cancel"] is False
    assert client.get("/api/products/1").json()["product"]["sizes"]["42"] == stock_before
    assert any(
        m["chat_id"] == SUPER_ADMIN_TG_ID and "bekor qildi" in m["text"]
        for m in client.sent_messages  # type: ignore[attr-defined]
    )

    # Guest can cancel with code + phone, but only while status is "Yangi"
    guest = _place_guest_order(client, "Guest", "+998 90 222 33 44")
    admin_init = make_telegram_init_data(SUPER_ADMIN_TG_ID, "Boss", "boss_admin")
    client.patch(
        f"/api/admin/orders/{guest['id']}/status",
        headers={"X-Telegram-Init-Data": admin_init},
        json={"status": "Tasdiqlandi"},
    )
    res = client.post(f"/api/orders/{guest['order_code']}/cancel", json={"phone": "902223344"})
    assert res.status_code == 400

    mine = client.get(
        "/api/orders/my", params={"codes": guest["order_code"], "phone": "+998902223344"}
    ).json()["orders"][0]
    assert [e["status"] for e in mine["timeline"]] == ["Yangi", "Tasdiqlandi"]


def test_reviews_only_by_verified_buyers(client: TestClient):
    cust_init = make_telegram_init_data(CUSTOMER_TG_ID, "Sardor", "sardor")
    admin_init = make_telegram_init_data(SUPER_ADMIN_TG_ID, "Boss", "boss_admin")

    # Not bought yet -> 403; guest -> 401
    res = client.post("/api/products/1/reviews", headers={"X-Telegram-Init-Data": cust_init}, json={"rating": 5})
    assert res.status_code == 403
    assert client.post("/api/products/1/reviews", json={"rating": 5}).status_code == 401

    order = _tg_order(client, cust_init)
    info = client.get("/api/products/1/reviews", headers={"X-Telegram-Init-Data": cust_init}).json()
    assert info["can_review"] is False  # not delivered yet

    client.patch(
        f"/api/admin/orders/{order['id']}/status",
        headers={"X-Telegram-Init-Data": admin_init},
        json={"status": "Yakunlandi"},
    )
    res = client.post(
        "/api/products/1/reviews",
        headers={"X-Telegram-Init-Data": cust_init},
        json={"rating": 4, "comment": "Juda qulay"},
    )
    assert res.status_code == 201, res.text
    # Second post edits the same review instead of adding a new one
    client.post(
        "/api/products/1/reviews",
        headers={"X-Telegram-Init-Data": cust_init},
        json={"rating": 5, "comment": "Zo‘r!"},
    )
    info = client.get("/api/products/1/reviews", headers={"X-Telegram-Init-Data": cust_init}).json()
    assert info["summary"] == {"average": 5.0, "count": 1, "distribution": {"1": 0, "2": 0, "3": 0, "4": 0, "5": 1}}
    assert info["can_review"] is True and info["my_review"]["comment"] == "Zo‘r!"
    assert "telegram_user_id" not in info["reviews"][0]

    product = client.get("/api/products/1").json()["product"]
    assert product["rating_avg"] == 5.0 and product["review_count"] == 1

    # Staff cannot moderate, Super Admin can
    staff_init = make_telegram_init_data(STAFF_TG_ID, "Staff", "staff")
    client.post("/api/admin/staff", headers={"X-Telegram-Init-Data": admin_init},
                json={"telegram_id": STAFF_TG_ID, "name": "Staff"})
    rid = info["reviews"][0]["id"]
    assert client.delete(f"/api/admin/reviews/{rid}", headers={"X-Telegram-Init-Data": staff_init}).status_code == 403
    assert client.delete(f"/api/admin/reviews/{rid}", headers={"X-Telegram-Init-Data": admin_init}).status_code == 200
    assert client.get("/api/products/1/reviews").json()["summary"]["count"] == 0


def test_promo_code_manager(client: TestClient):
    admin = {"X-Telegram-Init-Data": make_telegram_init_data(SUPER_ADMIN_TG_ID, "Boss", "boss_admin")}
    promos = client.get("/api/admin/promos", headers=admin).json()["promos"]
    assert any(p["code"] == "MAX10" for p in promos)  # migrated from settings

    res = client.post("/api/admin/promos", headers=admin, json={
        "code": "minus50k", "kind": "fixed", "value": 50000, "min_subtotal": 500000, "max_uses": 1,
    })
    assert res.status_code == 201, res.text
    promo = res.json()["promo"]
    assert promo["code"] == "MINUS50K"
    assert client.post("/api/admin/promos", headers=admin, json={"code": "MINUS50K", "value": 5}).status_code == 400
    assert client.post("/api/admin/promos", headers=admin, json={"code": "BIG", "value": 95}).status_code == 400

    low = client.post("/api/promo/validate", json={"code": "MINUS50K", "subtotal": 100000}).json()
    assert low["valid"] is False
    ok = client.post("/api/promo/validate", json={"code": "minus50k", "subtotal": 1000000}).json()
    assert ok["valid"] is True and ok["kind"] == "fixed" and ok["discount_amount"] == 50000

    cust_init = make_telegram_init_data(CUSTOMER_TG_ID, "Sardor", "sardor")
    order = _tg_order(client, cust_init, promo="MINUS50K")
    assert order["discount_amount"] == 50000
    # Usage limit reached
    assert client.post("/api/promo/validate", json={"code": "MINUS50K", "subtotal": 1000000}).json()["valid"] is False
    # Cancelling gives the use back
    client.post(f"/api/orders/{order['order_code']}/cancel", headers={"X-Telegram-Init-Data": cust_init}, json={})
    assert client.post("/api/promo/validate", json={"code": "MINUS50K", "subtotal": 1000000}).json()["valid"] is True

    # Expired code
    client.put(f"/api/admin/promos/{promo['id']}", headers=admin, json={
        "code": "MINUS50K", "kind": "fixed", "value": 50000, "expires_at": "2020-01-01",
    })
    assert client.post("/api/promo/validate", json={"code": "MINUS50K", "subtotal": 1000000}).json()["valid"] is False

    # Settings banner code stays in sync
    client.put("/api/admin/settings", headers=admin, json={"settings": {"promo_code": "SUMMER15", "promo_discount_percent": "15"}})
    summer = client.post("/api/promo/validate", json={"code": "SUMMER15", "subtotal": 100000}).json()
    assert summer["valid"] is True and summer["discount_amount"] == 15000

    assert client.delete(f"/api/admin/promos/{promo['id']}", headers=admin).status_code == 200
    assert client.get("/api/admin/promos").status_code == 401


def test_low_stock_alert_and_related(client: TestClient):
    cust_init = make_telegram_init_data(CUSTOMER_TG_ID, "Sardor", "sardor")
    p1 = client.get("/api/products/1").json()["product"]
    left = p1["sizes"]["42"]  # 6
    _tg_order(client, cust_init, qty=left - 1)  # leaves 1 <= threshold 2
    alerts = [
        m for m in client.sent_messages  # type: ignore[attr-defined]
        if m["chat_id"] == SUPER_ADMIN_TG_ID and "kam qoldi" in m["text"]
    ]
    assert len(alerts) == 1 and "42" in alerts[0]["text"]

    related = client.get("/api/products/1/related").json()["products"]
    assert related and all(p["id"] != 1 and p["category"] == p1["category"] for p in related)
    assert all(p["total_stock"] > 0 for p in related)
