# Telegram Daily Key Bot

24/7 bot that generates a 12-hour license key at midnight, sends it to a Telegram channel, and monitors device usage live.

## Files

| File | Description |
|------|-------------|
| `bot.py` | Main script — generates key, inserts to Supabase, sends to Telegram, monitors device count |
| `railway.json` | Railway deployment config |
| `requirements.txt` | Python dependencies |

## Run Locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your credentials
.venv/bin/python bot.py
```

## Deploy on Railway

[![Deploy on Railway](https://railway.app/button.svg)](https://railway.app/new)

1. Push this repo to GitHub
2. Go to [railway.app](https://railway.app) → New Project → Deploy from GitHub repo
3. Add environment variables in Railway dashboard:

| Variable | Description |
|----------|-------------|
| `SUPABASE_URL` | Supabase project URL |
| `SUPABASE_SERVICE_KEY` | Supabase service role key |
| `TELEGRAM_BOT_TOKEN` | Bot token from @BotFather |
| `TELEGRAM_CHAT_ID` | Target channel/chat ID |

4. Set start command (in Railway settings): `python bot.py`
5. Deploy — the bot runs 24/7 automatically

## Behavior

- **Midnight (12am UTC):** Generates a new 12H / 10-device key and posts to Telegram
- **24/7:** Polls device count every 30 seconds, updates the Telegram message live when users log in
- **Auto-restart:** Railway restarts the bot if it crashes

## BotFather Setup

1. Chat with [@BotFather](https://t.me/BotFather) on Telegram
2. Send `/newbot` and follow prompts
3. Copy the API token to `TELEGRAM_BOT_TOKEN`
4. Add bot as admin to your channel
5. Get chat ID via `https://api.telegram.org/bot<TOKEN>/getUpdates`
