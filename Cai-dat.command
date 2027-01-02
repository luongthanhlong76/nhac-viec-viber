#!/bin/bash
# Bộ cài "Nhắc việc Viber" cho macOS. Nhấp đúp để chạy. Chỉ cần làm một lần.
# Chạy tại máy, dữ liệu KHÔNG rời máy. "Bóc việc" bằng AI qua API key của bạn
# (kết nối ngay trong tab Hỏi AI) — không cần cài engine gì nặng.
cd "$(dirname "$0")" || exit 1
echo "════════════════════════════════════════════════"
echo "   Cài đặt: NHẮC VIỆC VIBER"
echo "════════════════════════════════════════════════"
echo ""

# Gỡ cờ cách ly (Gatekeeper) + cấp quyền chạy
xattr -dr com.apple.quarantine . 2>/dev/null
chmod +x chay.sh bin/viberdb *.command 2>/dev/null

# 1) Python 3 (toàn bộ dùng thư viện chuẩn — không cần cài thêm gói nào)
if ! command -v python3 >/dev/null 2>&1; then
  echo "❌ Máy chưa có Python 3. Chạy lệnh dưới (cửa sổ cài hiện ra), xong mở lại bộ cài:"
  echo "       xcode-select --install"
  read -r -p "Nhấn Enter để thoát…"; exit 1
fi
echo "✓ Python 3: $(python3 --version 2>&1)"

# 2) Viber Desktop + đọc được dữ liệu máy này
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

# 3) Danh tính chủ máy (để nhận việc nhờ đích danh) — tự dò, không gắn cứng tên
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
json.dump({"handle": "", "ten_goi": ten, "so_ngay": 14},
          open("cau-hinh.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("✓ Đã tạo cau-hinh.json" + (f" (tên: {', '.join(ten)})" if ten else " (chỉ dùng @tag)"))
PY
fi

echo ""
echo "════════════════════════════════════════════════"
echo "✅ CÀI XONG!"
echo "   Nhấp đúp \"Chay.command\" để mở bảng việc."
echo "   Lần đầu vào tab 🤖 Hỏi AI, dán API key (khuyến nghị DeepSeek — rẻ) để bật AI."
echo "════════════════════════════════════════════════"
read -r -p "Nhấn Enter để đóng…"
