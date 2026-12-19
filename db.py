"""
MAXCOMFORT SPORTSWEAR — SQLite Database Layer
Handles schema initialization, seed catalog, atomic inventory/order management,
staff RBAC persistence, store settings, KPI analytics, and audit logging.
"""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional, Tuple

ORDER_STATUSES = [
    "Yangi",
    "Tasdiqlandi",
    "Yetkazilmoqda",
    "Yakunlandi",
    "Bekor qilindi",
]

PAYMENT_METHODS = ["Click", "Payme", "Naqd"]

CATEGORIES = ["Krossovkalar", "Sport kiyimlari", "Aksessuarlar"]

DEFAULT_SETTINGS: Dict[str, str] = {
    "store_name": "MAXCOMFORT SPORTSWEAR",
    "announcement": "MAX10 promokodi bilan 10% chegirma • 1 000 000 so‘mdan yuqori buyurtmalarga yetkazib berish BEPUL",
    "hero_eyebrow": "YANGI KOLLEKSIYA 2026",
    "hero_title": "HARAKATDA CHEKSIZ QULAYLIK.",
    "hero_subtitle": "Minimalist dizayn va yuqori texnologik matolar. Yugurish, mashg‘ulot va kundalik uslub uchun mukammal tanlov.",
    "hero_cta": "Kolleksiyani ko‘rish",
    "hero_image": "https://images.unsplash.com/photo-1556906781-9a412961c28c?auto=format&fit=crop&w=1600&q=85",
    "delivery_fee": "35000",
    "free_delivery_threshold": "1000000",
    "promo_code": "MAX10",
    "promo_discount_percent": "10",
    "contact_phone": "+998 90 123 45 67",
    "contact_telegram": "@maxcomfort_uz",
    "contact_instagram": "@maxcomfort.sportswear",
    "store_address": "Toshkent sh., Amir Temur shoh ko‘chasi, 108",
    "low_stock_threshold": "2",
}

PROMO_KINDS = ["percent", "fixed"]

SEED_PRODUCTS: List[Dict[str, Any]] = [
    {
        "title": "MaxComfort Air Velocity Navy",
        "subtitle": "Erkaklar yugurish krossovkasi",
        "category": "Krossovkalar",
        "price": 1290000,
        "old_price": 1490000,
        "color": "To‘q ko‘k / Oq",
        "badge": "Hit",
        "description": "Ultra-yengil havo o‘tkazuvchi engineered-mesh ustki qism va ikki qavatli amortizatsiya tagligi. Uzoq masofaga yugurish va kun bo‘yi faol harakat uchun yaratilgan.",
        "image_url": "https://images.unsplash.com/photo-1542291026-7eec264c27ff?auto=format&fit=crop&w=900&q=85",
        "gallery": [
            "https://images.unsplash.com/photo-1542291026-7eec264c27ff?auto=format&fit=crop&w=900&q=85",
            "https://images.unsplash.com/photo-1606107557195-0e29a4b5b4aa?auto=format&fit=crop&w=900&q=85",
        ],
        "sizes": {"39": 4, "40": 7, "41": 9, "42": 6, "43": 3, "44": 0},
        "sold_count": 42,
    },
    {
        "title": "MaxComfort Carbon Glide Pro",
        "subtitle": "Marafon va tezkor yugurish",
        "category": "Krossovkalar",
        "price": 1590000,
        "old_price": None,
        "color": "Oq / Kumush / Navy",
        "badge": "Yangi",
        "description": "Karbon plastinali zamonaviy poyga krossovkasi. Har bir qadamda maksimal energiya qaytishi va oyoqni mustahkam ushlab turuvchi anatomik qolip.",
        "image_url": "https://images.unsplash.com/photo-1600185365926-3a2ce3cdb9eb?auto=format&fit=crop&w=900&q=85",
        "gallery": [
            "https://images.unsplash.com/photo-1600185365926-3a2ce3cdb9eb?auto=format&fit=crop&w=900&q=85",
        ],
        "sizes": {"39": 2, "40": 5, "41": 6, "42": 4, "43": 2, "44": 1},
        "sold_count": 28,
    },
    {
        "title": "MaxComfort Stealth Knit Runner",
        "subtitle": "Kundalik va zal krossovkasi",
        "category": "Krossovkalar",
        "price": 1090000,
        "old_price": 1250000,
        "color": "Qora / Grafit",
        "badge": "Chegirma",
        "description": "Choksiz trikotaj ustki qism oyoq shaklini mukammal takrorlaydi. Sirpanmaydigan rezina taglik fitnes zali va shahar ko‘chalari uchun mos.",
        "image_url": "https://images.unsplash.com/photo-1491553895911-0055eca6402d?auto=format&fit=crop&w=900&q=85",
        "gallery": [
            "https://images.unsplash.com/photo-1491553895911-0055eca6402d?auto=format&fit=crop&w=900&q=85",
        ],
        "sizes": {"38": 3, "39": 5, "40": 8, "41": 6, "42": 5, "43": 0},
        "sold_count": 35,
    },
    {
        "title": "MaxComfort Court Minimal Low",
        "subtitle": "Uniseks sport krossovkasi",
        "category": "Krossovkalar",
        "price": 980000,
        "old_price": None,
        "color": "Oq / Kulrang",
        "badge": "",
        "description": "Minimalist siluetdagi klassik kort krossovkasi. Premium eko-charm va yumshoq ichki patak kunlik kiyishda yuqori qulaylik beradi.",
        "image_url": "https://images.unsplash.com/photo-1549298916-b41d501d3772?auto=format&fit=crop&w=900&q=85",
        "gallery": [
            "https://images.unsplash.com/photo-1549298916-b41d501d3772?auto=format&fit=crop&w=900&q=85",
        ],
        "sizes": {"37": 4, "38": 6, "39": 5, "40": 4, "41": 3, "42": 2},
        "sold_count": 19,
    },
    {
        "title": "MaxComfort Tech Fleece Hoodie",
        "subtitle": "Texnologik sport xudi",
        "category": "Sport kiyimlari",
        "price": 790000,
        "old_price": 890000,
        "color": "To‘q ko‘k (#0A1D3D)",
        "badge": "Hit",
        "description": "Ikki tomonlama silliq Tech Fleece matosi vazn qo‘shmasdan issiqlikni saqlaydi. Zamokli yon cho‘ntaklar va minimalist bichim.",
        "image_url": "https://images.unsplash.com/photo-1556821840-3a63f95609a7?auto=format&fit=crop&w=900&q=85",
        "gallery": [
            "https://images.unsplash.com/photo-1556821840-3a63f95609a7?auto=format&fit=crop&w=900&q=85",
        ],
        "sizes": {"S": 5, "M": 9, "L": 8, "XL": 4, "XXL": 2},
        "sold_count": 31,
    },
    {
        "title": "MaxComfort Aero Dry-Fit Futbolka",
        "subtitle": "Tez quriydigan mashg‘ulot futbolkasi",
        "category": "Sport kiyimlari",
        "price": 320000,
        "old_price": None,
        "color": "Oq / Navy detallar",
        "badge": "Yangi",
        "description": "Namlikni tez bug‘latuvchi Aero-Dry mikro-to‘r mato. Intensiv mashg‘ulotlar paytida tanani salqin va quruq saqlaydi.",
        "image_url": "https://images.unsplash.com/photo-1521572163474-6864f9cf17ab?auto=format&fit=crop&w=900&q=85",
        "gallery": [
            "https://images.unsplash.com/photo-1521572163474-6864f9cf17ab?auto=format&fit=crop&w=900&q=85",
        ],
        "sizes": {"S": 10, "M": 14, "L": 12, "XL": 7, "XXL": 3},
        "sold_count": 54,
    },
    {
        "title": "MaxComfort Motion Tracksuit Set",
        "subtitle": "Sport kostyum (kurtka + shim)",
        "category": "Sport kiyimlari",
        "price": 1150000,
        "old_price": 1350000,
        "color": "Qora / Oq chiziq",
        "badge": "Chegirma",
        "description": "Elastik to‘rt tomonlama cho‘ziluvchi premium sport kostyumi. Shamoldan himoyalovchi yengil qatlam va zamonaviy toraytirilgan shim.",
        "image_url": "https://images.unsplash.com/photo-1515886657613-9f3515b0c78f?auto=format&fit=crop&w=900&q=85",
        "gallery": [
            "https://images.unsplash.com/photo-1515886657613-9f3515b0c78f?auto=format&fit=crop&w=900&q=85",
        ],
        "sizes": {"S": 3, "M": 6, "L": 7, "XL": 4, "XXL": 0},
        "sold_count": 24,
    },
    {
        "title": "MaxComfort Flex Pro Shortik",
        "subtitle": "Yugurish va zal shortigi",
        "category": "Sport kiyimlari",
        "price": 390000,
        "old_price": None,
        "color": "Grafit kulrang",
        "badge": "",
        "description": "Harakatni cheklamaydigan yengil elastik mato, ichki telefon cho‘ntagi va yumshoq belbog‘ bilan jihozlangan.",
        "image_url": "https://images.unsplash.com/photo-1591195853828-11db59a44f6b?auto=format&fit=crop&w=900&q=85",
        "gallery": [
            "https://images.unsplash.com/photo-1591195853828-11db59a44f6b?auto=format&fit=crop&w=900&q=85",
        ],
        "sizes": {"S": 6, "M": 11, "L": 9, "XL": 5},
        "sold_count": 27,
    },
    {
        "title": "MaxComfort Elite Gym Duffel 40L",
        "subtitle": "Suv o‘tkazmas sport sumkasi",
        "category": "Aksessuarlar",
        "price": 540000,
        "old_price": 620000,
        "color": "Qora / To‘q ko‘k",
        "badge": "Hit",
        "description": "Krossovkalar uchun alohida shamollatiladigan bo‘linma, noutbuk cho‘ntagi va suv o‘tkazmaydigan mustahkam taglik.",
        "image_url": "https://images.unsplash.com/photo-1553062407-98eeb64c6a62?auto=format&fit=crop&w=900&q=85",
        "gallery": [
            "https://images.unsplash.com/photo-1553062407-98eeb64c6a62?auto=format&fit=crop&w=900&q=85",
        ],
        "sizes": {"OS": 14},
        "sold_count": 22,
    },
    {
        "title": "MaxComfort Performance Cap & Socks",
        "subtitle": "Yugurish kepkasi + 3 juft paypoq",
        "category": "Aksessuarlar",
        "price": 240000,
        "old_price": None,
        "color": "To‘q ko‘k / Oq",
        "badge": "Yangi",
        "description": "Quyoshdan himoyalovchi yengil Aero kepka va anatomik kompressiyali 3 juft sport paypog‘i to‘plami.",
        "image_url": "https://images.unsplash.com/photo-1588850561407-ed78c282e89b?auto=format&fit=crop&w=900&q=85",
        "gallery": [
            "https://images.unsplash.com/photo-1588850561407-ed78c282e89b?auto=format&fit=crop&w=900&q=85",
        ],
        "sizes": {"OS": 20},
        "sold_count": 38,
    },
]

