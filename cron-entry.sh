#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
"$(dirname "$0")/.venv/bin/python" bot.py >> /var/log/telegram-bot.log 2>&1
