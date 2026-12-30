#!/bin/bash
# Tự kiểm tra cài đặt "Nhắc việc Viber". Nhấp đúp để chạy. Toàn lệnh ĐỌC, không sửa gì.
# Trục trặc thì chạy cái này, chụp màn hình gửi người hỗ trợ.
cd "$(dirname "$0")" || exit 1
echo "══════════════════════════════════════"
echo "   TỰ KIỂM: Nhắc việc Viber"
echo "══════════════════════════════════════"
ok() { echo "  ✓ $1"; }
no() { echo "  ✗ $1"; LOI=$((LOI+1)); }
LOI=0

# 1) Python
if command -v python3 >/dev/null 2>&1; then ok "Python 3: $(python3 --version 2>&1)"
else no "Chưa có Python 3 → chạy: xcode-select --install"; fi

# 2) Ollama cài?
OLLAMA=""
for c in ollama /opt/homebrew/opt/ollama/bin/ollama /usr/local/bin/ollama; do
  command -v "$c" >/dev/null 2>&1 && OLLAMA="$c" && break
done
[ -n "$OLLAMA" ] && ok "Ollama đã cài: $OLLAMA" || no "Chưa cài Ollama → chạy lại Cai-dat.command"

# 3) Ollama đang chạy?
DANG_CHAY=0
if curl -sf http://127.0.0.1:11434/api/version >/dev/null 2>&1; then ok "Ollama đang chạy"; DANG_CHAY=1
else no "Ollama CHƯA chạy → mở Chay.command (nó tự bật) hoặc chạy: ollama serve"; fi

# 4) Model đã tải? (chỉ kiểm được khi Ollama đang chạy)
MODEL="$(cat .model 2>/dev/null || echo qwen2.5:14b)"
if [ "$DANG_CHAY" -eq 0 ]; then echo "  • Chưa kiểm được model (bật Ollama rồi kiểm lại)"
elif "$OLLAMA" list 2>/dev/null | grep -q "${MODEL%%:*}"; then ok "Model AI đã tải: $MODEL"
else no "Chưa tải model $MODEL → chạy lại Cai-dat.command"; fi

# 5) Viber Desktop
if [ -d "$HOME/Library/Application Support/ViberPC" ]; then ok "Có dữ liệu Viber Desktop"
else no "Chưa thấy Viber Desktop → cài & đăng nhập Viber, để nó tải tin về"; fi

# 6) Đọc & giải mã được Viber (hộp cát chặn mạng)?
if sandbox-exec -p '(version 1)(allow default)(deny network*)' bin/viberdb info >/dev/null 2>&1; then
  ok "Đọc & giải mã Viber OK (không cần mạng)"
else no "Chưa đọc được viber.db (Viber chưa tải xong tin, hoặc chưa đăng nhập)"; fi

# 7) Kho việc đã tạo chưa?
if [ -f db.sqlite ]; then
  SO=$(python3 -c "import sqlite3;print(sqlite3.connect('db.sqlite').execute('select count(*) from viec').fetchone()[0])" 2>/dev/null || echo "?")
  ok "Đã có kho dữ liệu (db.sqlite) — số việc đã bóc: $SO"
else echo "  • Chưa có kho việc — bình thường nếu chưa chạy Chay.command lần nào"; fi

echo "──────────────────────────────────────"
if [ "$LOI" -eq 0 ]; then echo "✅ TẤT CẢ OK — nhấp đúp Chay.command để dùng."
else echo "⚠ Có $LOI mục chưa đạt (dấu ✗ ở trên). Làm theo gợi ý rồi kiểm lại."; fi
echo "══════════════════════════════════════"
read -r -p "Nhấn Enter để đóng…"
exit 0
