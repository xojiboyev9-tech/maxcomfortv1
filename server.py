"""
MAXCOMFORT SPORTSWEAR — FastAPI Backend Server
Provides storefront REST APIs, Telegram WebApp initData HMAC-SHA256 verification,
strict RBAC (Super Admin vs Staff), device image uploads, SQLite persistence,
and automated Telegram Bot order notifications.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import html
import json
import logging
import os
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Set
from urllib.parse import parse_qsl

import httpx
from dotenv import load_dotenv
from fastapi import BackgroundTasks, Depends, FastAPI, File, Header, HTTPException, Query, Request, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import db

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("maxcomfort.server")

BASE_DIR = Path(__file__).resolve().parent
PUBLIC_DIR = BASE_DIR / "public"
_raw_upload_dir = os.getenv("UPLOAD_DIR", "").strip()
UPLOAD_DIR = Path(_raw_upload_dir) if _raw_upload_dir else (PUBLIC_DIR / "uploads")
if not UPLOAD_DIR.is_absolute():
    UPLOAD_DIR = BASE_DIR / UPLOAD_DIR
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif"}
MAX_UPLOAD_BYTES = 8 * 1024 * 1024  # 8 MB

INSECURE_DEFAULT_PASSWORDS = {"", "1234", "admin", "password"}
INSECURE_DEFAULT_SECRETS = {
    "",
    "maxcomfort-dev-secret-change-me",
    "maxcomfort-change-this-secret-key-in-production",
}

LOGIN_MAX_FAILURES = 5
LOGIN_LOCK_SECONDS = 300
_login_failures: Dict[str, List[float]] = {}


def _detect_image_ext(content: bytes) -> Optional[str]:
    """Returns the real image type from the file's magic bytes (not its name or Content-Type)."""
    head = content[:32]
    if head.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return ".gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return ".webp"
    if head[4:8] == b"ftyp" and head[8:12] in (b"avif", b"avis"):
        return ".avif"
    return None