SEED_ORDERS: List[Dict[str, Any]] = [
    {
        "order_code": "MC-2026-1001",
        "telegram_user_id": None,
        "telegram_username": "jasur_run",
        "customer_name": "Jasur Karimov",
        "customer_phone": "+998 90 441 22 10",
        "delivery_address": "Toshkent, Yunusobod 11-kvartal, 18-uy",
        "delivery_note": "Kechki 18:00 dan keyin yetkazing",
        "payment_method": "Click",
        "items": [
            {
                "product_id": 1,
                "title": "MaxComfort Air Velocity Navy",
                "category": "Krossovkalar",
                "size": "42",
                "qty": 1,
                "price": 1290000,
                "image_url": SEED_PRODUCTS[0]["image_url"],
            }
        ],
        "subtotal": 1290000,
        "promo_code": "MAX10",
        "discount_amount": 129000,
        "delivery_fee": 0,
        "total_amount": 1161000,
        "status": "Yakunlandi",
    },
    {
        "order_code": "MC-2026-1002",
        "telegram_user_id": None,
        "telegram_username": "madina_fit",
        "customer_name": "Madina Rustamova",
        "customer_phone": "+998 93 778 55 04",
        "delivery_address": "Toshkent, Chilonzor 5-mavze, 42-uy",
        "delivery_note": "",
        "payment_method": "Payme",
        "items": [
            {
                "product_id": 5,
                "title": "MaxComfort Tech Fleece Hoodie",
                "category": "Sport kiyimlari",
                "size": "M",
                "qty": 1,
                "price": 790000,
                "image_url": SEED_PRODUCTS[4]["image_url"],
            },
            {
                "product_id": 9,
                "title": "MaxComfort Elite Gym Duffel 40L",
                "category": "Aksessuarlar",
                "size": "OS",
                "qty": 1,
                "price": 540000,
                "image_url": SEED_PRODUCTS[8]["image_url"],
            },
        ],
        "subtotal": 1330000,
        "promo_code": "MAX10",
        "discount_amount": 133000,
        "delivery_fee": 0,
        "total_amount": 1197000,
        "status": "Yetkazilmoqda",
    },
    {
        "order_code": "MC-2026-1003",
        "telegram_user_id": None,
        "telegram_username": "sardor_uz",
        "customer_name": "Sardor Alimov",
        "customer_phone": "+998 97 310 88 91",
        "delivery_address": "Toshkent, Mirzo Ulug‘bek tumani, Buyuk Ipak Yo‘li 64",
        "delivery_note": "Naqd to‘lov kuryerga",
        "payment_method": "Naqd",
        "items": [
            {
                "product_id": 6,
                "title": "MaxComfort Aero Dry-Fit Futbolka",
                "category": "Sport kiyimlari",
                "size": "L",
                "qty": 2,
                "price": 320000,
                "image_url": SEED_PRODUCTS[5]["image_url"],
            }
        ],
        "subtotal": 640000,
        "promo_code": "",
        "discount_amount": 0,
        "delivery_fee": 35000,
        "total_amount": 675000,
        "status": "Yangi",
    },
]


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def get_db_path() -> Path:
    raw = os.getenv("DB_PATH", "data/maxcomfort.db")
    path = Path(raw)
    if not path.is_absolute():
        path = Path(__file__).resolve().parent / path
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def get_conn() -> Generator[sqlite3.Connection, None, None]:
    conn = sqlite3.connect(str(get_db_path()), timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _parse_product(row: sqlite3.Row) -> Dict[str, Any]:
    sizes = json.loads(row["sizes_json"] or "{}")
    gallery = json.loads(row["gallery_json"] or "[]")
    total_stock = sum(max(0, int(v)) for v in sizes.values())
    return {
        "id": row["id"],
        "title": row["title"],
        "subtitle": row["subtitle"] or "",
        "category": row["category"],
        "price": int(row["price"]),
        "old_price": int(row["old_price"]) if row["old_price"] is not None else None,
        "color": row["color"] or "",
        "badge": row["badge"] or "",
        "description": row["description"] or "",
        "image_url": row["image_url"],
        "gallery": gallery if gallery else [row["image_url"]],
        "sizes": {str(k): int(v) for k, v in sizes.items()},
        "total_stock": total_stock,
        "is_active": bool(row["is_active"]),
        "sold_count": int(row["sold_count"] or 0),
        "created_by": row["created_by"] or "system",
        "updated_by": row["updated_by"] or "system",
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _parse_order(row: sqlite3.Row) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "order_code": row["order_code"],
        "telegram_user_id": row["telegram_user_id"],
        "telegram_username": row["telegram_username"] or "",
        "customer_name": row["customer_name"],
        "customer_phone": row["customer_phone"],
        "delivery_address": row["delivery_address"],
        "delivery_note": row["delivery_note"] or "",
        "payment_method": row["payment_method"],
        "items": json.loads(row["items_json"] or "[]"),
        "subtotal": int(row["subtotal"]),
        "promo_code": row["promo_code"] or "",
        "discount_amount": int(row["discount_amount"] or 0),
        "delivery_fee": int(row["delivery_fee"] or 0),
        "total_amount": int(row["total_amount"]),
        "status": row["status"],
        "stock_deducted": bool(row["stock_deducted"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _parse_audit(row: sqlite3.Row) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "actor_name": row["actor_name"],
        "actor_role": row["actor_role"],
        "actor_telegram_id": row["actor_telegram_id"],
        "action": row["action"],
        "entity_type": row["entity_type"],
        "entity_id": row["entity_id"] or "",
        "entity_title": row["entity_title"] or "",
        "details": json.loads(row["details_json"] or "{}"),
        "created_at": row["created_at"],
    }


def record_audit(
    conn: sqlite3.Connection,
    *,
    actor_name: str,
    actor_role: str,
    actor_telegram_id: Optional[int],
    action: str,
    entity_type: str,
    entity_id: Any = "",
    entity_title: str = "",
    details: Optional[Dict[str, Any]] = None,
) -> int:
    cur = conn.execute(
        """
        INSERT INTO audit_logs (
            actor_name, actor_role, actor_telegram_id,
            action, entity_type, entity_id, entity_title,
            details_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            actor_name,
            actor_role,
            actor_telegram_id,
            action,
            entity_type,
            str(entity_id) if entity_id is not None else "",
            entity_title,
            json.dumps(details or {}, ensure_ascii=False),
            utc_now(),
        ),
    )
    return int(cur.lastrowid)


def init_db() -> None:
    """Create schema if missing and seed initial catalog/settings on first run."""
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                subtitle TEXT DEFAULT '',
                category TEXT NOT NULL,
                price INTEGER NOT NULL,
                old_price INTEGER DEFAULT NULL,
                color TEXT DEFAULT '',
                badge TEXT DEFAULT '',
                description TEXT DEFAULT '',
                image_url TEXT NOT NULL,
                gallery_json TEXT DEFAULT '[]',
                sizes_json TEXT NOT NULL DEFAULT '{}',
                is_active INTEGER NOT NULL DEFAULT 1,
                sold_count INTEGER NOT NULL DEFAULT 0,
                created_by TEXT DEFAULT 'system',
                updated_by TEXT DEFAULT 'system',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_code TEXT UNIQUE NOT NULL,
                telegram_user_id INTEGER DEFAULT NULL,
                telegram_username TEXT DEFAULT '',
                customer_name TEXT NOT NULL,
                customer_phone TEXT NOT NULL,
                delivery_address TEXT NOT NULL,
                delivery_note TEXT DEFAULT '',
                payment_method TEXT NOT NULL,
                items_json TEXT NOT NULL,
                subtotal INTEGER NOT NULL,
                promo_code TEXT DEFAULT '',
                discount_amount INTEGER NOT NULL DEFAULT 0,
                delivery_fee INTEGER NOT NULL DEFAULT 0,
                total_amount INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'Yangi',
                stock_deducted INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS staff (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id INTEGER UNIQUE NOT NULL,
                name TEXT NOT NULL,
                position TEXT DEFAULT 'Mahsulot menejeri',
                added_by TEXT DEFAULT 'Bosh Admin',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor_name TEXT NOT NULL,
                actor_role TEXT NOT NULL,
                actor_telegram_id INTEGER DEFAULT NULL,
                action TEXT NOT NULL,
                entity_type TEXT NOT NULL,
                entity_id TEXT DEFAULT '',
                entity_title TEXT DEFAULT '',
                details_json TEXT DEFAULT '{}',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS promo_codes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT UNIQUE NOT NULL,
                kind TEXT NOT NULL DEFAULT 'percent',
                value INTEGER NOT NULL,
                min_subtotal INTEGER NOT NULL DEFAULT 0,
                max_uses INTEGER NOT NULL DEFAULT 0,
                used_count INTEGER NOT NULL DEFAULT 0,
                expires_at TEXT DEFAULT '',
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS order_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                status TEXT NOT NULL,
                note TEXT DEFAULT '',
                actor_role TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                telegram_user_id INTEGER NOT NULL,
                author_name TEXT NOT NULL,
                rating INTEGER NOT NULL,
                comment TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(product_id, telegram_user_id)
            );

            CREATE INDEX IF NOT EXISTS idx_order_events_order ON order_events(order_id);
            CREATE INDEX IF NOT EXISTS idx_reviews_product ON reviews(product_id);
            CREATE INDEX IF NOT EXISTS idx_products_category ON products(category);
            CREATE INDEX IF NOT EXISTS idx_orders_tg_user ON orders(telegram_user_id);
            CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
            CREATE INDEX IF NOT EXISTS idx_staff_tg_id ON staff(telegram_id);
            CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs(created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_audit_role ON audit_logs(actor_role);
            """
        )

        now = utc_now()
        for key, value in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value, updated_at) VALUES (?, ?, ?)",
                (key, value, now),
            )

        prod_count = conn.execute("SELECT COUNT(*) AS cnt FROM products").fetchone()["cnt"]
        if prod_count == 0:
            _seed_products_and_orders(conn)

        # Mavjud bazalar uchun: sozlamalardagi asosiy promokodni promo_codes jadvaliga ko‘chirish
        promo_count = conn.execute("SELECT COUNT(*) AS cnt FROM promo_codes").fetchone()["cnt"]
        if promo_count == 0:
            _sync_featured_promo(conn)


def _seed_products_and_orders(conn: sqlite3.Connection, seed_orders: bool = True) -> None:
    now = utc_now()
    for p in SEED_PRODUCTS:
        conn.execute(
            """
            INSERT INTO products (
                title, subtitle, category, price, old_price, color, badge,
                description, image_url, gallery_json, sizes_json, is_active,
                sold_count, created_by, updated_by, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, 'Bosh Admin', 'Bosh Admin', ?, ?)
            """,
            (
                p["title"],
                p["subtitle"],
                p["category"],
                p["price"],
                p["old_price"],
                p["color"],
                p["badge"],
                p["description"],
                p["image_url"],
                json.dumps(p["gallery"], ensure_ascii=False),
                json.dumps(p["sizes"], ensure_ascii=False),
                p["sold_count"],
                now,
                now,
            ),
        )

    if seed_orders:
        order_count = conn.execute("SELECT COUNT(*) AS cnt FROM orders").fetchone()["cnt"]
        if order_count == 0:
            for o in SEED_ORDERS:
                conn.execute(
                    """
                    INSERT INTO orders (
                        order_code, telegram_user_id, telegram_username,
                        customer_name, customer_phone, delivery_address, delivery_note,
                        payment_method, items_json, subtotal, promo_code,
                        discount_amount, delivery_fee, total_amount, status,
                        stock_deducted, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                    """,
                    (
                        o["order_code"],
                        o["telegram_user_id"],
                        o["telegram_username"],
                        o["customer_name"],
                        o["customer_phone"],
                        o["delivery_address"],
                        o["delivery_note"],
                        o["payment_method"],
                        json.dumps(o["items"], ensure_ascii=False),
                        o["subtotal"],
                        o["promo_code"],
                        o["discount_amount"],
                        o["delivery_fee"],
                        o["total_amount"],
                        o["status"],
                        now,
                        now,
                    ),
                )

    audit_count = conn.execute("SELECT COUNT(*) AS cnt FROM audit_logs").fetchone()["cnt"]
    if audit_count == 0:
        record_audit(
            conn,
            actor_name="Bosh Admin",
            actor_role="super_admin",
            actor_telegram_id=None,
            action="PRODUCT_CREATE",
            entity_type="system",
            entity_id="seed",
            entity_title="Boshlang‘ich kolleksiya (10 ta mahsulot)",
            details={"summary": "MAXCOMFORT SPORTSWEAR asosiy katalogi yuklandi"},
        )


# ==================== SETTINGS ====================

def get_settings() -> Dict[str, str]:
    with get_conn() as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
    result = dict(DEFAULT_SETTINGS)
    for r in rows:
        result[r["key"]] = r["value"]
    return result


def update_settings(
    updates: Dict[str, Any],
    *,
    actor_name: str,
    actor_role: str,
    actor_telegram_id: Optional[int] = None,
) -> Dict[str, str]:
    allowed_keys = set(DEFAULT_SETTINGS.keys())
    clean: Dict[str, str] = {}
    for k, v in updates.items():
        if k in allowed_keys and v is not None:
            clean[k] = str(v).strip()

    now = utc_now()
    with get_conn() as conn:
        old = get_settings()
        changed = {}
        for k, v in clean.items():
            if old.get(k) != v:
                changed[k] = {"old": old.get(k), "new": v}
            conn.execute(
                """
                INSERT INTO settings (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at
                """,
                (k, v, now),
            )
        if "promo_code" in changed or "promo_discount_percent" in changed:
            _sync_featured_promo(conn)
        if changed:
            record_audit(
                conn,
                actor_name=actor_name,
                actor_role=actor_role,
                actor_telegram_id=actor_telegram_id,
                action="SETTINGS_UPDATE",
                entity_type="settings",
                entity_id="store",
                entity_title="Sayt va banner sozlamalari",
                details={"changed_keys": list(changed.keys())},
            )
    return get_settings()


def reset_store(
    *,
    actor_name: str,
    actor_role: str,
    actor_telegram_id: Optional[int] = None,
    clear_orders: bool = False,
    clear_staff: bool = False,
) -> Dict[str, Any]:
    now = utc_now()
    with get_conn() as conn:
        conn.execute("DELETE FROM products")
        conn.execute("DELETE FROM settings")
        conn.execute("DELETE FROM promo_codes")
        conn.execute("DELETE FROM reviews")
        if clear_orders:
            conn.execute("DELETE FROM orders")
            conn.execute("DELETE FROM order_events")
        if clear_staff:
            conn.execute("DELETE FROM staff")

        for k, v in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)",
                (k, v, now),
            )

        _seed_products_and_orders(conn, seed_orders=not clear_orders)
        _sync_featured_promo(conn)
        record_audit(
            conn,
            actor_name=actor_name,
            actor_role=actor_role,
            actor_telegram_id=actor_telegram_id,
            action="STORE_RESET",
            entity_type="system",
            entity_id="reset",
            entity_title="Do‘kon ma’lumotlari tiklandi",
            details={
                "clear_orders": clear_orders,
                "clear_staff": clear_staff,
            },
        )
    return {"ok": True, "settings": get_settings(), "products_count": len(SEED_PRODUCTS)}


