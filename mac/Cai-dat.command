#!/bin/bash
# Bộ cài "Nhắc việc Viber" cho macOS — chạy TẠI MÁY, miễn phí, dữ liệu KHÔNG rời máy.
# Nhấp đúp để chạy. Chỉ cần làm một lần.
cd "$(dirname "$0")" || exit 1
echo "════════════════════════════════════════════════"
echo "   Cài đặt: NHẮC VIỆC VIBER (chạy tại máy)"
echo "════════════════════════════════════════════════"
echo ""

# Gỡ cờ cách ly (Gatekeeper) + cấp quyền chạy
xattr -dr com.apple.quarantine . 2>/dev/null
chmod +x chay.sh bin/viberdb *.command 2>/dev/null

# 1) Python 3
if ! command -v python3 >/dev/null 2>&1; then
  echo "❌ Máy chưa có Python 3. Hãy chạy lệnh dưới (cửa sổ cài sẽ hiện ra), xong mở lại bộ cài:"
  echo "       xcode-select --install"
  read -r -p "Nhấn Enter để thoát…"; exit 1
fi
echo "✓ Python 3: $(python3 --version 2>&1)"

# 2) Ollama (engine AI chạy tại máy)
OLLAMA=""
for c in ollama /opt/homebrew/opt/ollama/bin/ollama /usr/local/bin/ollama; do
  command -v "$c" >/dev/null 2>&1 && OLLAMA="$c" && break
done
if [ -z "$OLLAMA" ]; then
  echo "• Chưa có Ollama."
  if command -v brew >/dev/null 2>&1; then
    echo "  Đang cài qua Homebrew…"
    brew install ollama && OLLAMA="ollama"
  fi
fi
if [ -z "$OLLAMA" ]; then
  echo "⚠ Hãy tải Ollama tại  https://ollama.com/download  — cài xong mở lại bộ cài này."
  read -r -p "Nhấn Enter để thoát…"; exit 1
fi
echo "✓ Ollama: $OLLAMA"

# 3) Bật Ollama (nền)
if ! curl -sf http://127.0.0.1:11434/api/version >/dev/null 2>&1; then
  echo "• Đang bật Ollama…"
  ("$OLLAMA" serve >/dev/null 2>&1 &)
  for _ in $(seq 1 40); do
    curl -sf http://127.0.0.1:11434/api/version >/dev/null 2>&1 && break
    sleep 0.5
  done
fi

# 4) Tải model (chọn theo RAM: <18GB dùng bản nhẹ)
MODEL="qwen2.5:14b"
RAM=$(( $(sysctl -n hw.memsize) / 1073741824 ))
if [ "$RAM" -lt 18 ]; then
  MODEL="qwen2.5:7b"
  echo "• RAM ${RAM}GB → dùng model nhẹ: $MODEL"
fi
echo "• Tải model $MODEL (một lần, vài GB — có thể lâu)…"
"$OLLAMA" pull "$MODEL"
echo "$MODEL" > .model

# 5) Kiểm tra Viber Desktop + đọc được dữ liệu máy này
if [ ! -d "$HOME/Library/Application Support/ViberPC" ]; then
  echo "⚠ Chưa thấy Viber Desktop. Hãy cài Viber, ĐĂNG NHẬP, để nó tải tin nhắn về rồi mở lại bộ cài."
  read -r -p "Nhấn Enter để thoát…"; exit 1
fi
echo "• Kiểm tra đọc & giải mã Viber của máy này…"
if sandbox-exec -p '(version 1)(allow default)(deny network*)' bin/viberdb info >/dev/null 2>&1; then
  echo "✓ Đọc Viber OK (chạy trong hộp cát, KHÔNG có mạng)."
else
  echo "⚠ Chưa đọc được viber.db (có thể Viber chưa tải xong tin). Cứ tiếp tục; chạy lại sau nếu cần."
fi

# 6) Danh tính chủ máy (để nhận việc nhờ đích danh) — tổng quát, không gắn cứng tên
HANDLE=$(sandbox-exec -p '(version 1)(allow default)(deny network*)' bin/viberdb info 2>/dev/null \
         | awk '/^account/ && /default=true/ {print $4; exit}')
[ -z "$HANDLE" ] && HANDLE=$(sandbox-exec -p '(version 1)(allow default)(deny network*)' bin/viberdb info 2>/dev/null \
         | awk '/^account/ {print $4; exit}')
echo ""
echo "• Tài khoản Viber của máy này (tự dò): @${HANDLE:-?}"
if [ -f cau-hinh.json ]; then
  echo "• Đã có cau-hinh.json — giữ nguyên."
else
  echo "  Mọi người hay gọi tên anh/chị trong Viber là gì? (vd: Long, sếp Long)"
  echo "  Gõ, cách nhau bằng dấu phẩy. Bỏ trống nếu chủ yếu bị @tag rồi Enter."
  read -r -p "  Tên gọi: " TENGOI
  TENGOI="$TENGOI" python3 - <<'PY'
import json, os
raw = os.environ.get("TENGOI", "")
ten = [t.strip() for t in raw.split(",") if t.strip()]
json.dump({"handle": "", "ten_goi": ten, "so_ngay": 14, "diem_toi_thieu": 6},
          open("cau-hinh.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("✓ Đã tạo cau-hinh.json" + (f" (tên: {', '.join(ten)})" if ten else " (chỉ dùng @tag)"))
PY
fi

echo ""
echo "════════════════════════════════════════════════"
echo "✅ CÀI XONG!"
echo "   Nhấp đúp \"Chay.command\" để quét việc và xem bảng."
echo "════════════════════════════════════════════════"
read -r -p "Nhấn Enter để đóng…"
