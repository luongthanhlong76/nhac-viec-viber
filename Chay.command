#!/bin/bash
# Mở BẢNG VIỆC VIBER trong trình duyệt. Nhấp đúp để chạy.
# Server tự nạp tin mới định kỳ; "bóc việc" bằng AI làm trong tab Hỏi AI (API key của bạn).
cd "$(dirname "$0")" || exit 1
xattr -dr com.apple.quarantine . 2>/dev/null

PY=python3
[ -x ".venv/bin/python" ] && PY=".venv/bin/python"

echo "Nạp tin Viber (lần đầu hơi lâu)…"
VIBER_PY="$PY" ./chay.sh || echo "(bước nạp có lỗi — vẫn mở bảng với dữ liệu đang có)"

echo "Mở bảng việc trong trình duyệt…"
( sleep 2; open "http://127.0.0.1:8787" ) &
echo "Đóng cửa sổ này để tắt bảng việc."
"$PY" bang.py