def _client_key(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _login_locked(key: str) -> bool:
    now = time.time()
    recent = [t for t in _login_failures.get(key, []) if now - t < LOGIN_LOCK_SECONDS]
    if recent:
        _login_failures[key] = recent
    else:
        _login_failures.pop(key, None)
    return len(recent) >= LOGIN_MAX_FAILURES


# ==================== CONFIG HELPERS ====================

def get_bot_token() -> str:
    return os.getenv("BOT_TOKEN", "").strip()


def get_admin_ids() -> Set[int]:
    raw = os.getenv("ADMIN_IDS", "")
    ids: Set[int] = set()
    for part in raw.split(","):
        part = part.strip()
        if part.isdigit():
            ids.add(int(part))
    return ids


def get_admin_credentials() -> tuple[str, str]:
    username = os.getenv("ADMIN_USERNAME", "admin").strip()
    password = os.getenv("ADMIN_PASSWORD", "1234").strip()
    return username, password


def get_secret_key() -> bytes:
    key = os.getenv("SECRET_KEY", "maxcomfort-dev-secret-change-me").strip()
    return key.encode("utf-8")


def get_telegram_auth_max_age() -> int:
    try:
        return max(60, int(os.getenv("TELEGRAM_AUTH_MAX_AGE", "86400")))
    except ValueError:
        return 86400


# ==================== AUTH & TELEGRAM HMAC ====================

@dataclass
class Actor:
    role: str  # "super_admin" | "staff" | "customer" | "guest"
    name: str
    telegram_id: Optional[int] = None
    telegram_username: str = ""
    auth_method: str = "none"

    @property
    def permissions(self) -> Dict[str, bool]:
        is_super = self.role == "super_admin"
        is_staff = self.role == "staff"
        return {
            "can_access_panel": is_super or is_staff,
            "can_manage_products": is_super or is_staff,
            "can_delete_products": is_super,
            "can_upload_images": is_super or is_staff,
            "can_view_stats": is_super,
            "can_view_audit": is_super,
            "can_manage_orders": is_super,
            "can_manage_staff": is_super,
            "can_manage_settings": is_super,
            "can_reset_store": is_super,
            "can_manage_promos": is_super,
            "can_moderate_reviews": is_super,
        }


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def create_admin_token(username: str, ttl_seconds: int = 86400) -> str:
    payload = {
        "sub": username,
        "role": "super_admin",
        "name": "Bosh Admin",
        "iat": int(time.time()),
        "exp": int(time.time()) + ttl_seconds,
    }
    raw_payload = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    encoded_payload = _b64url_encode(raw_payload)
    sig = hmac.new(get_secret_key(), encoded_payload.encode("ascii"), hashlib.sha256).digest()
    return f"{encoded_payload}.{_b64url_encode(sig)}"


def verify_admin_token(token: str) -> Optional[Dict[str, Any]]:
    try:
        parts = token.split(".")
        if len(parts) != 2:
            return None
        encoded_payload, encoded_sig = parts
        expected_sig = hmac.new(
            get_secret_key(), encoded_payload.encode("ascii"), hashlib.sha256
        ).digest()
        provided_sig = _b64url_decode(encoded_sig)
        if not hmac.compare_digest(expected_sig, provided_sig):
            return None
        payload = json.loads(_b64url_decode(encoded_payload).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def verify_telegram_init_data(init_data: str, bot_token: Optional[str] = None) -> Dict[str, Any]:
    """
    Strictly validates Telegram WebApp initData using HMAC-SHA256
    as specified by https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app.
    Raises ValueError on any signature mismatch, missing hash, or expired auth_date.
    """
    token = (bot_token if bot_token is not None else get_bot_token()).strip()
    if not token:
        raise ValueError("BOT_TOKEN sozlanmagan — Telegram initData tasdiqlab bo‘lmaydi")
    if not init_data or not init_data.strip():
        raise ValueError("Telegram initData bo‘sh")

    parsed = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = parsed.pop("hash", None)
    if not received_hash:
        raise ValueError("Telegram initData ichida hash topilmadi")

    data_check_string = "\n".join(f"{k}={parsed[k]}" for k in sorted(parsed.keys()))
    secret_key = hmac.new(b"WebAppData", token.encode("utf-8"), hashlib.sha256).digest()
    calculated_hash = hmac.new(
        secret_key, data_check_string.encode("utf-8"), hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(calculated_hash, received_hash):
        raise ValueError("Telegram initData HMAC imzosi yaroqsiz")

    auth_date_raw = parsed.get("auth_date")
    if not auth_date_raw or not auth_date_raw.isdigit():
        raise ValueError("Telegram auth_date yaroqsiz")

    auth_age = int(time.time()) - int(auth_date_raw)
    if auth_age > get_telegram_auth_max_age():
        raise ValueError("Telegram sessiya muddati tugagan")
    if auth_age < -300:
        raise ValueError("Telegram auth_date kelajak vaqti")

    user_raw = parsed.get("user")
    if not user_raw:
        raise ValueError("Telegram user ma’lumoti topilmadi")
    try:
        user_obj = json.loads(user_raw)
    except json.JSONDecodeError as exc:
        raise ValueError("Telegram user JSON xato") from exc

    if not isinstance(user_obj, dict) or not user_obj.get("id"):
        raise ValueError("Telegram user ID topilmadi")

    return {
        "user": user_obj,
        "auth_date": int(auth_date_raw),
        "query_id": parsed.get("query_id", ""),
    }


def _actor_from_telegram_user(user_obj: Dict[str, Any]) -> Actor:
    tg_id = int(user_obj["id"])
    first = str(user_obj.get("first_name") or "").strip()
    last = str(user_obj.get("last_name") or "").strip()
    username = str(user_obj.get("username") or "").strip()
    full_name = f"{first} {last}".strip() or (f"@{username}" if username else f"User {tg_id}")

    if tg_id in get_admin_ids():
        return Actor(
            role="super_admin",
            name=full_name,
            telegram_id=tg_id,
            telegram_username=username,
            auth_method="telegram_admin",
        )

    staff_row = db.get_staff_by_telegram_id(tg_id)
    if staff_row:
        return Actor(
            role="staff",
            name=staff_row["name"] or full_name,
            telegram_id=tg_id,
            telegram_username=username,
            auth_method="telegram_staff",
        )

    return Actor(
        role="customer",
        name=full_name,
        telegram_id=tg_id,
        telegram_username=username,
        auth_method="telegram_user",
    )


def resolve_actor(
    authorization: Optional[str] = Header(default=None),
    x_telegram_init_data: Optional[str] = Header(default=None, alias="X-Telegram-Init-Data"),
    strict: bool = False,
) -> Actor:
    """
    Resolves the authenticated actor from either:
    1) Authorization: Bearer <signed_super_admin_token>
    2) X-Telegram-Init-Data: <Telegram WebApp initData verified via HMAC-SHA256>
    """
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
        payload = verify_admin_token(token)
        if not payload:
            if strict:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Admin sessiyasi yaroqsiz yoki muddati tugagan",
                )
        else:
            return Actor(
                role="super_admin",
                name=str(payload.get("name") or "Bosh Admin"),
                telegram_id=None,
                telegram_username="",
                auth_method="password",
            )

    if x_telegram_init_data and x_telegram_init_data.strip():
        try:
            verified = verify_telegram_init_data(x_telegram_init_data)
            return _actor_from_telegram_user(verified["user"])
        except ValueError as exc:
            if strict:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail=f"Telegram autentifikatsiya xatosi: {exc}",
                ) from exc
            return Actor(role="guest", name="Mehmon")

    return Actor(role="guest", name="Mehmon")


def get_optional_actor(
    authorization: Optional[str] = Header(default=None),
    x_telegram_init_data: Optional[str] = Header(default=None, alias="X-Telegram-Init-Data"),
) -> Actor:
    return resolve_actor(authorization, x_telegram_init_data, strict=False)


def require_product_manager(
    authorization: Optional[str] = Header(default=None),
    x_telegram_init_data: Optional[str] = Header(default=None, alias="X-Telegram-Init-Data"),
) -> Actor:
    """Allows both Super Admin and Staff. Strictly blocks unverified or regular users."""
    actor = resolve_actor(authorization, x_telegram_init_data, strict=True)
    if actor.role == "guest":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Avtorizatsiya talab qilinadi",
        )
    if actor.role not in ("super_admin", "staff"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Sizda mahsulotlarni boshqarish huquqi yo‘q",
        )
    return actor


