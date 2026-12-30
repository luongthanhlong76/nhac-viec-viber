#!/bin/sh
# Chạy toàn pipeline nhắc việc Viber: kéo tin mới → lọc → AI bóc việc (tăng dần)
# → báo ngay việc khẩn mới qua Telegram. An toàn chạy định kỳ (không bóc lại tin cũ).
#
# Tuỳ biến bằng biến môi trường:
#   VIBER_BACKEND  claude | ollama   (mặc định ollama — chạy tại máy, miễn phí)
#   VIBER_PY       lệnh python       (mặc định python3; bản Claude của riêng anh: ./.venv/bin/python)
#   VIBER_NGAY     số ngày lọc       (mặc định 14)
set -e
cd "$(dirname "$0")"
PY="${VIBER_PY:-python3}"
BACKEND="${VIBER_BACKEND:-ollama}"
NGAY="${VIBER_NGAY:-14}"
MODEL="${VIBER_MODEL:-$(cat .model 2>/dev/null || echo qwen2.5:14b)}"

echo "[$(date '+%F %T')] nạp tin mới…"
"$PY" nap.py
echo "[$(date '+%F %T')] lọc ứng viên ($NGAY ngày)…"
"$PY" loc.py --ngay "$NGAY" --xem 0
echo "[$(date '+%F %T')] AI bóc việc mới (backend: $BACKEND, model: $MODEL)…"
"$PY" phan_tich.py --backend "$BACKEND" --model "$MODEL" --xem 0
echo "[$(date '+%F %T')] gửi email việc mới (nếu bật)…"
"$PY" gui_mail.py
echo "[$(date '+%F %T')] xong."
