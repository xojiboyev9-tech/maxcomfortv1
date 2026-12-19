# MAXCOMFORT SPORTSWEAR — Telegram Mini App + FastAPI/SQLite + Telegram Bot

Nike.com uslubidagi minimalist sport kiyimlari va yugurish krossovkalari do‘koni (**MAXCOMFORT SPORTSWEAR**) uchun to‘liq **Telegram Mini App**, **Python FastAPI + SQLite** backend va **Telegram Bot (aiogram v3)** loyihasi.

---

## Asosiy imkoniyatlar

### Mijozlar uchun do‘kon (Telegram Mini App & Web)
- **Minimalist Nike.com dizayni**: `#0A1D3D` brend rangi va aniq SVG logotip, toza oq/kulrang studio kartalar, mobil va desktop moslashuv.
- **Jonli qidiruv, filtr va saralash**: kategoriya bo‘yicha filtrlash (`Krossovkalar`, `Sport kiyimlari`, `Aksessuarlar`, `Yangi`, `Chegirmalar`), mavjudlik filtri va saralash (`Ommabop`, `Yangi`, `Narx ↑`, `Narx ↓`).
- **Mahsulot tafsilotlari va o‘lcham/qoldiq nazorati**: har bir o‘lcham bo‘yicha real-vaqt qoldiq soni, tugagan o‘lchamlarni bloklash, buyurtma berilganda atomar qoldiq kamaytirish (bekor qilinganda avtomatik tiklash).
- **Sevimlilar (Wishlist)** va **Savat (Cart)**.
- **Promokodlar**: foizli (`MAX10` — 10%) yoki qat’iy summali chegirmalar; minimal xarid summasi, foydalanish limiti va amal qilish muddati bilan (backendda tekshiriladi).
- **Buyurtma rasmiylashtirish**: `Click`, `Payme`, `Naqd` to‘lov usullari va **Buyurtmalarim** bo‘limi.
- **Buyurtma tarixi (timeline)**: har bir holat o‘zgarishi vaqti va izohi bilan; progress chizig‘i.
- **Buyurtmani o‘zi bekor qilish**: mijoz buyurtmani «Yangi» holatida bekor qila oladi (Telegram akkaunti yoki telefon raqami orqali egalik tekshiriladi); qoldiq omborga qaytadi, adminlarga xabar boradi.
- **Xavfsiz buyurtma qidiruvi**: mehmon buyurtmani faqat *buyurtma raqami + telefon raqami* birga mos kelganda ko‘radi.
- **Sharhlar va reyting**: faqat mahsulotni sotib olgan va buyurtmasi yetkazilgan Telegram mijozlari 1–5 yulduz bilan baholay oladi; katalogda o‘rtacha reyting ko‘rsatiladi.
- **«Sizga yoqishi mumkin»**: mahsulot oynasida shu kategoriyadagi ommabop, omborda bor mahsulotlar.

### Ichki Admin Panel va Rolga Asoslangan Boshqaruv (RBAC)
Kirish usullari:
- Login/parol orqali: `admin` / `1234` (`.env` orqali o‘zgartiriladi).
- Telegram Mini App ichida **avtomatik kirish**: `X-Telegram-Init-Data` HMAC-SHA256 kriptografik tekshiruvi orqali `ADMIN_IDS` (Bosh Admin) va SQLite `staff` jadvalidagi foydalanuvchilar (Xodim) avtomatik taniladi.

#### 1. Bosh Admin (`super_admin`)
- **Statistika va Moliyaviy Audit**: KPI kartalar, kategoriyalar bo‘yicha tushum grafigi, to‘lov usullari tahlili, kam qolgan o‘lchamlar va kim qachon qaysi mahsulotni qo‘shgani/tahrirlaganini ko‘rsatuvchi **Audit jurnali**.
- **Mahsulotlar (CRUD)**: qo‘shish, tahrirlash, o‘chirish, **URL yoki qurilmadan rasm yuklash** (`/api/admin/upload`), o‘lcham va qoldiq muharriri.
- **Buyurtmalar nazorati**: `Yangi`, `Tasdiqlandi`, `Yetkazilmoqda`, `Yakunlandi`, `Bekor qilindi` holatlari + holat o‘zgarganda **Telegram bot orqali mijozga avtomatik xabar yuborish**.
- **Promokodlar bo‘limi**: promokod qo‘shish/tahrirlash/o‘chirish (foiz yoki summa, minimal xarid, limit, muddat); har bir kod necha marta ishlatilgani ko‘rinadi (bekor qilingan buyurtma ishlatishni qaytaradi).
- **Sharhlar moderatsiyasi**: nomaqbul sharhni mahsulot oynasidan o‘chirish (Audit jurnaliga yoziladi).
- **«Kam qoldi» ogohlantirishi**: buyurtmadan so‘ng biror o‘lcham qoldig‘i belgilangan chegaraga (standart: 2 dona) tushsa, Bosh Adminlarga Telegram xabari yuboriladi.
- **Xodimlar bo‘limi**: Mini App ichidan xodimning Telegram ID raqami va ismini kiritib `staff` sifatida biriktirish yoki o‘chirish (SQLite `staff` jadvali).
- **Sayt/Banner sozlamalari va Reset**: banner matnlari/rasmi, e’lon satri, promokod, yetkazish narxi, aloqa ma’lumotlari va standart holatga qaytarish.