def require_super_admin(
    authorization: Optional[str] = Header(default=None),
    x_telegram_init_data: Optional[str] = Header(default=None, alias="X-Telegram-Init-Data"),
) -> Actor:
    """Allows ONLY Super Admin. Strictly returns HTTP 403 Forbidden for Staff and Customers."""
    actor = resolve_actor(authorization, x_telegram_init_data, strict=True)
    if actor.role == "guest":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bosh Admin avtorizatsiyasi talab qilinadi",
        )
    if actor.role != "super_admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Ruxsat yo‘q (403): Bu bo‘lim faqat Bosh Admin uchun mo‘ljallangan",
        )
    return actor


# ==================== TELEGRAM NOTIFICATIONS ====================

def _h(value: Any) -> str:
    """Escapes user-supplied text for Telegram parse_mode=HTML (a stray '<' would make Telegram reject the message)."""
    return html.escape(str(value if value is not None else ""), quote=False)


def _format_uzs(amount: int) -> str:
    return f"{int(amount):,}".replace(",", " ") + " so‘m"


async def send_telegram_message(chat_id: int, text: str) -> bool:
    token = get_bot_token()
    if not token or not chat_id:
        return False
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(
                url,
                json={
                    "chat_id": int(chat_id),
                    "text": text,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": True,
                },
            )
            if resp.status_code == 200:
                return True
            logger.warning("Telegram sendMessage failed (%s): %s", resp.status_code, resp.text)
            return False
    except Exception as exc:
        logger.warning("Telegram notification error: %s", exc)
        return False


async def notify_order_created(order: Dict[str, Any]) -> None:
    lines = [
        f"• {_h(it['title'])} ({_h(it['size'])}) × {it['qty']} — {_format_uzs(it['price'] * it['qty'])}"
        for it in order["items"]
    ]
    items_txt = "\n".join(lines)
    promo_line = (
        f"\n🎟 Promokod ({_h(order['promo_code'])}): -{_format_uzs(order['discount_amount'])}"
        if order["discount_amount"] > 0
        else ""
    )

    # 1. Notify customer if Telegram user ID is available
    if order.get("telegram_user_id"):
        customer_msg = (
            f"<b>MAXCOMFORT SPORTSWEAR</b>\n"
            f"✅ Buyurtmangiz qabul qilindi!\n\n"
            f"🧾 Buyurtma raqami: <code>{order['order_code']}</code>\n"
            f"📦 Holati: <b>{order['status']}</b>\n"
            f"💳 To‘lov turi: <b>{order['payment_method']}</b>\n\n"
            f"{items_txt}{promo_line}\n"
            f"🚚 Yetkazib berish: {_format_uzs(order['delivery_fee']) if order['delivery_fee'] else 'BEPUL'}\n"
            f"💰 Jami: <b>{_format_uzs(order['total_amount'])}</b>\n\n"
            f"Tez orada operatorimiz siz bilan bog‘lanadi."
        )
        await send_telegram_message(int(order["telegram_user_id"]), customer_msg)

    # 2. Notify Super Admins
    admin_msg = (
        f"🛒 <b>Yangi buyurtma — {order['order_code']}</b>\n\n"
        f"👤 Mijoz: {_h(order['customer_name'])}\n"
        f"📞 Telefon: {_h(order['customer_phone'])}\n"
        f"📍 Manzil: {_h(order['delivery_address'])}\n"
        + (f"📝 Izoh: {_h(order.get('delivery_note'))}\n" if order.get("delivery_note") else "")
        + f"💳 To‘lov: {_h(order['payment_method'])}\n\n"
        f"{items_txt}{promo_line}\n"
        f"💰 Jami: <b>{_format_uzs(order['total_amount'])}</b>"
    )
    admin_ids = sorted(get_admin_ids())
    if admin_ids:
        await asyncio.gather(*(send_telegram_message(aid, admin_msg) for aid in admin_ids))


