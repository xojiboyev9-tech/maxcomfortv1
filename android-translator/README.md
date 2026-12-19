# Jonli Tarjimon — Android

Video ko'rayotganda (YouTube, Instagram, TikTok, Telegram va boshqalar) ovozni jonli tarjima qilib,
ekranda **subtitr** sifatida ko'rsatadi va xohlasangiz **ovoz chiqarib o'qib beradi**.
📝 tugmasi ekrandagi **matnli xabarlar**, izohlar va yozuvlarni tarjima qiladi.

## Qanday ishlaydi
1. Telefon ichidagi video ovozi yozib olinadi (Android 10+ `AudioPlaybackCapture`).
2. Har 2–10 soniyalik bo'lak Gemini AI'ga yuboriladi: u nutqni tanib, kerakli tilga tarjima qiladi.
3. Tarjima boshqa ilovalar ustida turadigan suzuvchi oynada chiqadi.

## O'rnatish
1. `apk/JonliTarjimon-v1.0.apk` faylini telefonga yuklab oling va oching ("Noma'lum manbalardan o'rnatish"ga ruxsat bering).
2. Bepul Gemini API kalitini oling: https://aistudio.google.com/apikey
3. Ilovani ochib kalitni kiriting, tilni tanlang va **Boshlash**ni bosing.
4. So'ralgan ruxsatlarni bering: boshqa ilovalar ustida ko'rsatish, mikrofon, ekranni yozish ("Butun ekran").
5. Videoni oching — tarjima pastda chiqadi.

## Suzuvchi oyna tugmalari
- ⏸ / ▶ — to'xtatib turish / davom ettirish
- 📝 — ekrandagi matn va xabarlarni tarjima qilish
- ✕ — o'chirish
- Oynani barmoq bilan yuqori-pastga surish mumkin

## Cheklovlar
- Tarjima 2–5 soniya kechikadi (bo'lak uzunligi + internet).
- Netflix kabi himoyalangan ilovalar ichki ovozni bermaydi — u holda **Mikrofon** rejimini tanlang.
- Ovozli tarjima uchun telefonda shu tilning TTS ovozi o'rnatilgan bo'lishi kerak
  (o'zbekcha ovoz ko'p telefonlarda yo'q; Sozlamalar → Matnni nutqqa aylantirish).
- Ovozli tarjimada video ovozini pasaytiring yoki quloqchin taqing.
- Gemini bepul tarifida daqiqasiga so'rovlar soni cheklangan; limit tugasa oynada ogohlantirish chiqadi.

## Yig'ish (dasturchilar uchun)
```
cd android-translator
./gradlew assembleRelease     # Android SDK kerak (ANDROID_HOME)
```
GitHub'ga push qilinganda `.github/workflows/android-apk.yml` APK'ni avtomatik yig'adi
(Actions → oxirgi run → Artifacts).