# ==================== PRODUCTS ====================

def list_products(
    *,
    q: str = "",
    category: str = "",
    badge: str = "",
    sort: str = "popular",
    in_stock_only: bool = False,
    include_inactive: bool = False,
) -> List[Dict[str, Any]]:
    clauses = []
    params: List[Any] = []

    if not include_inactive:
        clauses.append("is_active = 1")

    if category and category != "Barchasi":
        if category == "Yangi":
            clauses.append("LOWER(badge) = 'yangi'")
        elif category == "Chegirmalar":
            clauses.append("(old_price IS NOT NULL AND old_price > price)")
        else:
            clauses.append("category = ?")
            params.append(category)

    if badge:
        clauses.append("LOWER(badge) = LOWER(?)")
        params.append(badge)

    if q.strip():
        like = f"%{q.strip()}%"
        clauses.append(
            "(title LIKE ? OR subtitle LIKE ? OR category LIKE ? OR color LIKE ? OR description LIKE ?)"
        )
        params.extend([like, like, like, like, like])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    order_map = {
        "popular": "sold_count DESC, id DESC",
        "newest": "id DESC",
        "price_asc": "price ASC, id DESC",
        "price_desc": "price DESC, id DESC",
    }
    order_sql = order_map.get(sort, order_map["popular"])

    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT * FROM products {where_sql} ORDER BY {order_sql}",
            params,
        ).fetchall()
        items = [_parse_product(r) for r in rows]
        _attach_ratings(conn, items)
    if in_stock_only:
        items = [p for p in items if p["total_stock"] > 0]
    return items


