#!/bin/sh
# Nạp tin nhắn Viber mới vào DB (tăng dần, an toàn chạy lại nhiều lần).
# Việc "bóc việc" do AI làm NGAY TRONG bảng (tab Hỏi AI) qua API key của bạn —
# không còn pipeline/engine chạy ngoài nữa.
#
#   VIBER_PY   lệnh python (mặc định python3; bản riêng: ./.venv/bin/python)
set -e
cd "$(dirname "$0")"
PY="${VIBER_PY:-python3}"

echo "[$(date '+%F %T')] nạp tin Viber mới…"
"$PY" nap.py
echo "[$(date '+%F %T')] xong."