async def notify_low_stock(alerts: List[Dict[str, Any]]) -> None:
    if not alerts:
        return
    lines = [
        f"• {_h(a['title'])} — o‘lcham <b>{_h(a['size'])}</b>: {a['left']} dona qoldi"
        for a in alerts
    ]
    text = "⚠️ <b>Omborda kam qoldi</b>\n\n" + "\n".join(lines) + "\n\nAdmin panelda qoldiqni to‘ldiring."
    admin_ids = sorted(get_admin_ids())
    if admin_ids:
        await asyncio.gather(*(send_telegram_message(aid, text) for aid in admin_ids))


async def notify_customer_cancelled(order: Dict[str, Any]) -> None:
    text = (
        f"❌ <b>Mijoz buyurtmani bekor qildi — {_h(order['order_code'])}</b>\n\n"
        f"👤 {_h(order['customer_name'])} • {_h(order['customer_phone'])}\n"
        f"💰 {_format_uzs(order['total_amount'])}\n"
        f"📦 Qoldiq omborga qaytarildi."
    )
    admin_ids = sorted(get_admin_ids())
    if admin_ids:
        await asyncio.gather(*(send_telegram_message(aid, text) for aid in admin_ids))


async def notify_order_status_changed(order: Dict[str, Any], old_status: str) -> bool:
    if not order.get("telegram_user_id"):
        return False

    status_notes = {
        "Yangi": "🆕 Buyurtmangiz ko‘rib chiqilmoqda.",
        "Tasdiqlandi": "✅ Buyurtmangiz tasdiqlandi va yig‘ilmoqda!",
        "Yetkazilmoqda": "🚚 Buyurtmangiz kuryerga topshirildi va yo‘lda!",
        "Yakunlandi": "🎉 Buyurtmangiz muvaffaqiyatli yetkazildi! Xaridingiz uchun rahmat!",
        "Bekor qilindi": "❌ Buyurtmangiz bekor qilindi. Savollar bo‘lsa biz bilan bog‘laning.",
    }
    note = status_notes.get(order["status"], f"Buyurtma holati yangilandi: {order['status']}")
    text = (
        f"<b>MAXCOMFORT SPORTSWEAR</b>\n\n"
        f"{note}\n\n"
        f"🧾 Buyurtma: <code>{order['order_code']}</code>\n"
        f"🔄 Holat: {old_status} → <b>{order['status']}</b>\n"
        f"💰 Summa: <b>{_format_uzs(order['total_amount'])}</b>"
    )
    return await send_telegram_message(int(order["telegram_user_id"]), text)


# ==================== PYDANTIC SCHEMAS ====================

class LoginRequest(BaseModel):
    username: str
    password: str


class PromoValidateRequest(BaseModel):
    code: str
    subtotal: int = Field(ge=0)


class OrderItemRequest(BaseModel):
    product_id: int
    size: str
    qty: int = Field(ge=1, le=50)


class CreateOrderRequest(BaseModel):
    customer_name: str = Field(min_length=2, max_length=120)
    customer_phone: str = Field(min_length=7, max_length=32)
    delivery_address: str = Field(min_length=4, max_length=300)
    delivery_note: str = Field(default="", max_length=300)
    payment_method: str
    items: List[OrderItemRequest] = Field(min_length=1)
    promo_code: str = Field(default="", max_length=40)