def get_product(product_id: int) -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if not row:
            return None
        product = _parse_product(row)
        _attach_ratings(conn, [product])
    return product


def _attach_ratings(conn: sqlite3.Connection, products: List[Dict[str, Any]]) -> None:
    """Adds rating_avg / review_count to each product (one aggregate query for the whole list)."""
    for p in products:
        p["rating_avg"] = 0.0
        p["review_count"] = 0
    if not products:
        return
    rows = conn.execute(
        "SELECT product_id, AVG(rating) AS avg_r, COUNT(*) AS cnt FROM reviews GROUP BY product_id"
    ).fetchall()
    agg = {r["product_id"]: (round(float(r["avg_r"]), 1), int(r["cnt"])) for r in rows}
    for p in products:
        if p["id"] in agg:
            p["rating_avg"], p["review_count"] = agg[p["id"]]


def list_related_products(product_id: int, limit: int = 4) -> List[Dict[str, Any]]:
    """Same-category, active, in-stock products (best sellers first), excluding the product itself."""
    with get_conn() as conn:
        row = conn.execute("SELECT category FROM products WHERE id = ?", (product_id,)).fetchone()
        if not row:
            return []
        rows = conn.execute(
            """
            SELECT * FROM products
            WHERE is_active = 1 AND id != ? AND category = ?
            ORDER BY sold_count DESC, id DESC
            """,
            (product_id, row["category"]),
        ).fetchall()
        items = [p for p in (_parse_product(r) for r in rows) if p["total_stock"] > 0][:limit]
        _attach_ratings(conn, items)
    return items


def _normalize_sizes(sizes: Dict[str, Any]) -> Dict[str, int]:
    cleaned: Dict[str, int] = {}
    for k, v in (sizes or {}).items():
        key = str(k).strip()
        if not key:
            continue
        try:
            qty = max(0, int(v))
        except (TypeError, ValueError):
            qty = 0
        cleaned[key] = qty
    return cleaned


def create_product(
    data: Dict[str, Any],
    *,
    actor_name: str,
    actor_role: str,
    actor_telegram_id: Optional[int] = None,
) -> Dict[str, Any]:
    now = utc_now()
    sizes = _normalize_sizes(data.get("sizes") or {})
    if not sizes:
        sizes = {"OS": 0}
    image_url = str(data.get("image_url") or "").strip()
    gallery = data.get("gallery") or ([image_url] if image_url else [])
    old_price = data.get("old_price")
    if old_price in ("", 0, "0"):
        old_price = None
    elif old_price is not None:
        old_price = int(old_price)

    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO products (
                title, subtitle, category, price, old_price, color, badge,
                description, image_url, gallery_json, sizes_json, is_active,
                sold_count, created_by, updated_by, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?)
            """,
            (
                str(data["title"]).strip(),
                str(data.get("subtitle") or "").strip(),
                str(data.get("category") or "Krossovkalar").strip(),
                int(data["price"]),
                old_price,
                str(data.get("color") or "").strip(),
                str(data.get("badge") or "").strip(),
                str(data.get("description") or "").strip(),
                image_url,
                json.dumps(gallery, ensure_ascii=False),
                json.dumps(sizes, ensure_ascii=False),
                1 if data.get("is_active", True) else 0,
                actor_name,
                actor_name,
                now,
                now,
            ),
        )
        product_id = int(cur.lastrowid)
        record_audit(
            conn,
            actor_name=actor_name,
            actor_role=actor_role,
            actor_telegram_id=actor_telegram_id,
            action="PRODUCT_CREATE",
            entity_type="product",
            entity_id=product_id,
            entity_title=str(data["title"]).strip(),
            details={
                "category": str(data.get("category") or "Krossovkalar").strip(),
                "price": int(data["price"]),
                "total_stock": sum(sizes.values()),
                "sizes": sizes,
            },
        )
        row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    return _parse_product(row)


def update_product(
    product_id: int,
    data: Dict[str, Any],
    *,
    actor_name: str,
    actor_role: str,
    actor_telegram_id: Optional[int] = None,
) -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if not row:
            return None
        existing = _parse_product(row)

        new_title = str(data.get("title", existing["title"])).strip()
        new_subtitle = str(data.get("subtitle", existing["subtitle"])).strip()
        new_category = str(data.get("category", existing["category"])).strip()
        new_price = int(data.get("price", existing["price"]))
        if "old_price" in data:
            raw_old = data["old_price"]
            new_old_price = None if raw_old in (None, "", 0, "0") else int(raw_old)
        else:
            new_old_price = existing["old_price"]
        new_color = str(data.get("color", existing["color"])).strip()
        new_badge = str(data.get("badge", existing["badge"])).strip()
        new_description = str(data.get("description", existing["description"])).strip()
        new_image = str(data.get("image_url", existing["image_url"])).strip()
        new_gallery = data.get("gallery", existing["gallery"])
        if not new_gallery and new_image:
            new_gallery = [new_image]
        new_sizes = _normalize_sizes(data["sizes"]) if "sizes" in data else existing["sizes"]
        new_active = bool(data.get("is_active", existing["is_active"]))

        changes: Dict[str, Any] = {}
        compare_fields = [
            ("title", existing["title"], new_title),
            ("category", existing["category"], new_category),
            ("price", existing["price"], new_price),
            ("old_price", existing["old_price"], new_old_price),
            ("badge", existing["badge"], new_badge),
            ("color", existing["color"], new_color),
            ("is_active", existing["is_active"], new_active),
            ("sizes", existing["sizes"], new_sizes),
        ]
        for field_name, old_val, new_val in compare_fields:
            if old_val != new_val:
                changes[field_name] = {"old": old_val, "new": new_val}
        if existing["image_url"] != new_image:
            changes["image_url"] = {"changed": True}

        now = utc_now()
        conn.execute(
            """
            UPDATE products SET
                title = ?, subtitle = ?, category = ?, price = ?, old_price = ?,
                color = ?, badge = ?, description = ?, image_url = ?,
                gallery_json = ?, sizes_json = ?, is_active = ?,
                updated_by = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                new_title,
                new_subtitle,
                new_category,
                new_price,
                new_old_price,
                new_color,
                new_badge,
                new_description,
                new_image,
                json.dumps(new_gallery, ensure_ascii=False),
                json.dumps(new_sizes, ensure_ascii=False),
                1 if new_active else 0,
                actor_name,
                now,
                product_id,
            ),
        )

        record_audit(
            conn,
            actor_name=actor_name,
            actor_role=actor_role,
            actor_telegram_id=actor_telegram_id,
            action="PRODUCT_UPDATE",
            entity_type="product",
            entity_id=product_id,
            entity_title=new_title,
            details={
                "changes": changes,
                "total_stock": sum(new_sizes.values()),
            },
        )
        updated = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    return _parse_product(updated)


def delete_product(
    product_id: int,
    *,
    actor_name: str,
    actor_role: str,
    actor_telegram_id: Optional[int] = None,
) -> bool:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if not row:
            return False
        existing = _parse_product(row)
        conn.execute("DELETE FROM products WHERE id = ?", (product_id,))
        record_audit(
            conn,
            actor_name=actor_name,
            actor_role=actor_role,
            actor_telegram_id=actor_telegram_id,
            action="PRODUCT_DELETE",
            entity_type="product",
            entity_id=product_id,
            entity_title=existing["title"],
            details={
                "category": existing["category"],
                "price": existing["price"],
                "remaining_stock": existing["total_stock"],
            },
        )
    return True


