# Nhắc việc Viber — chạy ngay tại máy của anh/chị

Phần mềm tự đọc tin nhắn Viber trên máy, lọc ra những tin **giao việc / nhờ vả / có hạn** gửi cho anh/chị, rồi dùng một "trợ lý AI chạy ngay trong máy" để bóc thành **danh sách việc cần làm**, hiển thị trên một trang web mở tại máy.

## Cam kết bảo mật
- **Dữ liệu KHÔNG rời khỏi máy.** Trợ lý AI (Qwen) chạy ngay trong máy, không gửi tin nhắn đi đâu.
- Bước đọc Viber: trên Mac chạy trong "hộp cát" **chặn toàn bộ mạng**; trên Windows đã **tắt mọi kết nối ra ngoài** của công cụ đọc. Công cụ chỉ **đọc** file trên máy, không sửa.
- Bảng việc chỉ mở ở `127.0.0.1` (chính máy này), người ngoài không truy cập được.
- **Miễn phí** — không tốn phí AI.

## Cần chuẩn bị (Mac hoặc Windows)
1. **Máy Mac** (chip Apple M1–M4) **hoặc Windows** (10/11, 64-bit).
2. **Viber Desktop** đã cài, đã đăng nhập và để nó tải tin nhắn về.
3. **Python 3** (Windows: tải ở python.org, nhớ tích *Add to PATH*; Mac thường có sẵn).
4. Kết nối mạng **chỉ để cài lần đầu** (tải trợ lý AI). Sau đó dùng được khi không mạng.

---

## 🍎 Nếu dùng MAC
**Cài (một lần):** giải nén → nhấp đúp **`Cai-dat.command`**.
- macOS có thể hỏi an toàn: **Cài đặt hệ thống → Quyền riêng tư & Bảo mật → Vẫn mở (Open Anyway)**, rồi chạy lại.

**Dùng hằng ngày:** nhấp đúp **`Chay.command`** → quét việc + tự mở Bảng việc. Đóng cửa sổ Terminal là tắt bảng.

**Trục trặc:** nhấp đúp **`Tu-kiem.command`** → in ✓/✗ từng phần.

---

## 🪟 Nếu dùng WINDOWS
**Cài (một lần):** giải nén → nhấp đúp **`Cai-dat-Windows.bat`**.
- Windows có thể hỏi SmartScreen: bấm **More info → Run anyway**.
- Nếu báo thiếu Python: cài ở [python.org](https://www.python.org/downloads/) (**tích Add to PATH**) rồi chạy lại.

**Dùng hằng ngày:** nhấp đúp **`Chay-Windows.bat`** → quét việc + tự mở Bảng việc. Đóng cửa sổ là tắt bảng.

**Trục trặc:** nhấp đúp **`Tu-kiem-Windows.bat`** → in ✓/✗ từng phần.

---

Lần quét **đầu tiên** hơi lâu (AI đọc nhiều tin); các lần sau rất nhanh (chỉ xử lý tin mới). Trong bảng: lọc theo mức khẩn, đánh dấu **Xong / Bỏ qua**.

### Tự cập nhật + thông báo
Khi để **cửa sổ Chạy mở**, phần mềm **tự quét Viber định kỳ** (mặc định 2 phút/lần) nên bảng việc **luôn có việc mới mà không cần bấm lại**. Trang web cũng **tự làm mới** (mặc định 20 giây) và khi có việc mới sẽ **hiện thông báo của máy** (lần đầu trình duyệt hỏi *"Cho phép thông báo?"* → bấm **Cho phép/Allow**). Hai chu kỳ này chỉnh trong **⚙ Cấu hình**. Đóng cửa sổ Chạy là dừng tự quét.

### Việc khẩn luôn thấy ngay
Tiêu đề tab trình duyệt hiện **🔴 N khẩn** khi còn việc khẩn chưa xong — liếc qua tab là biết, không cần mở trang.

### Nhận đúng việc của BẠN
Lúc cài, phần mềm **tự nhận ra tài khoản Viber của bạn** (để bắt khi ai @tag bạn) và hỏi thêm **tên mọi người hay gọi bạn** (vd: *Long*, *sếp Long*) — nhờ đó bắt cả tin "anh Long nhờ…". Muốn đổi sau: mở file **`cau-hinh.json`** (xem mẫu `cau-hinh.mau.json`), sửa mục `ten_goi`. `so_ngay` (số ngày quét) và `diem_toi_thieu` (ngưỡng lọc, càng thấp càng bắt nhiều việc hơn nhưng lẫn hơn) cũng chỉnh được ở đây.

## Hỏi đáp nhanh
- **Có đọc trộm Viber không?** Không. Phần mềm chỉ đọc kho tin trên chính máy anh/chị, chạy offline, không gửi đi đâu.
- **Máy yếu có chạy được không?** Được. Máy dưới 18GB RAM sẽ tự dùng bản AI nhẹ hơn.
- **Muốn nhận nhắc qua Telegram?** Có hỗ trợ (tuỳ chọn) — liên hệ người gửi phần mềm để cấu hình.

> Phần mềm nội bộ. Vui lòng không chia sẻ ra ngoài.
