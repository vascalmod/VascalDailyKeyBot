import os
import json
import secrets
import logging
import time
import threading
import requests

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from http.server import HTTPServer, BaseHTTPRequestHandler
from dotenv import load_dotenv

load_dotenv()

# ======================
# CONFIG
# ======================
PH_TZ = ZoneInfo("Asia/Manila")
POLL_INTERVAL = 30
SEND_HOUR = 6  # 6AM PH TIME
MAX_DEVICES = 50

SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

STATE_FILE = os.path.join(os.path.dirname(__file__), "state.json")

HEADERS = {
    "apikey": SUPABASE_SERVICE_KEY,
    "Authorization": f"Bearer {SUPABASE_SERVICE_KEY}",
    "Content-Type": "application/json",
}

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("bot")


# ======================
# STATE
# ======================
def load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE) as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)


# ======================
# TIME
# ======================
def now_ph():
    return datetime.now(PH_TZ)


# ======================
# KEY GENERATION
# ======================
def generate_key():
    return f"VSCL-{secrets.token_hex(6).upper()}"


def create_license(key, created_at):
    payload = {
        "key": key,
        "plan": "12H",
        "max_devices": MAX_DEVICES,
        "strict_mode": False,
        "duration_seconds": 43200,
        "created_at": created_at.isoformat(),
        "expires_at": (created_at + timedelta(hours=12)).isoformat(),
    }

    try:
        r = requests.post(
            f"{SUPABASE_URL}/rest/v1/licenses",
            json=payload,
            headers=HEADERS,
            timeout=15
        )
        return r.ok
    except Exception as e:
        log.error(f"Supabase error: {e}")
        return False


# ======================
# DEVICE COUNT
# ======================
def get_device_count(key):
    try:
        r = requests.get(
            f"{SUPABASE_URL}/rest/v1/devices",
            params={"license_key": f"eq.{key}", "select": "id"},
            headers=HEADERS,
            timeout=15
        )
        if r.ok:
            return len(r.json())
    except Exception as e:
        log.error(f"Device fetch error: {e}")
    return 0


# ======================
# MESSAGE FORMAT (HTML SAFE)
# ======================
def build_message(state, used):
    return (
        "🤖 <b>New License Key Generated</b>\n\n"
        f"Key: <code>{state['key']}</code>\n"
        f"Duration: {state['duration']}\n"
        f"Devices: {used}/{MAX_DEVICES}\n"
        f"Generated: {state['created_at']}\n\n"
        "━━━━━━━━━━━━━━\n"
        "💎 Need your own key?\n"
        "📩 Get access: @finnx2x"
    )


# ======================
# TELEGRAM
# ======================
def send_message(state):
    used = get_device_count(state["key"])
    text = build_message(state, used)

    try:
        r = requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
            json={
                "chat_id": TELEGRAM_CHAT_ID,
                "text": text,
                "parse_mode": "HTML",
            },
            timeout=15
        )

        if r.ok:
            return r.json()["result"]["message_id"]
    except Exception as e:
        log.error(f"Telegram send error: {e}")

    return None


def edit_devices(message_id, state, used):
    text = build_message(state, used)

    try:
        requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/editMessageText",
            json={
                "chat_id": TELEGRAM_CHAT_ID,
                "message_id": message_id,
                "text": text,
                "parse_mode": "HTML",
            },
            timeout=15
        )
    except Exception as e:
        log.error(f"Telegram edit error: {e}")


# ======================
# LOGIC
# ======================
def is_send_hour():
    return now_ph().hour == SEND_HOUR


def is_new_day(state):
    return state.get("date") != str(now_ph().date())


# ======================
# MAIN LOOP
# ======================
class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"OK")

    def do_HEAD(self):
        self.send_response(200)
        self.end_headers()

    def log_message(self, format, *args):
        pass


def start_http_server():
    port = int(os.getenv("PORT", "8080"))
    server = HTTPServer(("0.0.0.0", port), HealthHandler)
    log.info("Health server listening on port %d", port)
    server.serve_forever()


