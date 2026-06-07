#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

if [ ! -d .venv ]; then
  python3 -m venv .venv
fi

. .venv/bin/activate
pip install -q -r requirements.txt
python -m py_compile bot.py webhook.py database.py blockchain.py config.py

mkdir -p logs

# Stop old local instances if running from this folder
pkill -f "$(pwd)/bot.py" 2>/dev/null || true
pkill -f "$(pwd)/webhook.py" 2>/dev/null || true

nohup python3 webhook.py > logs/webhook.log 2>&1 &
echo $! > logs/webhook.pid

nohup python3 bot.py > logs/bot.log 2>&1 &
echo $! > logs/bot.pid

echo "OK: bot + webhook started"
echo "Bot PID: $(cat logs/bot.pid)"
echo "Webhook PID: $(cat logs/webhook.pid)"
echo "Webhook URL: http://SERVER_IP:8088/bank-webhook/$(python3 - <<'PY'
from config import WEBHOOK_TOKEN
print(WEBHOOK_TOKEN)
PY
)"
echo "Logs:"
echo "  tail -f logs/bot.log"
echo "  tail -f logs/webhook.log"
