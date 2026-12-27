FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt
COPY analysis/ /app/analysis/
COPY bot/ /app/bot/
COPY data/ /app/data/

CMD ["python", "bot/telegram_bot.py"]

