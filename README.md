# Nhắc việc Viber

Công cụ chạy **tại máy** giúp người dùng không bỏ sót việc được giao trong hàng nghìn nhóm/chat Viber: tự đọc tin nhắn Viber trên máy, rồi một **trợ lý AI** (dùng API key của chính bạn) bóc ra **việc cần làm / ai đang chờ mình / việc mình giao mà chưa ai phản hồi / việc quá hạn**, hiển thị trên một trang tổng hợp mở ngay tại máy.

> Dành cho người dùng **Mac** và **Windows**. Đọc Viber là **chỉ đọc, chạy tại máy**.

---

## Cài đặt

**Cách A — tải bản đóng gói (không cần biết GitHub):** vào **[Releases](../../releases/latest)** → tải `nhac-viec-viber.zip` → giải nén → mở đúng thư mục máy bạn:
- **Mac** → thư mục `Mac` → nhấp đúp `Cai-dat.command` (1 lần), sau đó `Chay.command`.
- **Windows** → thư mục `Windows` → nhấp đúp `Cai-dat-Windows.bat` (1 lần), sau đó `Chay-Windows.bat`.

**Cách B — chạy từ mã nguồn:** cần **Python 3** (toàn bộ dùng thư viện chuẩn, **không phải cài gói nào**) và **Viber Desktop** đã đăng nhập.
```bash
python3 nap.py      # nạp tin nhắn Viber vào DB (chạy tại máy)
python3 bang.py     # mở server, vào http://127.0.0.1:8787
```

Mở trình duyệt vào `http://127.0.0.1:8787`. **Lần đầu vào tab 🤖 Hỏi AI**, dán **API key** của bạn để bật AI (khuyến nghị **DeepSeek** — rẻ, hiệu quả).

---

## Cách hoạt động

```
Viber (trên máy)  →  đọc tin (chỉ đọc)  →  AI bóc việc  →  bảng việc + Hỏi AI
```

1. **Đọc dữ liệu Viber ngay trên máy** (chỉ đọc, không gửi/sửa gì trong Viber). Mac chạy trong "hộp cát" chặn mạng; Windows dùng công cụ đọc đã tắt kết nối ra ngoài.
2. **AI bóc việc**: khi bạn dùng tab Hỏi AI, nội dung các tin liên quan được gửi tới **nhà cung cấp AI bạn chọn** (DeepSeek/Claude/OpenAI…) để bóc thành việc + trả lời câu hỏi.
3. **Hiển thị** trên trang tại máy (`127.0.0.1`), kèm trạng thái mở/xong/bỏ.

---

## Bảo mật & riêng tư (đọc kỹ)

- **Đọc Viber là chỉ đọc, tại máy.** Tin nhắn gốc, cơ sở dữ liệu (`db.sqlite`), cấu hình cá nhân **không bao giờ** được đóng gói hay đẩy lên GitHub — repo chỉ gồm mã nguồn.
- **Khi dùng AI thì dữ liệu CÓ rời máy:** để trả lời, nội dung các tin liên quan được gửi tới **API của nhà cung cấp AI bạn tự chọn**. Đây là đánh đổi để có AI mạnh; nếu không muốn, đừng kết nối AI — các tab xem tin/tìm kiếm vẫn chạy tại máy.
- **API key lưu trong Keychain/Credential của hệ điều hành**, không ghi ra file, không lộ ra trình duyệt, không nằm trong repo.
- **Không email, không telemetry, không đăng nhập tài khoản, không cửa hậu.** Toàn bộ mã công khai tại repo này.
- Trang chỉ mở ở `127.0.0.1` (chính máy này).

---

## Phí AI

AI dùng **API key của bạn**, trả tiền theo lượng dùng cho nhà cung cấp (không phải trả cho repo này). **DeepSeek** thường rẻ nhất. Đây **không phải** phần mềm "miễn phí AI".