def health_check():
    log.info("═══════════════════════════════════")
    log.info("       BOT HEALTH CHECK")
    log.info("═══════════════════════════════════")

    ok = True

    log.info("Time zone: Asia/Manila (UTC+8)")
    log.info("Current PH time: %s", now_ph().strftime("%Y-%m-%d %H:%M:%S"))
    log.info("Next send hour: %02d:00 PH", SEND_HOUR)

    if SUPABASE_URL and SUPABASE_SERVICE_KEY:
        log.info("Supabase URL: %s", SUPABASE_URL)
        log.info("Supabase key: %s...%s", SUPABASE_SERVICE_KEY[:8], SUPABASE_SERVICE_KEY[-4:])
        try:
            r = requests.get(
                f"{SUPABASE_URL}/rest/v1/",
                headers=HEADERS,
                timeout=10
            )
            if r.status_code in (200, 401, 406):
                log.info("Supabase connectivity: OK (%s)", r.status_code)
            else:
                log.warning("Supabase connectivity: unexpected status %s", r.status_code)
        except Exception as e:
            log.error("Supabase connectivity: FAILED — %s", e)
            ok = False
    else:
        log.error("Supabase config: MISSING — set SUPABASE_URL and SUPABASE_SERVICE_KEY")
        ok = False

    if TELEGRAM_BOT_TOKEN:
        log.info("Telegram token: %s...%s", TELEGRAM_BOT_TOKEN[:8], TELEGRAM_BOT_TOKEN[-4:])
        try:
            r = requests.get(
                f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getMe",
                timeout=10
            )
            if r.ok:
                bot_name = r.json()["result"]["username"]
                log.info("Telegram bot: OK (@%s)", bot_name)
            else:
                log.error("Telegram bot: INVALID TOKEN (%s)", r.status_code)
                ok = False
        except Exception as e:
            log.error("Telegram API: FAILED — %s", e)
            ok = False
    else:
        log.error("Telegram token: MISSING")
        ok = False

    if TELEGRAM_CHAT_ID:
        log.info("Telegram chat ID: %s", TELEGRAM_CHAT_ID)
    else:
        log.error("Telegram chat ID: MISSING")
        ok = False

    log.info("Poll interval: %ds", POLL_INTERVAL)
    log.info("Max devices per key: %d", MAX_DEVICES)
    log.info("State file: %s", STATE_FILE)

    state = load_state()
    if state.get("key"):
        log.info("Existing key found: %s", state["key"])
        log.info("Key created at: %s", state.get("created_at", "N/A"))
        log.info("Last device count: %d", state.get("last_count", 0))
    else:
        log.info("No existing key — will generate at next send hour")

    log.info("═══════════════════════════════════")

    if not ok:
        log.warning("Some checks failed — bot will continue but may not work fully")


def main():
    threading.Thread(target=start_http_server, daemon=True).start()

    health_check()

    state = load_state()
    last_count = state.get("last_count", -1)

    while True:
        now = now_ph()

        if is_send_hour() and is_new_day(state):

            key = generate_key()
            created_at = now  # LOCKED TIME

            if create_license(key, created_at):

                state = {
                    "key": key,
                    "created_at": created_at.strftime("%Y-%m-%d %H:%M:%S"),
                    "duration": "12 Hours",
                    "date": str(now.date()),
                    "message_id": None,
                    "last_count": 0
                }

                message_id = send_message(state)
                state["message_id"] = message_id

                save_state(state)
                last_count = 0

                log.info("New key generated at 6AM PH")

        # ======================
        # UPDATE DEVICE COUNT ONLY
        # ======================
        elif state.get("key") and state.get("message_id"):

            count = get_device_count(state["key"])

            if count != last_count:
                edit_devices(state["message_id"], state, count)

                state["last_count"] = count
                save_state(state)
                last_count = count

        time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    main()
