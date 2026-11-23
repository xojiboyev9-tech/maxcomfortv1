"""
MAXCOMFORT SPORTSWEAR — Telegram Bot (aiogram v3)
Launches the Telegram Mini App, serves customer order history & store info,
provides /myid for staff onboarding, and offers role-aware greetings.
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from typing import Set

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    MenuButtonWebApp,
    Message,
    WebAppInfo,
)
from dotenv import load_dotenv

import db

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("maxcomfort.bot")

router = Router()

STATUS_EMOJI = {
    "Yangi": "🆕",
    "Tasdiqlandi": "✅",
    "Yetkazilmoqda": "🚚",
    "Yakunlandi": "🎉",
    "Bekor qilindi": "❌",
}


def get_bot_token() -> str:
    return os.getenv("BOT_TOKEN", "").strip()


def get_webapp_url() -> str:
    explicit = os.getenv("WEBAPP_URL", "").strip()
    if explicit and "your-domain.example.com" not in explicit:
        return explicit.rstrip("/")
    railway_domain = os.getenv("RAILWAY_PUBLIC_DOMAIN", "").strip()
    if railway_domain:
        return f"https://{railway_domain}".rstrip("/")
    return explicit or "https://example.com"


def get_admin_ids() -> Set[int]:
    raw = os.getenv("ADMIN_IDS", "")
    ids: Set[int] = set()
    for part in raw.split(","):
        part = part.strip()
        if part.isdigit():
            ids.add(int(part))
    return ids


def format_uzs(amount: int) -> str:
    return f"{int(amount):,}".replace(",", " ") + " so‘m"


def build_main_keyboard(role: str) -> InlineKeyboardMarkup:
    webapp_url = get_webapp_url()
    open_label = "🛍 Do‘konni ochish"
    if role == "super_admin":
        open_label = "👑 Do‘kon va Bosh Admin paneli"
    elif role == "staff":
        open_label = "📦 Do‘kon va Xodim paneli"

    rows = [
        [
            InlineKeyboardButton(
                text=open_label,
                web_app=WebAppInfo(url=webapp_url),
            )
        ],
        [
            InlineKeyboardButton(text="📦 Buyurtmalarim", callback_data="my_orders"),
            InlineKeyboardButton(text="🎟 MAX10 chegirma", callback_data="promo_info"),
        ],
        [
            InlineKeyboardButton(text="📍 Aloqa va Manzil", callback_data="store_contact"),
        ],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def detect_user_role(user_id: int) -> str:
    if user_id in get_admin_ids():
        return "super_admin"
    if db.get_staff_by_telegram_id(user_id):
        return "staff"
    return "customer"


def render_orders_text(user_id: int) -> str:
    orders = db.list_orders(telegram_user_id=user_id)
    if not orders:
        return (
            "📦 <b>Buyurtmalarim</b>\n\n"
            "Sizda hozircha buyurtmalar yo‘q.\n"
            "Mini App orqali birinchi xaridingizni amalga oshiring va <code>MAX10</code> "
            "promokodi bilan <b>10% chegirma</b> oling!"
        )

    blocks = ["📦 <b>Sizning buyurtmalaringiz:</b>\n"]
    for order in orders[:8]:
        emoji = STATUS_EMOJI.get(order["status"], "📌")
        items_str = ", ".join(
            f"{it['title']} ({it['size']}) ×{it['qty']}" for it in order["items"]
        )
        blocks.append(
            f"{emoji} <b>{order['order_code']}</b> — <b>{order['status']}</b>\n"
            f"   Mahsulotlar: {items_str}\n"
            f"   To‘lov: {order['payment_method']} • Jami: <b>{format_uzs(order['total_amount'])}</b>\n"
            f"   Sana: {order['created_at']}"
        )
    return "\n\n".join(blocks)


def render_contact_text() -> str:
    s = db.get_settings()
    return (
        f"<b>{s.get('store_name', 'MAXCOMFORT SPORTSWEAR')}</b>\n\n"
        f"📞 Telefon: <b>{s.get('contact_phone', '+998 90 123 45 67')}</b>\n"
        f"💬 Telegram: {s.get('contact_telegram', '@maxcomfort_uz')}\n"
        f"📸 Instagram: {s.get('contact_instagram', '@maxcomfort.sportswear')}\n"
        f"📍 Manzil: {s.get('store_address', 'Toshkent sh.')}\n\n"
        f"🚚 Yetkazib berish: {format_uzs(int(s.get('delivery_fee', 35000)))} "
        f"({format_uzs(int(s.get('free_delivery_threshold', 1000000)))} dan yuqori — BEPUL)"
    )


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    user = message.from_user
    if not user:
        return
    role = detect_user_role(user.id)
    settings = db.get_settings()
    promo = settings.get("promo_code", "MAX10")
    discount = settings.get("promo_discount_percent", "10")

    role_note = ""
    if role == "super_admin":
        role_note = (
            "\n\n👑 <b>Bosh Admin sifatida tanildingiz.</b> "
            "Mini App ichida statistika, audit jurnali, buyurtmalar, xodimlar va sozlamalarga avtomatik kirish faol."
        )
    elif role == "staff":
        staff = db.get_staff_by_telegram_id(user.id)
        staff_name = staff["name"] if staff else user.first_name
        role_note = (
            f"\n\n🧑‍💼 <b>Xodim sifatida tanildingiz ({staff_name}).</b> "
            "Mini App ichida faqat Mahsulotlar bo‘limi siz uchun avtomatik ochiladi."
        )

    text = (
        f"Assalomu alaykum, <b>{user.first_name}</b>!\n\n"
        f"<b>MAXCOMFORT SPORTSWEAR</b> rasmiy Telegram do‘koniga xush kelibsiz.\n"
        f"Minimalist sport kiyimlari va yugurish krossovkalari — tez va qulay xarid.\n\n"
        f"🎟 <code>{promo}</code> promokodi bilan <b>{discount}% chegirma</b>!\n"
        f"💳 To‘lov turlari: <b>Click • Payme • Naqd</b>"
        f"{role_note}"
    )
    await message.answer(text, reply_markup=build_main_keyboard(role))


@router.message(Command("orders"))
async def cmd_orders(message: Message) -> None:
    if not message.from_user:
        return
    role = detect_user_role(message.from_user.id)
    await message.answer(
        render_orders_text(message.from_user.id),
        reply_markup=build_main_keyboard(role),
    )


@router.message(Command("myid"))
async def cmd_myid(message: Message) -> None:
    if not message.from_user:
        return
    role = detect_user_role(message.from_user.id)
    role_label = {
        "super_admin": "Bosh Admin (Super Admin)",
        "staff": "Xodim (Staff)",
        "customer": "Mijoz",
    }.get(role, "Mijoz")
    await message.answer(
        f"🆔 Sizning Telegram ID raqamingiz: <code>{message.from_user.id}</code>\n"
        f"👤 Rolingiz: <b>{role_label}</b>\n\n"
        f"Agar xodim sifatida qo‘shilmoqchi bo‘lsangiz, ushbu ID raqamni Bosh Adminga yuboring."
    )


@router.message(Command("contact", "help"))
async def cmd_contact(message: Message) -> None:
    if not message.from_user:
        return
    role = detect_user_role(message.from_user.id)
    await message.answer(render_contact_text(), reply_markup=build_main_keyboard(role))


@router.message(Command("stats"))
async def cmd_stats(message: Message) -> None:
    """Quick KPI summary strictly restricted to Super Admins (ADMIN_IDS)."""
    if not message.from_user or message.from_user.id not in get_admin_ids():
        await message.answer("⛔️ Bu buyruq faqat Bosh Admin uchun ruxsat etilgan.")
        return

    stats = db.get_admin_stats()
    kpi = stats["kpi"]
    text = (
        "📊 <b>MAXCOMFORT — Tezkor KPI Hisobot</b>\n\n"
        f"💰 Umumiy tushum: <b>{format_uzs(kpi['total_revenue'])}</b>\n"
        f"✅ Yakunlangan tushum: <b>{format_uzs(kpi['completed_revenue'])}</b>\n"
        f"🧾 Buyurtmalar: <b>{kpi['total_orders']}</b> (Faol: {kpi['active_orders']})\n"
        f"📈 O‘rtacha chek: <b>{format_uzs(kpi['avg_order_value'])}</b>\n"
        f"👟 Mahsulotlar: <b>{kpi['active_products']}</b> (Omborda: {kpi['total_stock_units']} dona)\n"
        f"🧑‍💼 Xodimlar: <b>{kpi['staff_count']}</b>"
    )
    await message.answer(text)


@router.callback_query(F.data == "my_orders")
async def cb_my_orders(callback: CallbackQuery) -> None:
    if not callback.from_user or not callback.message:
        return
    await callback.answer()
    await callback.message.answer(render_orders_text(callback.from_user.id))


@router.callback_query(F.data == "promo_info")
async def cb_promo_info(callback: CallbackQuery) -> None:
    if not callback.message:
        return
    s = db.get_settings()
    code = s.get("promo_code", "MAX10")
    pct = s.get("promo_discount_percent", "10")
    await callback.answer()
    await callback.message.answer(
        f"🎟 <b>Promokod: <code>{code}</code></b>\n\n"
        f"Savatda <code>{code}</code> kodini kiriting va barcha mahsulotlarga "
        f"<b>{pct}% chegirma</b>ga ega bo‘ling!"
    )


@router.callback_query(F.data == "store_contact")
async def cb_store_contact(callback: CallbackQuery) -> None:
    if not callback.message:
        return
    await callback.answer()
    await callback.message.answer(render_contact_text())


async def main() -> None:
    token = get_bot_token()
    if not token or "ExampleBotToken" in token:
        logger.error("BOT_TOKEN .env faylida to‘g‘ri ko‘rsatilmagan!")
        sys.exit(1)

    db.init_db()
    bot = Bot(
        token=token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()
    dp.include_router(router)

    webapp_url = get_webapp_url()
    if webapp_url.startswith("https://"):
        try:
            await bot.set_chat_menu_button(
                menu_button=MenuButtonWebApp(
                    text="Do‘kon",
                    web_app=WebAppInfo(url=webapp_url),
                )
            )
            logger.info("Telegram MenuButtonWebApp configured -> %s", webapp_url)
        except Exception as exc:
            logger.warning("Could not set MenuButtonWebApp: %s", exc)

    logger.info("MAXCOMFORT SPORTSWEAR Telegram Bot is starting polling...")
    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
