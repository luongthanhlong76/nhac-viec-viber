#!/bin/bash
# Quét việc mới từ Viber rồi mở BẢNG VIỆC trong trình duyệt. Nhấp đúp để chạy.
cd "$(dirname "$0")" || exit 1
xattr -dr com.apple.quarantine . 2>/dev/null

# Bảo đảm Ollama đang chạy
OLLAMA=""
for c in ollama /opt/homebrew/opt/ollama/bin/ollama /usr/local/bin/ollama; do
  command -v "$c" >/dev/null 2>&1 && OLLAMA="$c" && break
done
if [ -n "$OLLAMA" ] && ! curl -sf http://127.0.0.1:11434/api/version >/dev/null 2>&1; then
  ("$OLLAMA" serve >/dev/null 2>&1 &)
  for _ in $(seq 1 40); do
    curl -sf http://127.0.0.1:11434/api/version >/dev/null 2>&1 && break
    sleep 0.5
  done
fi

export VIBER_BACKEND=ollama
echo "Đang cập nhật việc từ Viber (lần đầu hơi lâu, để máy chạy)…"
./chay.sh || echo "(có bước lỗi — vẫn mở bảng với dữ liệu đang có)"

# Tiến trình NỀN: tự quét định kỳ để bảng luôn có việc mới (tự tắt khi đóng cửa sổ)
python3 theo_doi.py >/dev/null 2>&1 &
WATCH=$!
trap 'kill $WATCH 2>/dev/null' EXIT INT TERM

echo "Mở bảng việc trong trình duyệt…"
( sleep 2; open "http://127.0.0.1:8787" ) &
echo "Đóng cửa sổ này để tắt bảng việc (và dừng tự quét)."
python3 bang.py
