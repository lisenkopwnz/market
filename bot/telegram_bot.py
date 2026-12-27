"""Long-running Telegram bot: generate a fresh report when the user asks for it."""

import json
import os
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR))
from analysis.pipeline import DEFAULT_CSV, main as generate_report  # noqa: E402


BUTTON_TEXT = "Запросить отчёт"


def load_local_env() -> None:
    """Load supported settings from the project's .env without extra packages."""
    env_file = BASE_DIR / ".env"
    if not env_file.is_file():
        return
    aliases = {
        "Telegram Bot Token": "TELEGRAM_BOT_TOKEN",
        "Yandex API Key": "YANDEX_API_KEY",
        "Yandex Model URI": "YANDEX_MODEL_URI",
        "Yandex Folder ID": "YANDEX_FOLDER_ID",
    }
    for line in env_file.read_text(encoding="utf-8-sig").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key = aliases.get(key.strip(), key.strip())
        if key not in {"TELEGRAM_BOT_TOKEN", "SALES_CSV", "YANDEX_API_KEY", "YANDEX_MODEL_URI", "YANDEX_FOLDER_ID"}:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        if value:
            os.environ.setdefault(key, value)


def telegram_request(token: str, method: str, data: dict):
    url = f"https://api.telegram.org/bot{token}/{method}"
    request = Request(url, data=urlencode(data).encode("utf-8"))
    try:
        with urlopen(request, timeout=45) as response:
            payload = json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f"Telegram вернул HTTP {exc.code} для {method}") from exc
    except URLError as exc:
        raise RuntimeError(f"Нет связи с Telegram: {exc.reason}") from exc
    if not payload.get("ok"):
        raise RuntimeError(f"Ошибка Telegram: {payload.get('description', 'неизвестная ошибка')}")
    return payload["result"]


def send_message(token: str, chat_id: int, message: str, *, keyboard: bool = False) -> None:
    data = {"chat_id": chat_id, "text": message}
    if keyboard:
        data["reply_markup"] = json.dumps({
            "keyboard": [[{"text": BUTTON_TEXT}]],
            "resize_keyboard": True,
            "is_persistent": True,
        }, ensure_ascii=False)
    telegram_request(token, "sendMessage", data)


def handle_message(token: str, message: dict, csv_path: Path) -> None:
    chat_id = message.get("chat", {}).get("id")
    if chat_id is None:
        return
    text = (message.get("text") or "").strip()
    command = text.split(maxsplit=1)[0].split("@", 1)[0].lower() if text else ""
    if command in {"/start", "/help", "/chatid"}:
        send_message(
            token,
            chat_id,
            f"Нажмите «{BUTTON_TEXT}», чтобы получить свежую сводку.",
            keyboard=True,
        )
        return
    if text != BUTTON_TEXT and command != "/report":
        return
    try:
        send_message(token, chat_id, "Готовлю отчёт, анализирую данные через YandexGPT…")
        report = generate_report(csv_path)
        priorities = {"high": "Высокий приоритет", "medium": "Средний приоритет", "low": "Низкий приоритет"}
        digest = report.summary + "\n\n" + "\n\n".join(
            f"{item.sku} — {priorities[item.priority]}\n{item.reason}\nЧто сделать: {item.recommendation}"
            for item in report.alerts
        )
    except (ValueError, OSError, RuntimeError) as exc:
        print(f"Ошибка построения сводки: {exc}", file=sys.stderr)
        send_message(token, chat_id, "Не удалось построить сводку. Проверьте CSV и журнал бота.")
        return
    for start in range(0, len(digest), 3500):
        send_message(token, chat_id, digest[start:start + 3500])


def main() -> int:
    try:
        load_local_env()
    except OSError:
        print("Не удалось прочитать .env", file=sys.stderr)
        return 1
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    csv_path = Path(os.environ.get("SALES_CSV", str(DEFAULT_CSV)))
    if not token:
        print("Задайте TELEGRAM_BOT_TOKEN", file=sys.stderr)
        return 1
    print("Бот запущен. Для остановки нажмите Ctrl+C.", flush=True)
    offset = None
    try:
        while True:
            try:
                data = {"timeout": 30, "allowed_updates": json.dumps(["message"])}
                if offset is not None:
                    data["offset"] = offset
                updates = telegram_request(token, "getUpdates", data)
                for update in updates:
                    offset = update["update_id"] + 1
                    message = update.get("message")
                    if message:
                        try:
                            handle_message(token, message, csv_path)
                        except RuntimeError as exc:
                            print(f"Ошибка ответа в чат: {exc}", file=sys.stderr, flush=True)
            except RuntimeError as exc:
                print(f"Ошибка получения сообщений: {exc}", file=sys.stderr, flush=True)
                time.sleep(5)
    except KeyboardInterrupt:
        print("Бот остановлен.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())



