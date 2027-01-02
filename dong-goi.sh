#!/bin/bash
# Tạo file .zip gửi cho người dùng không quen GitHub. Hai thư mục TỰ CHỨA:
#   nhac-viec-viber/Mac/      → người dùng Mac mở, chạy độc lập
#   nhac-viec-viber/Windows/  → người dùng Windows mở, chạy độc lập
# CHỈ gồm mã nguồn + công cụ + hướng dẫn (danh sách trắng).
# KHÔNG BAO GIỜ kèm db.sqlite, .venv, cau-hinh.json, dữ liệu Viber cá nhân.
set -e
cd "$(dirname "$0")"
OUT="nhac-viec-viber-$(date +%Y%m%d).zip"
ROOT="$(mktemp -d)/nhac-viec-viber"
MAC="$ROOT/Mac"
WIN="$ROOT/Windows"
mkdir -p "$MAC/bin" "$WIN/bin"

# Mã nguồn dùng CHUNG cho cả hai nền (copy vào mỗi thư mục để tự chứa).
CHUNG=(nap.py chu_nhan.py bang.py trang.html chung.py
       hoi_dap.py hoi_tin.py hoi_ai.py hoi_viec.py hoi_viec_ai.py
       ai_ngoai.py boc_ai.py du_an.py bao_cao.py mau_thuan.py
       tim_kiem.py cap_nhat.py mcp_server.py tro_chuyen.py
       PHIEN_BAN cau-hinh.mau.json README-lanh-dao.md he_thong_hoi_ai.txt)
for f in "${CHUNG[@]}"; do
  cp "$f" "$MAC/"
  cp "$f" "$WIN/"
done

# Riêng Mac
cp chay.sh Cai-dat.command Chay.command "$MAC/"
cp bin/viberdb "$MAC/bin/"
chmod +x "$MAC/chay.sh" "$MAC/bin/viberdb" "$MAC"/*.command

# Riêng Windows
cp Cai-dat-Windows.bat Chay-Windows.bat Cai-dat-Windows.ps1 Chay-Windows.ps1 "$WIN/"
cp bin/viberdb.exe "$WIN/bin/"

# Hướng dẫn chọn thư mục ở gốc
cat > "$ROOT/DOC-TRUOC-KHI-DUNG.txt" <<'TXT'
NHẮC VIỆC VIBER — chọn đúng thư mục cho máy của bạn:

•  Dùng máy Mac      →  mở thư mục  "Mac"      rồi nhấp đúp  Cai-dat.command (1 lần), sau đó  Chay.command
•  Dùng máy Windows  →  mở thư mục  "Windows"  rồi nhấp đúp  Cai-dat-Windows.bat (1 lần), sau đó  Chay-Windows.bat

Mỗi thư mục đã đầy đủ, không cần file ở thư mục kia.
Dữ liệu chạy tại máy, không rời máy. Lần đầu vào tab "Hỏi AI" hãy dán API key
(khuyến nghị DeepSeek — rẻ) để bật AI. Xem thêm README-lanh-dao.md.
TXT

# Nén
rm -f "$OUT"
( cd "$(dirname "$ROOT")" && zip -r -q "$OLDPWD/$OUT" "nhac-viec-viber" )
rm -rf "$(dirname "$ROOT")"

echo "✅ Đã tạo: $OUT"
echo "   Kiểm tra KHÔNG có dữ liệu cá nhân:"
if unzip -l "$OUT" | grep -qiE "db\.sqlite|tro_chuyen\.sqlite|\.venv|__pycache__|cau-hinh\.json|\.email-mat-khau|khoa_noblex|khoa-cong"; then
  echo "   ❌ CẢNH BÁO: có file lạ trong gói — DỪNG, kiểm tra lại!"
else
  echo "   ✓ Sạch (không có db.sqlite/tro_chuyen.sqlite/.venv/cau-hinh.json)."
fi
echo ""
unzip -l "$OUT"
