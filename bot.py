import os
import json
import secrets
import logging
import time
from datetime import datetime, timedelta, timezone

import requests
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger(__name__)

SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
STATE_FILE = os.path.join(os.path.dirname(__file__), "state.json")
POLL_INTERVAL = 30

HEADERS = {
    "apikey": SUPABASE_SERVICE_KEY,
    "Authorization": f"Bearer {SUPABASE_SERVICE_KEY}",
    "Content-Type": "application/json",
    "Prefer": "return=representation",
}


def load_state() -> dict:
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE) as f:
                return json.load(f)
        except Exception as e:
            log.warning("Failed to load state: %s", e)
    return {}


def save_state(state: dict):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)


def generate_key() -> str:
    rand_bytes = secrets.token_bytes(6)
    return f"VSCL-{rand_bytes.hex().upper()}"


def create_license(key: str) -> bool:
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(hours=12)

    payload = {
        "key": key,
        "plan": "12H",
        "max_devices": 10,
        "strict_mode": False,
        "duration_days": 1,
        "duration_seconds": 43200,
        "created_at": now.isoformat(),
        "expires_at": expires_at.isoformat(),
    }

    resp = requests.post(
        f"{SUPABASE_URL}/rest/v1/licenses", json=payload, headers=HEADERS
    )
    if resp.status_code == 201:
        log.info("License created: %s", key)
        return True
    log.error("Supabase insert failed: %s %s", resp.status_code, resp.text)
    return False


def get_device_count(key: str) -> int:
    resp = requests.get(
        f"{SUPABASE_URL}/rest/v1/devices",
        params={"license_key": f"eq.{key}", "select": "id"},
        headers=HEADERS,
    )
    if resp.ok and isinstance(resp.json(), list):
        return len(resp.json())
    return 0


def is_key_expired(key: str) -> bool:
    resp = requests.get(
        f"{SUPABASE_URL}/rest/v1/licenses",
        params={"key": f"eq.{key}", "select": "expires_at"},
        headers=HEADERS,
    )
    if not resp.ok:
        return True
    data = resp.json()
    if not isinstance(data, list) or not data:
        return True
    expires = data[0].get("expires_at")
    if not expires:
        return True
    return datetime.now(timezone.utc) > datetime.fromisoformat(expires)


def build_message(key: str, used: int) -> str:
    return (
        f"*New License Key Generated*\n\n"
        f"Key: `{key}`\n"
        f"Plan: 12H\n"
        f"Devices: {used}/10\n"
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
    )


def send_message(key: str) -> int | None:
    used = get_device_count(key)
    msg = build_message(key, used)

    resp = requests.post(
        f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
        json={
            "chat_id": TELEGRAM_CHAT_ID,
            "text": msg,
            "parse_mode": "Markdown",
        },
    )
    if resp.ok:
        mid = resp.json()["result"]["message_id"]
        log.info("Message sent (id=%s) devices %d/10", mid, used)
        return mid
    log.error("Telegram send failed: %s %s", resp.status_code, resp.text)
    return None


def edit_message(message_id: int, key: str, used: int) -> bool:
    msg = build_message(key, used)

    resp = requests.post(
        f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/editMessageText",
        json={
            "chat_id": TELEGRAM_CHAT_ID,
            "message_id": message_id,
            "text": msg,
            "parse_mode": "Markdown",
        },
    )
    if resp.ok:
        log.info("Message updated (id=%s) devices %d/10", message_id, used)
        return True
    return False


def is_midnight() -> bool:
    now = datetime.now(timezone.utc)
    return now.hour == 0 and now.minute == 0


def should_generate_new(state: dict) -> bool:
    now = datetime.now(timezone.utc)
    gen_date = state.get("generated_date")
    if not gen_date:
        return True
    gen = datetime.fromisoformat(gen_date)
    return gen.date() < now.date()


def main():
    log.info("Starting 24/7 monitor...")
    state = load_state()
    key = state.get("key")
    message_id = state.get("message_id")
    last_count = state.get("last_count", -1)

    while True:
        now = datetime.now(timezone.utc)

        if should_generate_new(state) and now.hour == 0 and now.minute <= 1:
            log.info("Midnight — generating new key")
            key = generate_key()
            if not create_license(key):
                log.error("Failed to create license, retrying in 60s")
                time.sleep(60)
                continue

            message_id = send_message(key)
            state = {
                "key": key,
                "message_id": message_id,
                "last_count": 0,
                "generated_date": now.isoformat(),
            }
            save_state(state)
            last_count = 0

        elif key and not is_key_expired(key):
            count = get_device_count(key)
            if count != last_count and message_id:
                edit_message(message_id, key, count)
                last_count = count
                state["last_count"] = count
                save_state(state)
        else:
            if key:
                log.info("Key expired, waiting for midnight")

        time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    main()
