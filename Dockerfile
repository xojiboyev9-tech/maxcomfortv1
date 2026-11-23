FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HOST=0.0.0.0 \
    PORT=8000 \
    DB_PATH=/app/data/maxcomfort.db \
    UPLOAD_DIR=/app/data/uploads

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY db.py server.py telegram_bot.py ./
COPY public ./public

RUN mkdir -p /app/data /app/data/uploads /app/public/uploads

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import os, urllib.request; urllib.request.urlopen(f\"http://127.0.0.1:{os.getenv('PORT', '8000')}/api/health\", timeout=3)" || exit 1

# Standart holatda FastAPI server ishga tushadi.
# Railway/Docker'da bitta servis ichida Telegram Botni ham ishga tushirish uchun RUN_BOT=1 qiling.
CMD ["sh", "-c", "mkdir -p /app/data/uploads && if [ \"$RUN_BOT\" = \"1\" ]; then python telegram_bot.py & fi; exec uvicorn server:app --host 0.0.0.0 --port ${PORT:-8000}"]