#### 2. Xodim (`staff`) — Qat’iy cheklangan ruxsat
- Biriktirilgan Telegram ID egasi Mini App’ga kirganda avtomatik taniladi.
- **Faqat Mahsulotlar bo‘limiga** (yangi tovar qo‘shish, URL/qurilmadan rasm yuklash, o‘lcham/qoldiq kiritish va tahrirlash) kira oladi.
- Statistika, Audit jurnali, Buyurtmalar nazorati, Sayt sozlamalari, Reset, Xodimlar bo‘limi hamda mahsulot o‘chirish funksiyasi:
  - **UI’da to‘liq yashirilgan**;
  - **Backend API’da Telegram `initData` HMAC tekshiruvi bilan qat’iy `HTTP 403 Forbidden` orqali bloklangan**.
- Xodim qo‘shgan yoki o‘zgartirgan har bir mahsulot avtomatik ravishda Bosh Adminning **Audit jurnaliga** yoziladi.

---

## Loyiha tuzilmasi

```text
maxcomfortv1/
├── server.py           # FastAPI backend, Telegram initData HMAC, RBAC, upload, Bot notifications
├── telegram_bot.py     # aiogram v3 Telegram Bot (/start, /orders, /myid, /contact, /stats)
├── db.py               # SQLite sxema, seed katalog, atomar qoldiq/buyurtma, staff va audit log
├── public/
│   ├── index.html      # Nike.com uslubidagi minimalist Telegram Mini App + RBAC Admin/Staff UI
│   └── uploads/        # Qurilmadan yuklangan mahsulot va banner rasmlari
├── tests/
│   └── test_app.py     # Avtomatlashtirilgan pytest test to‘plami (RBAC 403, HMAC, MAX10, Audit)
├── Dockerfile          # Docker konteyner konfiguratsiyasi
├── requirements.txt    # Python kutubxonalari
├── .env.example        # Muhit o‘zgaruvchilari namunasi
└── README.md
```

---

## Tezkor ishga tushirish (Lokal)

1. Muhit faylini yarating va sozlang:
   ```bash
   cp .env.example .env
   ```
   `.env` ichida `BOT_TOKEN`, `WEBAPP_URL`, `ADMIN_IDS` va `SECRET_KEY` qiymatlarini kiriting.

2. Kutubxonalarni o‘rnating:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

3. FastAPI serverni ishga tushiring:
   ```bash
   uvicorn server:app --host 0.0.0.0 --port 8000 --reload
   ```
   Brauzerda oching: `http://localhost:8000`

4. Alohida terminalda Telegram Botni ishga tushiring:
   ```bash
   python telegram_bot.py
   ```

---

## Docker orqali ishga tushirish

```bash
docker build -t maxcomfort-sportswear .

# Faqat Web + API server:
docker run -d --name maxcomfort \
  -p 8000:8000 \
  --env-file .env \
  -v $(pwd)/data:/app/data \
  -v $(pwd)/public/uploads:/app/public/uploads \
  maxcomfort-sportswear

# Web + API + Telegram Bot bitta konteynerda:
docker run -d --name maxcomfort \
  -p 8000:8000 \
  -e RUN_BOT=1 \
  --env-file .env \
  -v $(pwd)/data:/app/data \
  -v $(pwd)/public/uploads:/app/public/uploads \
  maxcomfort-sportswear
```

---

## Telegram Mini App va Xodimlarni sozlash

1. [@BotFather](https://t.me/BotFather) orqali bot yarating va tokenni `BOT_TOKEN` ga yozing.
2. Loyihani HTTPS domeniga joylashtiring (masalan, Nginx/Caddy, Railway, Render) va manzilni `WEBAPP_URL` ga yozing.
3. O‘zingizning Telegram ID raqamingizni bilish uchun botga `/myid` yuboring va uni `.env` faylidagi `ADMIN_IDS` ga qo‘shing.
4. Yangi xodim biriktirish uchun xodim botga `/myid` yuboradi, Bosh Admin esa Mini App → **Admin → Xodimlar** bo‘limida uning Telegram ID va ismini kiritib biriktiradi.

---

## Railway'da ishga tushirish (Tavsiya etiladi)

Loyiha Railway uchun to‘liq tayyorlangan ([`railway.json`](railway.json), [`Dockerfile`](Dockerfile), dinamik `$PORT` va bitta Volume qo‘llab-quvvatlashi).

1. [railway.app](https://railway.app) → **New Project → Deploy from GitHub Repo** → `xojiboyev9-tech/maxcomfortv1` ni tanlang.
2. **Service → Settings → Networking → Generate Domain** tugmasini bosib HTTPS domen oling (masalan: `https://maxcomfortv1-production.up.railway.app`).
3. **Service → Volumes → Add Volume** qilib Mount Path sifatida `/app/data` ni kiriting (SQLite bazasi ham, qurilmadan yuklangan rasmlar ham `/app/data` ichida saqlanadi va qayta deployda yo‘qolmaydi).
4. **Service → Variables** bo‘limida quyidagilarni kiriting:
   - `BOT_TOKEN` — BotFather tokeni
   - `ADMIN_IDS` — Bosh Admin Telegram ID raqami (vergul bilan bir nechta kiritish mumkin)
   - `SECRET_KEY` — ixtiyoriy uzun maxfiy kalit
   - `RUN_BOT=1` — FastAPI server + Telegram Bot bitta servisda birga ishlashi uchun
   - `ADMIN_USERNAME=admin` va `ADMIN_PASSWORD=1234` (xohishga ko‘ra o‘zgartiring)
   - *(Ixtiyoriy)* `WEBAPP_URL` — kiritmasangiz ham `RAILWAY_PUBLIC_DOMAIN` avtomatik olinadi!

---

## Testlarni ishga tushirish

```bash
pytest -v
```