class ProductPayload(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    subtitle: str = Field(default="", max_length=180)
    category: str = Field(default="Krossovkalar", max_length=60)
    price: int = Field(gt=0)
    old_price: Optional[int] = Field(default=None, ge=0)
    color: str = Field(default="", max_length=80)
    badge: str = Field(default="", max_length=40)
    description: str = Field(default="", max_length=2000)
    image_url: str = Field(min_length=1, max_length=1000)
    gallery: Optional[List[str]] = None
    sizes: Dict[str, int] = Field(default_factory=lambda: {"OS": 0})
    is_active: bool = True


class OrderStatusPayload(BaseModel):
    status: str


class StaffCreatePayload(BaseModel):
    telegram_id: int = Field(gt=0)
    name: str = Field(min_length=2, max_length=120)
    position: str = Field(default="Mahsulot menejeri", max_length=120)


class SettingsUpdatePayload(BaseModel):
    settings: Dict[str, Any]


class CancelOrderPayload(BaseModel):
    phone: str = Field(default="", max_length=32)
    reason: str = Field(default="", max_length=200)


class ReviewPayload(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=1000)


class PromoPayload(BaseModel):
    code: str = Field(min_length=3, max_length=30)
    kind: str = Field(default="percent")
    value: int = Field(gt=0)
    min_subtotal: int = Field(default=0, ge=0)
    max_uses: int = Field(default=0, ge=0)
    expires_at: str = Field(default="", max_length=10)
    is_active: bool = True


class ResetStorePayload(BaseModel):
    clear_orders: bool = False
    clear_staff: bool = False


# ==================== FASTAPI APP ====================

@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    if get_admin_credentials()[1] in INSECURE_DEFAULT_PASSWORDS:
        logger.warning("XAVFSIZLIK: ADMIN_PASSWORD standart/oddiy qiymatda — .env orqali kuchli parol o‘rnating!")
    if os.getenv("SECRET_KEY", "").strip() in INSECURE_DEFAULT_SECRETS:
        logger.warning("XAVFSIZLIK: SECRET_KEY standart qiymatda — admin tokenlarini soxtalashtirish mumkin. Tasodifiy kalit o‘rnating!")
    if not get_bot_token():
        logger.warning("BOT_TOKEN sozlanmagan — Telegram auto-login va bildirishnomalar ishlamaydi")
    logger.info("MAXCOMFORT SPORTSWEAR database initialized at %s", db.get_db_path())
    yield


app = FastAPI(
    title="MAXCOMFORT SPORTSWEAR API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# -------------------- Health & Storefront --------------------

@app.get("/api/health")
def health_check():
    return {"status": "ok", "service": "MAXCOMFORT SPORTSWEAR"}


@app.get("/api/store/bootstrap")
def store_bootstrap(actor: Actor = Depends(get_optional_actor)):
    return {
        "settings": db.get_settings(),
        "categories": db.CATEGORIES,
        "payment_methods": db.PAYMENT_METHODS,
        "order_statuses": db.ORDER_STATUSES,
        "products": db.list_products(sort="popular"),
        "actor": {
            "authenticated": actor.role in ("super_admin", "staff"),
            "role": actor.role,
            "name": actor.name,
            "telegram_id": actor.telegram_id,
            "telegram_username": actor.telegram_username,
            "auth_method": actor.auth_method,
            "permissions": actor.permissions,
        },
    }


@app.get("/api/products")
def api_list_products(
    q: str = Query(default=""),
    category: str = Query(default=""),
    badge: str = Query(default=""),
    sort: str = Query(default="popular"),
    in_stock: bool = Query(default=False),
):
    return {
        "products": db.list_products(
            q=q,
            category=category,
            badge=badge,
            sort=sort,
            in_stock_only=in_stock,
            include_inactive=False,
        )
    }


@app.get("/api/products/{product_id}")
def api_get_product(product_id: int):
    product = db.get_product(product_id)
    if not product or not product["is_active"]:
        raise HTTPException(status_code=404, detail="Mahsulot topilmadi")
    return {"product": product}


@app.get("/api/products/{product_id}/related")
def api_related_products(product_id: int):
    return {"products": db.list_related_products(product_id)}


@app.get("/api/products/{product_id}/reviews")
def api_product_reviews(product_id: int, actor: Actor = Depends(get_optional_actor)):
    data = db.list_reviews(product_id)
    my_review = None
    can_review = False
    if actor.telegram_id is not None:
        my_review = next(
            (r for r in data["reviews"] if r["telegram_user_id"] == actor.telegram_id), None
        )
        can_review = db.has_purchased_product(actor.telegram_id, product_id)
    # Telegram ID raqamlari ommaga ko‘rsatilmaydi
    for r in data["reviews"]:
        r.pop("telegram_user_id", None)
    if my_review:
        my_review = {k: v for k, v in my_review.items() if k != "telegram_user_id"}
    return {**data, "can_review": can_review, "my_review": my_review}


@app.post("/api/products/{product_id}/reviews", status_code=status.HTTP_201_CREATED)
def api_add_review(
    product_id: int,
    payload: ReviewPayload,
    x_telegram_init_data: Optional[str] = Header(default=None, alias="X-Telegram-Init-Data"),
):
    actor = resolve_actor(None, x_telegram_init_data, strict=True)
    if actor.telegram_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sharh qoldirish uchun do‘konni Telegram orqali oching",
        )
    if not db.has_purchased_product(actor.telegram_id, product_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Sharhni faqat ushbu mahsulotni sotib olgan (yetkazilgan) mijozlar qoldira oladi",
        )
    try:
        review = db.upsert_review(
            product_id=product_id,
            telegram_user_id=actor.telegram_id,
            author_name=actor.name,
            rating=payload.rating,
            comment=payload.comment,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    review.pop("telegram_user_id", None)
    return {"review": review}


@app.post("/api/promo/validate")
def api_validate_promo(payload: PromoValidateRequest):
    return db.validate_promo_code(payload.code, payload.subtotal)


@app.post("/api/orders", status_code=status.HTTP_201_CREATED)
async def api_create_order(
    payload: CreateOrderRequest,
    background_tasks: BackgroundTasks,
    actor: Actor = Depends(get_optional_actor),
):
    try:
        order = db.create_order(
            customer_name=payload.customer_name,
            customer_phone=payload.customer_phone,
            delivery_address=payload.delivery_address,
            delivery_note=payload.delivery_note,
            payment_method=payload.payment_method,
            items=[item.model_dump() for item in payload.items],
            promo_code=payload.promo_code,
            telegram_user_id=actor.telegram_id,
            telegram_username=actor.telegram_username,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    low_stock = order.pop("low_stock_alerts", [])
    db.attach_timelines([order])
    # Telegram xabarlari javobni sekinlashtirmasligi uchun fon rejimida yuboriladi
    background_tasks.add_task(notify_order_created, order)
    if low_stock:
        background_tasks.add_task(notify_low_stock, low_stock)
    return {"order": order}


@app.get("/api/orders/my")
def api_my_orders(
    codes: str = Query(default=""),
    phone: str = Query(default=""),
    actor: Actor = Depends(get_optional_actor),
):
    code_list = [c.strip() for c in codes.split(",") if c.strip()] if codes else []
    # Buyurtma kodlari ketma-ket (MC-2026-1001, 1002, ...), shuning uchun mehmonga
    # faqat kod VA telefon raqami birga mos kelgan buyurtmalar ko‘rsatiladi.
    orders = db.lookup_customer_orders(
        telegram_user_id=actor.telegram_id,
        order_codes=code_list,
        phone=phone,
    )
    return {"orders": db.attach_timelines(orders)}


@app.post("/api/orders/{order_code}/cancel")
async def api_cancel_my_order(
    order_code: str,
    payload: CancelOrderPayload,
    background_tasks: BackgroundTasks,
    actor: Actor = Depends(get_optional_actor),
):
    try:
        order = db.cancel_order_by_customer(
            order_code,
            telegram_user_id=actor.telegram_id,
            phone=payload.phone,
            reason=payload.reason,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not order:
        # Egasi bo‘lmagan odamga buyurtma mavjudligini ham oshkor qilmaymiz
        raise HTTPException(status_code=404, detail="Buyurtma topilmadi")
    background_tasks.add_task(notify_customer_cancelled, order)
    return {"order": db.attach_timelines([order])[0]}


# -------------------- Auth Endpoints --------------------

@app.post("/api/auth/login")
def api_admin_login(payload: LoginRequest, request: Request):
    key = _client_key(request)
    if _login_locked(key):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Juda ko‘p noto‘g‘ri urinish. 5 daqiqadan so‘ng qayta urinib ko‘ring.",
        )
    expected_user, expected_pass = get_admin_credentials()
    if not (
        hmac.compare_digest(payload.username.strip().encode("utf-8"), expected_user.encode("utf-8"))
        and hmac.compare_digest(payload.password.strip().encode("utf-8"), expected_pass.encode("utf-8"))
    ):
        _login_failures.setdefault(key, []).append(time.time())
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Login yoki parol noto‘g‘ri",
        )
    _login_failures.pop(key, None)
    token = create_admin_token(expected_user)
    actor = Actor(role="super_admin", name="Bosh Admin", auth_method="password")
    return {
        "token": token,
        "actor": {
            "authenticated": True,
            "role": actor.role,
            "name": actor.name,
            "telegram_id": None,
            "auth_method": actor.auth_method,
            "permissions": actor.permissions,
        },
    }


@app.get("/api/auth/me")
def api_auth_me(
    authorization: Optional[str] = Header(default=None),
    x_telegram_init_data: Optional[str] = Header(default=None, alias="X-Telegram-Init-Data"),
):
    # If Telegram initData was explicitly provided, validate it strictly so tampered payloads return 401
    has_tg = bool(x_telegram_init_data and x_telegram_init_data.strip())
    has_bearer = bool(authorization and authorization.lower().startswith("bearer "))
    actor = resolve_actor(authorization, x_telegram_init_data, strict=(has_tg or has_bearer))
    return {
        "authenticated": actor.role in ("super_admin", "staff"),
        "role": actor.role,
        "name": actor.name,
        "telegram_id": actor.telegram_id,
        "telegram_username": actor.telegram_username,
        "auth_method": actor.auth_method,
        "permissions": actor.permissions,
    }


# -------------------- Products Management (Super Admin + Staff) --------------------

@app.get("/api/admin/products")
def api_admin_list_products(
    q: str = Query(default=""),
    category: str = Query(default=""),
    _actor: Actor = Depends(require_product_manager),
):
    return {
        "products": db.list_products(
            q=q,
            category=category,
            sort="newest",
            include_inactive=True,
        )
    }


@app.post("/api/admin/products", status_code=status.HTTP_201_CREATED)
def api_admin_create_product(
    payload: ProductPayload,
    actor: Actor = Depends(require_product_manager),
):
    product = db.create_product(
        payload.model_dump(),
        actor_name=actor.name,
        actor_role=actor.role,
        actor_telegram_id=actor.telegram_id,
    )
    return {"product": product}


@app.put("/api/admin/products/{product_id}")
def api_admin_update_product(
    product_id: int,
    payload: ProductPayload,
    actor: Actor = Depends(require_product_manager),
):
    product = db.update_product(
        product_id,
        payload.model_dump(),
        actor_name=actor.name,
        actor_role=actor.role,
        actor_telegram_id=actor.telegram_id,
    )
    if not product:
        raise HTTPException(status_code=404, detail="Mahsulot topilmadi")
    return {"product": product}


@app.post("/api/admin/upload")
async def api_admin_upload_image(
    file: UploadFile = File(...),
    _actor: Actor = Depends(require_product_manager),
):
    filename = file.filename or "upload.jpg"
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTS:
        raise HTTPException(
            status_code=400,
            detail="Faqat JPG, PNG, WEBP, GIF yoki AVIF rasm fayllari ruxsat etiladi",
        )
    if file.content_type and not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Yuklangan fayl rasm formatida emas")

    chunks: List[bytes] = []
    total = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=400, detail="Rasm hajmi 8 MB dan oshmasligi kerak")
        chunks.append(chunk)
    content = b"".join(chunks)
    if not content:
        raise HTTPException(status_code=400, detail="Bo‘sh fayl yuklandi")

    real_ext = _detect_image_ext(content)
    if not real_ext:
        raise HTTPException(status_code=400, detail="Fayl haqiqiy rasm emas yoki formati qo‘llab-quvvatlanmaydi")
    ext = real_ext  # kengaytma fayl nomidan emas, haqiqiy tarkibdan olinadi

    safe_name = f"{uuid.uuid4().hex}{ext}"
    dest = UPLOAD_DIR / safe_name
    dest.write_bytes(content)
    return {"url": f"/uploads/{safe_name}", "filename": safe_name, "size": len(content)}


# -------------------- Super Admin ONLY (Staff gets strict 403) --------------------

@app.delete("/api/admin/products/{product_id}")
def api_admin_delete_product(
    product_id: int,
    actor: Actor = Depends(require_super_admin),
):
    deleted = db.delete_product(
        product_id,
        actor_name=actor.name,
        actor_role=actor.role,
        actor_telegram_id=actor.telegram_id,
    )
    if not deleted:
        raise HTTPException(status_code=404, detail="Mahsulot topilmadi")
    return {"ok": True}


@app.get("/api/admin/stats")
def api_admin_stats(_actor: Actor = Depends(require_super_admin)):
    return db.get_admin_stats()


@app.get("/api/admin/audit")
def api_admin_audit(
    role: str = Query(default="all"),
    action: str = Query(default="all"),
    limit: int = Query(default=100, ge=1, le=500),
    _actor: Actor = Depends(require_super_admin),
):
    return {"logs": db.list_audit_logs(role=role, action=action, limit=limit)}


@app.get("/api/admin/orders")
def api_admin_list_orders(
    order_status: str = Query(default="", alias="status"),
    q: str = Query(default=""),
    _actor: Actor = Depends(require_super_admin),
):
    return {"orders": db.attach_timelines(db.list_orders(status=order_status, q=q))}


@app.patch("/api/admin/orders/{order_id}/status")
async def api_admin_update_order_status(
    order_id: int,
    payload: OrderStatusPayload,
    actor: Actor = Depends(require_super_admin),
):
    try:
        res = db.update_order_status(
            order_id,
            payload.status,
            actor_name=actor.name,
            actor_role=actor.role,
            actor_telegram_id=actor.telegram_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not res:
        raise HTTPException(status_code=404, detail="Buyurtma topilmadi")
    updated_order, old_status = res
    notified = await notify_order_status_changed(updated_order, old_status)
    return {"order": updated_order, "notified": notified}


@app.get("/api/admin/staff")
def api_admin_list_staff(_actor: Actor = Depends(require_super_admin)):
    return {"staff": db.list_staff()}


@app.post("/api/admin/staff", status_code=status.HTTP_201_CREATED)
def api_admin_add_staff(
    payload: StaffCreatePayload,
    actor: Actor = Depends(require_super_admin),
):
    if payload.telegram_id in get_admin_ids():
        raise HTTPException(
            status_code=400,
            detail="Ushbu Telegram ID allaqachon Bosh Admin (ADMIN_IDS) ro‘yxatida",
        )
    try:
        member = db.add_staff(
            telegram_id=payload.telegram_id,
            name=payload.name,
            position=payload.position,
            actor_name=actor.name,
            actor_role=actor.role,
            actor_telegram_id=actor.telegram_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"staff": member}


@app.delete("/api/admin/staff/{staff_id}")
def api_admin_remove_staff(
    staff_id: int,
    actor: Actor = Depends(require_super_admin),
):
    removed = db.remove_staff(
        staff_id,
        actor_name=actor.name,
        actor_role=actor.role,
        actor_telegram_id=actor.telegram_id,
    )
    if not removed:
        raise HTTPException(status_code=404, detail="Xodim topilmadi")
    return {"ok": True}


@app.get("/api/admin/promos")
def api_admin_list_promos(_actor: Actor = Depends(require_super_admin)):
    return {"promos": db.list_promo_codes()}


@app.post("/api/admin/promos", status_code=status.HTTP_201_CREATED)
def api_admin_create_promo(payload: PromoPayload, actor: Actor = Depends(require_super_admin)):
    try:
        promo = db.save_promo_code(
            payload.model_dump(),
            actor_name=actor.name,
            actor_role=actor.role,
            actor_telegram_id=actor.telegram_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"promo": promo}


@app.put("/api/admin/promos/{promo_id}")
def api_admin_update_promo(
    promo_id: int, payload: PromoPayload, actor: Actor = Depends(require_super_admin)
):
    try:
        promo = db.save_promo_code(
            payload.model_dump(),
            promo_id=promo_id,
            actor_name=actor.name,
            actor_role=actor.role,
            actor_telegram_id=actor.telegram_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not promo:
        raise HTTPException(status_code=404, detail="Promokod topilmadi")
    return {"promo": promo}


@app.delete("/api/admin/promos/{promo_id}")
def api_admin_delete_promo(promo_id: int, actor: Actor = Depends(require_super_admin)):
    if not db.delete_promo_code(
        promo_id, actor_name=actor.name, actor_role=actor.role, actor_telegram_id=actor.telegram_id
    ):
        raise HTTPException(status_code=404, detail="Promokod topilmadi")
    return {"ok": True}


@app.delete("/api/admin/reviews/{review_id}")
def api_admin_delete_review(review_id: int, actor: Actor = Depends(require_super_admin)):
    if not db.delete_review(
        review_id, actor_name=actor.name, actor_role=actor.role, actor_telegram_id=actor.telegram_id
    ):
        raise HTTPException(status_code=404, detail="Sharh topilmadi")
    return {"ok": True}


@app.get("/api/admin/settings")
def api_admin_get_settings(_actor: Actor = Depends(require_super_admin)):
    return {"settings": db.get_settings()}


@app.put("/api/admin/settings")
def api_admin_update_settings(
    payload: SettingsUpdatePayload,
    actor: Actor = Depends(require_super_admin),
):
    updated = db.update_settings(
        payload.settings,
        actor_name=actor.name,
        actor_role=actor.role,
        actor_telegram_id=actor.telegram_id,
    )
    return {"settings": updated}


@app.post("/api/admin/reset")
def api_admin_reset_store(
    payload: ResetStorePayload,
    actor: Actor = Depends(require_super_admin),
):
    result = db.reset_store(
        actor_name=actor.name,
        actor_role=actor.role,
        actor_telegram_id=actor.telegram_id,
        clear_orders=payload.clear_orders,
        clear_staff=payload.clear_staff,
    )
    return result


# -------------------- Static Files & SPA --------------------

app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")


@app.get("/")
def serve_index():
    index_path = PUBLIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend topilmadi")
    return FileResponse(str(index_path))


if __name__ == "__main__":
    import uvicorn

    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("server:app", host=host, port=port, reload=False)