# ==================== PROMO & ORDERS ====================

def _parse_promo(row: sqlite3.Row) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "code": row["code"],
        "kind": row["kind"],
        "value": int(row["value"]),
        "min_subtotal": int(row["min_subtotal"] or 0),
        "max_uses": int(row["max_uses"] or 0),
        "used_count": int(row["used_count"] or 0),
        "expires_at": row["expires_at"] or "",
        "is_active": bool(row["is_active"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _sync_featured_promo(conn: sqlite3.Connection) -> None:
    """Keeps the banner promo code (settings.promo_code / promo_discount_percent) in promo_codes."""
    settings = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM settings").fetchall()}
    code = (settings.get("promo_code") or DEFAULT_SETTINGS["promo_code"]).strip().upper()
    try:
        pct = int(settings.get("promo_discount_percent") or DEFAULT_SETTINGS["promo_discount_percent"])
    except ValueError:
        pct = 10
    pct = max(1, min(90, pct))
    if not code:
        return
    now = utc_now()
    conn.execute(
        """
        INSERT INTO promo_codes (code, kind, value, is_active, created_at, updated_at)
        VALUES (?, 'percent', ?, 1, ?, ?)
        ON CONFLICT(code) DO UPDATE SET kind='percent', value=excluded.value, updated_at=excluded.updated_at
        """,
        (code, pct, now, now),
    )


def _promo_discount(promo: Dict[str, Any], subtotal: int) -> int:
    subtotal = max(0, int(subtotal))
    if promo["kind"] == "fixed":
        return min(subtotal, int(promo["value"]))
    return int(round(subtotal * int(promo["value"]) / 100))


def _invalid_promo(code: str, message: str) -> Dict[str, Any]:
    return {
        "valid": False,
        "code": code,
        "kind": "",
        "value": 0,
        "min_subtotal": 0,
        "discount_percent": 0,
        "discount_amount": 0,
        "message": message,
    }


def validate_promo_code(
    code: str, subtotal: int, conn: Optional[sqlite3.Connection] = None
) -> Dict[str, Any]:
    entered = (code or "").strip().upper()
    if not entered:
        return _invalid_promo("", "Promokodni kiriting")

    if conn is None:
        with get_conn() as own_conn:
            row = own_conn.execute("SELECT * FROM promo_codes WHERE code = ?", (entered,)).fetchone()
    else:
        row = conn.execute("SELECT * FROM promo_codes WHERE code = ?", (entered,)).fetchone()

    if not row or not row["is_active"]:
        return _invalid_promo(entered, "Noto‘g‘ri yoki faol bo‘lmagan promokod")
    promo = _parse_promo(row)

    if promo["expires_at"] and promo["expires_at"] < utc_now()[:10]:
        return _invalid_promo(entered, f"{entered} promokodining muddati tugagan")
    if promo["max_uses"] and promo["used_count"] >= promo["max_uses"]:
        return _invalid_promo(entered, f"{entered} promokodidan foydalanish limiti tugagan")
    if promo["min_subtotal"] and subtotal < promo["min_subtotal"]:
        need = f"{promo['min_subtotal']:,}".replace(",", " ")
        return _invalid_promo(entered, f"{entered} faqat {need} so‘mdan yuqori xaridlar uchun amal qiladi")

    discount_amount = _promo_discount(promo, subtotal)
    if promo["kind"] == "fixed":
        label = f"{promo['value']:,}".replace(",", " ") + " so‘m"
    else:
        label = f"{promo['value']}%"
    return {
        "valid": True,
        "code": entered,
        "kind": promo["kind"],
        "value": promo["value"],
        "min_subtotal": promo["min_subtotal"],
        "discount_percent": promo["value"] if promo["kind"] == "percent" else 0,
        "discount_amount": discount_amount,
        "message": f"{entered} promokodi qo‘llandi! {label} chegirma.",
    }


def list_promo_codes() -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM promo_codes ORDER BY is_active DESC, id DESC").fetchall()
    return [_parse_promo(r) for r in rows]


def _clean_promo_payload(data: Dict[str, Any]) -> Dict[str, Any]:
    code = "".join(ch for ch in str(data.get("code") or "").strip().upper() if ch.isalnum() or ch in "-_")
    if len(code) < 3 or len(code) > 30:
        raise ValueError("Promokod 3–30 ta harf/raqamdan iborat bo‘lishi kerak")
    kind = str(data.get("kind") or "percent")
    if kind not in PROMO_KINDS:
        raise ValueError("Promokod turi noto‘g‘ri (percent yoki fixed)")
    value = int(data.get("value") or 0)
    if kind == "percent" and not (1 <= value <= 90):
        raise ValueError("Foizli chegirma 1% dan 90% gacha bo‘lishi kerak")
    if kind == "fixed" and value <= 0:
        raise ValueError("Chegirma summasi musbat bo‘lishi kerak")
    expires_at = str(data.get("expires_at") or "").strip()[:10]
    if expires_at:
        try:
            datetime.strptime(expires_at, "%Y-%m-%d")
        except ValueError as exc:
            raise ValueError("Amal qilish muddati YYYY-MM-DD formatida bo‘lishi kerak") from exc
    return {
        "code": code,
        "kind": kind,
        "value": value,
        "min_subtotal": max(0, int(data.get("min_subtotal") or 0)),
        "max_uses": max(0, int(data.get("max_uses") or 0)),
        "expires_at": expires_at,
        "is_active": 1 if data.get("is_active", True) else 0,
    }


def save_promo_code(
    data: Dict[str, Any],
    *,
    promo_id: Optional[int] = None,
    actor_name: str,
    actor_role: str,
    actor_telegram_id: Optional[int] = None,
) -> Optional[Dict[str, Any]]:
    clean = _clean_promo_payload(data)
    now = utc_now()
    with get_conn() as conn:
        dup = conn.execute(
            "SELECT id FROM promo_codes WHERE code = ? AND id != ?", (clean["code"], promo_id or 0)
        ).fetchone()
        if dup:
            raise ValueError(f"{clean['code']} promokodi allaqachon mavjud")
        if promo_id is None:
            cur = conn.execute(
                """
                INSERT INTO promo_codes (code, kind, value, min_subtotal, max_uses, expires_at,
                                         is_active, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (clean["code"], clean["kind"], clean["value"], clean["min_subtotal"],
                 clean["max_uses"], clean["expires_at"], clean["is_active"], now, now),
            )
            promo_id = int(cur.lastrowid)
            action = "PROMO_CREATE"
        else:
            cur = conn.execute(
                """
                UPDATE promo_codes SET code=?, kind=?, value=?, min_subtotal=?, max_uses=?,
                       expires_at=?, is_active=?, updated_at=? WHERE id=?
                """,
                (clean["code"], clean["kind"], clean["value"], clean["min_subtotal"],
                 clean["max_uses"], clean["expires_at"], clean["is_active"], now, promo_id),
            )
            if cur.rowcount == 0:
                return None
            action = "PROMO_UPDATE"
        record_audit(
            conn,
            actor_name=actor_name,
            actor_role=actor_role,
            actor_telegram_id=actor_telegram_id,
            action=action,
            entity_type="promo",
            entity_id=promo_id,
            entity_title=f"Promokod {clean['code']}",
            details={k: clean[k] for k in ("kind", "value", "min_subtotal", "max_uses", "expires_at")},
        )
        row = conn.execute("SELECT * FROM promo_codes WHERE id = ?", (promo_id,)).fetchone()
    return _parse_promo(row)


def delete_promo_code(
    promo_id: int, *, actor_name: str, actor_role: str, actor_telegram_id: Optional[int] = None
) -> bool:
    with get_conn() as conn:
        row = conn.execute("SELECT code FROM promo_codes WHERE id = ?", (promo_id,)).fetchone()
        if not row:
            return False
        conn.execute("DELETE FROM promo_codes WHERE id = ?", (promo_id,))
        record_audit(
            conn,
            actor_name=actor_name,
            actor_role=actor_role,
            actor_telegram_id=actor_telegram_id,
            action="PROMO_DELETE",
            entity_type="promo",
            entity_id=promo_id,
            entity_title=f"Promokod {row['code']}",
        )
    return True


def _adjust_promo_usage(conn: sqlite3.Connection, code: str, delta: int) -> None:
    if code:
        conn.execute(
            "UPDATE promo_codes SET used_count = MAX(0, used_count + ?) WHERE code = ?",
            (delta, code.strip().upper()),
        )


def create_order(
    *,
    customer_name: str,
    customer_phone: str,
    delivery_address: str,
    delivery_note: str,
    payment_method: str,
    items: List[Dict[str, Any]],
    promo_code: str = "",
    telegram_user_id: Optional[int] = None,
    telegram_username: str = "",
) -> Dict[str, Any]:
    if payment_method not in PAYMENT_METHODS:
        raise ValueError(f"To‘lov turi noto‘g‘ri. Ruxsat etilgan: {', '.join(PAYMENT_METHODS)}")
    if not items:
        raise ValueError("Savat bo‘sh")

    settings = get_settings()
    delivery_fee_cfg = int(settings.get("delivery_fee") or 35000)
    free_threshold = int(settings.get("free_delivery_threshold") or 1000000)

    with get_conn() as conn:
        resolved_items: List[Dict[str, Any]] = []
        subtotal = 0

        # Lock and validate all items atomically
        product_cache: Dict[int, Dict[str, Any]] = {}
        for req in items:
            pid = int(req["product_id"])
            size = str(req["size"]).strip()
            qty = int(req["qty"])
            if qty <= 0:
                raise ValueError("Mahsulot soni 1 tadan kam bo‘lishi mumkin emas")

            if pid not in product_cache:
                row = conn.execute(
                    "SELECT * FROM products WHERE id = ? AND is_active = 1", (pid,)
                ).fetchone()
                if not row:
                    raise ValueError(f"Mahsulot topilmadi (ID: {pid})")
                product_cache[pid] = _parse_product(row)

            prod = product_cache[pid]
            if size not in prod["sizes"]:
                raise ValueError(f"«{prod['title']}» uchun {size} o‘lchami mavjud emas")
            available = int(prod["sizes"][size])
            if available < qty:
                raise ValueError(
                    f"«{prod['title']}» ({size}) omborda yetarli emas. Mavjud: {available} dona"
                )

            # Mutate cached sizes so duplicate product+size lines are also validated
            prod["sizes"][size] = available - qty
            prod["sold_count"] += qty

            line_price = int(prod["price"])
            subtotal += line_price * qty
            resolved_items.append(
                {
                    "product_id": pid,
                    "title": prod["title"],
                    "category": prod["category"],
                    "size": size,
                    "qty": qty,
                    "price": line_price,
                    "image_url": prod["image_url"],
                }
            )

        # Persist decremented inventory
        now = utc_now()
        try:
            low_threshold = int(settings.get("low_stock_threshold") or 2)
        except ValueError:
            low_threshold = 2
        low_stock_alerts: List[Dict[str, Any]] = []
        for pid, prod in product_cache.items():
            orig = json.loads(
                conn.execute("SELECT sizes_json FROM products WHERE id = ?", (pid,)).fetchone()["sizes_json"]
                or "{}"
            )
            for size_key, left in prod["sizes"].items():
                before = int(orig.get(size_key, 0))
                if before > low_threshold and int(left) <= low_threshold:
                    low_stock_alerts.append(
                        {"product_id": pid, "title": prod["title"], "size": size_key, "left": int(left)}
                    )
        for pid, prod in product_cache.items():
            conn.execute(
                "UPDATE products SET sizes_json = ?, sold_count = ?, updated_at = ? WHERE id = ?",
                (json.dumps(prod["sizes"], ensure_ascii=False), prod["sold_count"], now, pid),
            )

        promo_res = validate_promo_code(promo_code, subtotal, conn) if promo_code.strip() else None
        applied_promo = promo_res["code"] if (promo_res and promo_res["valid"]) else ""
        discount_amount = promo_res["discount_amount"] if (promo_res and promo_res["valid"]) else 0

        after_discount = max(0, subtotal - discount_amount)
        delivery_fee = 0 if after_discount >= free_threshold else delivery_fee_cfg
        total_amount = after_discount + delivery_fee

        # Generate sequential unique order code
        year = datetime.now(timezone.utc).year
        last_id_row = conn.execute("SELECT COALESCE(MAX(id), 0) AS mx FROM orders").fetchone()
        next_num = 1001 + int(last_id_row["mx"])
        order_code = f"MC-{year}-{next_num}"
        while conn.execute("SELECT 1 FROM orders WHERE order_code = ?", (order_code,)).fetchone():
            next_num += 1
            order_code = f"MC-{year}-{next_num}"

        cur = conn.execute(
            """
            INSERT INTO orders (
                order_code, telegram_user_id, telegram_username,
                customer_name, customer_phone, delivery_address, delivery_note,
                payment_method, items_json, subtotal, promo_code,
                discount_amount, delivery_fee, total_amount, status,
                stock_deducted, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Yangi', 1, ?, ?)
            """,
            (
                order_code,
                telegram_user_id,
                telegram_username or "",
                customer_name.strip(),
                customer_phone.strip(),
                delivery_address.strip(),
                delivery_note.strip(),
                payment_method,
                json.dumps(resolved_items, ensure_ascii=False),
                subtotal,
                applied_promo,
                discount_amount,
                delivery_fee,
                total_amount,
                now,
                now,
            ),
        )
        oid = int(cur.lastrowid)
        _adjust_promo_usage(conn, applied_promo, +1)
        _add_order_event(conn, oid, "Yangi", "Buyurtma qabul qilindi", "customer")
        row = conn.execute("SELECT * FROM orders WHERE id = ?", (oid,)).fetchone()
    order = _parse_order(row)
    order["low_stock_alerts"] = low_stock_alerts
    return order


def list_orders(
    *,
    status: str = "",
    q: str = "",
    telegram_user_id: Optional[int] = None,
    order_codes: Optional[List[str]] = None,
    phone: str = "",
) -> List[Dict[str, Any]]:
    clauses = []
    params: List[Any] = []

    if status and status != "Barchasi":
        clauses.append("status = ?")
        params.append(status)

    if q.strip():
        like = f"%{q.strip()}%"
        clauses.append(
            "(order_code LIKE ? OR customer_name LIKE ? OR customer_phone LIKE ? OR delivery_address LIKE ?)"
        )
        params.extend([like, like, like, like])

    user_filters = []
    if telegram_user_id is not None:
        user_filters.append("telegram_user_id = ?")
        params.append(int(telegram_user_id))
    if order_codes:
        clean_codes = [c.strip() for c in order_codes if c.strip()]
        if clean_codes:
            placeholders = ",".join("?" for _ in clean_codes)
            user_filters.append(f"order_code IN ({placeholders})")
            params.extend(clean_codes)
    if phone.strip():
        digits = "".join(ch for ch in phone if ch.isdigit())
        if len(digits) >= 7:
            user_filters.append("REPLACE(REPLACE(REPLACE(customer_phone, ' ', ''), '+', ''), '-', '') LIKE ?")
            params.append(f"%{digits[-9:]}%")

    if user_filters:
        clauses.append(f"({' OR '.join(user_filters)})")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT * FROM orders {where_sql} ORDER BY id DESC",
            params,
        ).fetchall()
    return [_parse_order(r) for r in rows]


def _phone_key(phone: str) -> str:
    """Normalizes a phone number to its last 9 digits (national part of +998 XX XXX XX XX)."""
    digits = "".join(ch for ch in str(phone or "") if ch.isdigit())
    return digits[-9:] if len(digits) >= 9 else ""


def lookup_customer_orders(
    *,
    telegram_user_id: Optional[int] = None,
    order_codes: Optional[List[str]] = None,
    phone: str = "",
) -> List[Dict[str, Any]]:
    """
    Customer-facing order lookup that never exposes other people's orders:
    - a verified Telegram user sees the orders placed from their Telegram account;
    - otherwise an order is returned only if BOTH its code and its phone number match.
    Order codes are sequential, so a code alone (or a partial phone) must never be enough.
    """
    found: Dict[int, Dict[str, Any]] = {}
    with get_conn() as conn:
        if telegram_user_id is not None:
            for row in conn.execute(
                "SELECT * FROM orders WHERE telegram_user_id = ? ORDER BY id DESC",
                (int(telegram_user_id),),
            ).fetchall():
                found[row["id"]] = _parse_order(row)

        key = _phone_key(phone)
        codes = [c.strip().upper() for c in (order_codes or []) if c and c.strip()][:50]
        if key and codes:
            placeholders = ",".join("?" for _ in codes)
            for row in conn.execute(
                f"SELECT * FROM orders WHERE UPPER(order_code) IN ({placeholders})",
                codes,
            ).fetchall():
                if _phone_key(row["customer_phone"]) == key:
                    found[row["id"]] = _parse_order(row)

    return sorted(found.values(), key=lambda o: o["id"], reverse=True)


def get_order(order_id: int) -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    return _parse_order(row) if row else None


def update_order_status(
    order_id: int,
    new_status: str,
    *,
    actor_name: str,
    actor_role: str,
    actor_telegram_id: Optional[int] = None,
    note: str = "",
) -> Optional[Tuple[Dict[str, Any], str]]:
    if new_status not in ORDER_STATUSES:
        raise ValueError(f"Noto‘g‘ri status: {new_status}")

    with get_conn() as conn:
        row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if not row:
            return None
        order = _parse_order(row)
        old_status = order["status"]
        stock_deducted = order["stock_deducted"]
        now = utc_now()

        # Restore stock if transitioning to Cancelled
        if new_status == "Bekor qilindi" and stock_deducted:
            for item in order["items"]:
                prow = conn.execute(
                    "SELECT sizes_json, sold_count FROM products WHERE id = ?",
                    (item["product_id"],),
                ).fetchone()
                if prow:
                    sizes = json.loads(prow["sizes_json"] or "{}")
                    size_key = str(item["size"])
                    sizes[size_key] = int(sizes.get(size_key, 0)) + int(item["qty"])
                    sold = max(0, int(prow["sold_count"] or 0) - int(item["qty"]))
                    conn.execute(
                        "UPDATE products SET sizes_json = ?, sold_count = ?, updated_at = ? WHERE id = ?",
                        (json.dumps(sizes, ensure_ascii=False), sold, now, item["product_id"]),
                    )
            stock_deducted = False

        # Re-deduct stock if restoring a previously cancelled order
        elif old_status == "Bekor qilindi" and new_status != "Bekor qilindi" and not stock_deducted:
            for item in order["items"]:
                prow = conn.execute(
                    "SELECT title, sizes_json, sold_count FROM products WHERE id = ?",
                    (item["product_id"],),
                ).fetchone()
                if prow:
                    sizes = json.loads(prow["sizes_json"] or "{}")
                    size_key = str(item["size"])
                    avail = int(sizes.get(size_key, 0))
                    if avail < int(item["qty"]):
                        raise ValueError(
                            f"Buyurtmani tiklash uchun «{prow['title']}» ({size_key}) omborda yetarli emas"
                        )
                    sizes[size_key] = avail - int(item["qty"])
                    sold = int(prow["sold_count"] or 0) + int(item["qty"])
                    conn.execute(
                        "UPDATE products SET sizes_json = ?, sold_count = ?, updated_at = ? WHERE id = ?",
                        (json.dumps(sizes, ensure_ascii=False), sold, now, item["product_id"]),
                    )
            stock_deducted = True

        conn.execute(
            "UPDATE orders SET status = ?, stock_deducted = ?, updated_at = ? WHERE id = ?",
            (new_status, 1 if stock_deducted else 0, now, order_id),
        )
        if new_status != old_status:
            if new_status == "Bekor qilindi":
                _adjust_promo_usage(conn, order["promo_code"], -1)
            elif old_status == "Bekor qilindi":
                _adjust_promo_usage(conn, order["promo_code"], +1)
            _add_order_event(conn, order_id, new_status, note, actor_role)

        record_audit(
            conn,
            actor_name=actor_name,
            actor_role=actor_role,
            actor_telegram_id=actor_telegram_id,
            action="ORDER_STATUS",
            entity_type="order",
            entity_id=order["order_code"],
            entity_title=f"Buyurtma {order['order_code']} ({order['customer_name']})",
            details={"old_status": old_status, "new_status": new_status},
        )
        updated_row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    return _parse_order(updated_row), old_status


# ==================== ORDER TIMELINE & CUSTOMER CANCEL ====================

def _add_order_event(
    conn: sqlite3.Connection, order_id: int, status: str, note: str = "", actor_role: str = ""
) -> None:
    conn.execute(
        "INSERT INTO order_events (order_id, status, note, actor_role, created_at) VALUES (?, ?, ?, ?, ?)",
        (order_id, status, note or "", actor_role or "", utc_now()),
    )


def attach_timelines(orders: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Adds `timeline` (status history, oldest first) and `can_cancel` to each order."""
    if not orders:
        return orders
    ids = [o["id"] for o in orders]
    placeholders = ",".join("?" for _ in ids)
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT * FROM order_events WHERE order_id IN ({placeholders}) ORDER BY id ASC", ids
        ).fetchall()
    by_order: Dict[int, List[Dict[str, Any]]] = {}
    for r in rows:
        by_order.setdefault(r["order_id"], []).append(
            {"status": r["status"], "note": r["note"] or "", "created_at": r["created_at"]}
        )
    for o in orders:
        events = by_order.get(o["id"])
        if not events:
            # Old orders created before the timeline existed
            events = [{"status": "Yangi", "note": "Buyurtma qabul qilindi", "created_at": o["created_at"]}]
            if o["status"] != "Yangi":
                events.append({"status": o["status"], "note": "", "created_at": o["updated_at"]})
        o["timeline"] = events
        o["can_cancel"] = o["status"] == "Yangi"
    return orders


def cancel_order_by_customer(
    order_code: str,
    *,
    telegram_user_id: Optional[int] = None,
    phone: str = "",
    reason: str = "",
) -> Optional[Dict[str, Any]]:
    """
    Customer self-cancel. Allowed only while the order is still 'Yangi' and only for its owner
    (same Telegram account, or matching phone number). Returns None if not found / not owner.
    """
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM orders WHERE UPPER(order_code) = ?", ((order_code or "").strip().upper(),)
        ).fetchone()
    if not row:
        return None
    order = _parse_order(row)
    is_owner = (
        telegram_user_id is not None and order["telegram_user_id"] == telegram_user_id
    ) or (bool(_phone_key(phone)) and _phone_key(phone) == _phone_key(order["customer_phone"]))
    if not is_owner:
        return None
    if order["status"] != "Yangi":
        raise ValueError("Buyurtmani faqat «Yangi» holatida bekor qilish mumkin. Operator bilan bog‘laning.")
    note = "Mijoz tomonidan bekor qilindi" + (f": {reason.strip()[:200]}" if reason.strip() else "")
    res = update_order_status(
        order["id"],
        "Bekor qilindi",
        actor_name=order["customer_name"],
        actor_role="customer",
        actor_telegram_id=telegram_user_id,
        note=note,
    )
    return res[0] if res else None


# ==================== REVIEWS ====================

def _parse_review(row: sqlite3.Row) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "product_id": row["product_id"],
        "telegram_user_id": row["telegram_user_id"],
        "author_name": row["author_name"],
        "rating": int(row["rating"]),
        "comment": row["comment"] or "",
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def has_purchased_product(telegram_user_id: int, product_id: int) -> bool:
    """True if this Telegram user has a delivered ('Yakunlandi') order containing the product."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT items_json FROM orders WHERE telegram_user_id = ? AND status = 'Yakunlandi'",
            (int(telegram_user_id),),
        ).fetchall()
    for r in rows:
        for item in json.loads(r["items_json"] or "[]"):
            if int(item.get("product_id", 0)) == int(product_id):
                return True
    return False


def list_reviews(product_id: int) -> Dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM reviews WHERE product_id = ? ORDER BY updated_at DESC, id DESC",
            (product_id,),
        ).fetchall()
    reviews = [_parse_review(r) for r in rows]
    distribution = {str(i): 0 for i in range(1, 6)}
    for r in reviews:
        distribution[str(r["rating"])] += 1
    avg = round(sum(r["rating"] for r in reviews) / len(reviews), 1) if reviews else 0.0
    return {
        "reviews": reviews,
        "summary": {"average": avg, "count": len(reviews), "distribution": distribution},
    }


def upsert_review(
    *, product_id: int, telegram_user_id: int, author_name: str, rating: int, comment: str
) -> Dict[str, Any]:
    if not 1 <= int(rating) <= 5:
        raise ValueError("Baho 1 dan 5 gacha bo‘lishi kerak")
    now = utc_now()
    with get_conn() as conn:
        if not conn.execute("SELECT 1 FROM products WHERE id = ?", (product_id,)).fetchone():
            raise LookupError("Mahsulot topilmadi")
        conn.execute(
            """
            INSERT INTO reviews (product_id, telegram_user_id, author_name, rating, comment, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(product_id, telegram_user_id) DO UPDATE SET
                author_name=excluded.author_name, rating=excluded.rating,
                comment=excluded.comment, updated_at=excluded.updated_at
            """,
            (product_id, int(telegram_user_id), author_name.strip()[:80] or "Mijoz",
             int(rating), comment.strip()[:1000], now, now),
        )
        row = conn.execute(
            "SELECT * FROM reviews WHERE product_id = ? AND telegram_user_id = ?",
            (product_id, int(telegram_user_id)),
        ).fetchone()
    return _parse_review(row)


def delete_review(
    review_id: int, *, actor_name: str, actor_role: str, actor_telegram_id: Optional[int] = None
) -> bool:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT r.*, p.title FROM reviews r LEFT JOIN products p ON p.id = r.product_id WHERE r.id = ?",
            (review_id,),
        ).fetchone()
        if not row:
            return False
        conn.execute("DELETE FROM reviews WHERE id = ?", (review_id,))
        record_audit(
            conn,
            actor_name=actor_name,
            actor_role=actor_role,
            actor_telegram_id=actor_telegram_id,
            action="REVIEW_DELETE",
            entity_type="review",
            entity_id=review_id,
            entity_title=f"Sharh: {row['title'] or row['product_id']} ({row['author_name']})",
            details={"rating": row["rating"], "comment": (row["comment"] or "")[:200]},
        )
    return True


# ==================== STAFF (RBAC) ====================

def list_staff() -> List[Dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT s.*,
                   (SELECT COUNT(*) FROM audit_logs a WHERE a.actor_telegram_id = s.telegram_id) AS actions_count
            FROM staff s
            ORDER BY s.id DESC
            """
        ).fetchall()
    return [
        {
            "id": r["id"],
            "telegram_id": int(r["telegram_id"]),
            "name": r["name"],
            "position": r["position"] or "Mahsulot menejeri",
            "added_by": r["added_by"] or "Bosh Admin",
            "actions_count": int(r["actions_count"] or 0),
            "created_at": r["created_at"],
        }
        for r in rows
    ]


def get_staff_by_telegram_id(telegram_id: int) -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM staff WHERE telegram_id = ?", (int(telegram_id),)
        ).fetchone()
    if not row:
        return None
    return {
        "id": row["id"],
        "telegram_id": int(row["telegram_id"]),
        "name": row["name"],
        "position": row["position"] or "Mahsulot menejeri",
        "added_by": row["added_by"] or "Bosh Admin",
        "created_at": row["created_at"],
    }


def add_staff(
    *,
    telegram_id: int,
    name: str,
    position: str = "Mahsulot menejeri",
    actor_name: str,
    actor_role: str,
    actor_telegram_id: Optional[int] = None,
) -> Dict[str, Any]:
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("Xodim ismi bo‘sh bo‘lishi mumkin emas")
    if int(telegram_id) <= 0:
        raise ValueError("Telegram ID musbat raqam bo‘lishi kerak")

    now = utc_now()
    with get_conn() as conn:
        existing = conn.execute(
            "SELECT id FROM staff WHERE telegram_id = ?", (int(telegram_id),)
        ).fetchone()
        if existing:
            raise ValueError(f"Telegram ID {telegram_id} allaqachon xodim sifatida biriktirilgan")

        cur = conn.execute(
            """
            INSERT INTO staff (telegram_id, name, position, added_by, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                int(telegram_id),
                clean_name,
                (position or "Mahsulot menejeri").strip(),
                actor_name,
                now,
            ),
        )
        sid = int(cur.lastrowid)
        record_audit(
            conn,
            actor_name=actor_name,
            actor_role=actor_role,
            actor_telegram_id=actor_telegram_id,
            action="STAFF_ADD",
            entity_type="staff",
            entity_id=telegram_id,
            entity_title=f"{clean_name} (ID: {telegram_id})",
            details={"telegram_id": int(telegram_id), "position": position},
        )
        row = conn.execute("SELECT * FROM staff WHERE id = ?", (sid,)).fetchone()
    return {
        "id": row["id"],
        "telegram_id": int(row["telegram_id"]),
        "name": row["name"],
        "position": row["position"],
        "added_by": row["added_by"],
        "actions_count": 0,
        "created_at": row["created_at"],
    }


def remove_staff(
    staff_id: int,
    *,
    actor_name: str,
    actor_role: str,
    actor_telegram_id: Optional[int] = None,
) -> bool:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM staff WHERE id = ?", (staff_id,)).fetchone()
        if not row:
            return False
        conn.execute("DELETE FROM staff WHERE id = ?", (staff_id,))
        record_audit(
            conn,
            actor_name=actor_name,
            actor_role=actor_role,
            actor_telegram_id=actor_telegram_id,
            action="STAFF_REMOVE",
            entity_type="staff",
            entity_id=row["telegram_id"],
            entity_title=f"{row['name']} (ID: {row['telegram_id']})",
            details={"telegram_id": int(row["telegram_id"])},
        )
    return True


# ==================== ANALYTICS & AUDIT ====================

def list_audit_logs(
    *,
    role: str = "",
    action: str = "",
    limit: int = 100,
) -> List[Dict[str, Any]]:
    clauses = []
    params: List[Any] = []
    if role and role != "all":
        clauses.append("actor_role = ?")
        params.append(role)
    if action and action != "all":
        clauses.append("action = ?")
        params.append(action)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(min(max(1, int(limit)), 500))
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT * FROM audit_logs {where_sql} ORDER BY id DESC LIMIT ?",
            params,
        ).fetchall()
    return [_parse_audit(r) for r in rows]


def get_admin_stats() -> Dict[str, Any]:
    with get_conn() as conn:
        product_rows = conn.execute("SELECT * FROM products").fetchall()
        order_rows = conn.execute("SELECT * FROM orders").fetchall()
        staff_count = conn.execute("SELECT COUNT(*) AS cnt FROM staff").fetchone()["cnt"]
        audit_count = conn.execute("SELECT COUNT(*) AS cnt FROM audit_logs").fetchone()["cnt"]

    products = [_parse_product(r) for r in product_rows]
    orders = [_parse_order(r) for r in order_rows]

    valid_orders = [o for o in orders if o["status"] != "Bekor qilindi"]
    completed_orders = [o for o in orders if o["status"] == "Yakunlandi"]
    cancelled_orders = [o for o in orders if o["status"] == "Bekor qilindi"]

    total_revenue = sum(o["total_amount"] for o in valid_orders)
    completed_revenue = sum(o["total_amount"] for o in completed_orders)
    total_discount = sum(o["discount_amount"] for o in valid_orders)
    avg_order_value = int(round(total_revenue / len(valid_orders))) if valid_orders else 0

    # Category analytics (revenue, units sold, products count, stock units)
    cat_map: Dict[str, Dict[str, Any]] = {}
    for cat in CATEGORIES:
        cat_map[cat] = {
            "category": cat,
            "product_count": 0,
            "stock_units": 0,
            "revenue": 0,
            "units_sold": 0,
        }

    prod_cat_lookup = {p["id"]: p["category"] for p in products}
    for p in products:
        cat = p["category"]
        if cat not in cat_map:
            cat_map[cat] = {
                "category": cat,
                "product_count": 0,
                "stock_units": 0,
                "revenue": 0,
                "units_sold": 0,
            }
        cat_map[cat]["product_count"] += 1
        cat_map[cat]["stock_units"] += p["total_stock"]

    total_item_revenue = 0
    for o in valid_orders:
        for item in o["items"]:
            cat = item.get("category") or prod_cat_lookup.get(item.get("product_id"), "Krossovkalar")
            if cat not in cat_map:
                cat_map[cat] = {
                    "category": cat,
                    "product_count": 0,
                    "stock_units": 0,
                    "revenue": 0,
                    "units_sold": 0,
                }
            line_rev = int(item.get("price", 0)) * int(item.get("qty", 1))
            cat_map[cat]["revenue"] += line_rev
            cat_map[cat]["units_sold"] += int(item.get("qty", 1))
            total_item_revenue += line_rev

    category_stats = []
    for entry in cat_map.values():
        share = round((entry["revenue"] / total_item_revenue) * 100, 1) if total_item_revenue > 0 else 0.0
        entry["share_percent"] = share
        category_stats.append(entry)
    category_stats.sort(key=lambda x: (-x["revenue"], -x["stock_units"]))

    # Status breakdown
    status_counts = {s: 0 for s in ORDER_STATUSES}
    for o in orders:
        status_counts[o["status"]] = status_counts.get(o["status"], 0) + 1

    # Payment breakdown
    payment_stats = {m: {"count": 0, "revenue": 0} for m in PAYMENT_METHODS}
    for o in valid_orders:
        pm = o["payment_method"]
        if pm not in payment_stats:
            payment_stats[pm] = {"count": 0, "revenue": 0}
        payment_stats[pm]["count"] += 1
        payment_stats[pm]["revenue"] += o["total_amount"]

    # Low stock products (any size <= 2 or total stock <= 5)
    low_stock = []
    for p in products:
        low_sizes = {sz: qty for sz, qty in p["sizes"].items() if qty <= 2}
        if p["total_stock"] <= 5 or low_sizes:
            low_stock.append(
                {
                    "id": p["id"],
                    "title": p["title"],
                    "category": p["category"],
                    "total_stock": p["total_stock"],
                    "low_sizes": low_sizes,
                }
            )

    return {
        "kpi": {
            "total_revenue": total_revenue,
            "completed_revenue": completed_revenue,
            "total_orders": len(orders),
            "active_orders": len(valid_orders) - len(completed_orders),
            "completed_orders": len(completed_orders),
            "cancelled_orders": len(cancelled_orders),
            "avg_order_value": avg_order_value,
            "total_discount_given": total_discount,
            "total_products": len(products),
            "active_products": sum(1 for p in products if p["is_active"]),
            "total_stock_units": sum(p["total_stock"] for p in products),
            "staff_count": int(staff_count),
            "audit_events_count": int(audit_count),
        },
        "category_stats": category_stats,
        "status_breakdown": status_counts,
        "payment_breakdown": payment_stats,
        "low_stock": low_stock[:10],
    }
