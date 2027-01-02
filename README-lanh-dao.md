# Nhắc việc Viber — chạy ngay tại máy của anh/chị

Phần mềm tự đọc tin nhắn Viber trên máy, rồi dùng một **trợ lý AI** bóc thành **danh sách việc cần làm**, trả lời các câu như "ai đang chờ mình trả lời?", "mình giao việc gì mà chưa ai phản hồi?", "việc nào quá hạn?" — hiển thị trên một trang web mở tại máy.

## Cam kết & lưu ý bảo mật
- **Đọc Viber là CHỈ ĐỌC, tại máy.** Trên Mac chạy trong "hộp cát" **chặn toàn bộ mạng**; trên Windows công cụ đọc đã **tắt mọi kết nối ra ngoài**. Không sửa/xoá/gửi tin trong Viber.
- **Khi dùng AI thì nội dung tin liên quan được gửi tới nhà cung cấp AI anh/chị tự chọn** (DeepSeek/Claude/OpenAI…) để xử lý. Đây là đánh đổi để có AI mạnh. Không muốn thì không kết nối AI — vẫn xem/tìm tin tại máy được.
- **API key lưu trong máy (Keychain)**, không ghi ra file, không lộ ra trình duyệt.
- Bảng việc chỉ mở ở `127.0.0.1` (chính máy này), người ngoài không vào được.
- **Phí AI:** trả theo lượng dùng cho nhà cung cấp (DeepSeek thường rẻ nhất). Không phải phần mềm miễn phí AI.

## Cần chuẩn bị (Mac hoặc Windows)
1. **Máy Mac** (chip Apple) **hoặc Windows** (10/11, 64-bit).
2. **Viber Desktop** đã cài, đã đăng nhập và để nó tải tin nhắn về.
3. **Python 3** (Windows: tải ở python.org, nhớ tích *Add to PATH*; Mac thường có sẵn). **Không cần cài gì thêm.**
4. Một **API key AI** (khuyến nghị DeepSeek — rẻ). Lấy key xong dán vào tab Hỏi AI.

---

## 🍎 Nếu dùng MAC
**Cài (một lần):** giải nén → nhấp đúp **`Cai-dat.command`**.
- macOS có thể hỏi an toàn: **Cài đặt hệ thống → Quyền riêng tư & Bảo mật → Vẫn mở (Open Anyway)**, rồi chạy lại.

**Dùng hằng ngày:** nhấp đúp **`Chay.command`** → tự mở Bảng việc. Đóng cửa sổ Terminal là tắt bảng.

## 🪟 Nếu dùng WINDOWS
**Cài (một lần):** giải nén → nhấp đúp **`Cai-dat-Windows.bat`**.
- Windows có thể hỏi SmartScreen: bấm **More info → Run anyway**.
- Thiếu Python: cài ở [python.org](https://www.python.org/downloads/) (**tích Add to PATH**) rồi chạy lại.

**Dùng hằng ngày:** nhấp đúp **`Chay-Windows.bat`** → tự mở Bảng việc. Đóng cửa sổ là tắt bảng.

---

## Bật AI (lần đầu)
Vào tab **🤖 Hỏi AI** → chọn nền tảng (khuyến nghị **DeepSeek**) → làm theo hướng dẫn lấy key → dán key → **Lưu & dùng**. Lần đầu sẽ xử lý dữ liệu cũ một lượt (có thanh tiến độ), sau đó chạy ngầm. Xong là hỏi được bằng tiếng Việt tự nhiên.
