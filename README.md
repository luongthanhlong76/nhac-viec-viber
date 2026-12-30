# Nhắc việc Viber

Công cụ chạy **tại máy** giúp lãnh đạo không bỏ sót việc được giao trong hàng nghìn nhóm Viber: tự đọc tin nhắn Viber trên máy, lọc ra **việc cần làm / được nhắc tên**, rồi hiện lên một trang tổng hợp và (tuỳ chọn) gửi email nhắc.

> Dành cho người dùng Mac và Windows trong nội bộ. Dữ liệu nằm tại máy, không đẩy lên đâu.

---

## Cài đặt

1. Vào mục **[Releases](../../releases/latest)** → tải **`nhac-viec-viber.zip`**
   (KHÔNG phải "Source code (zip)" — file đó GitHub tự sinh, bên trong rỗng).
2. Giải nén, mở đúng thư mục cho máy của bạn:
   - **Mac** → thư mục `Mac` → nhấp đúp `Cai-dat.command` (1 lần), sau đó `Chay.command`.
   - **Windows** → thư mục `Windows` → nhấp đúp `Cai-dat-Windows.bat` (1 lần), sau đó `Chay-Windows.bat`.
3. Mở trình duyệt vào địa chỉ hiện ra (mặc định `http://127.0.0.1:8787`) để xem bảng việc.

Mỗi thư mục đã tự chứa đầy đủ, không cần file ở thư mục kia.

---

## Cách hoạt động

```
Viber (trên máy)  →  đọc tin nhắn  →  lọc & phân tích  →  bảng việc + nhắc
```

1. **Đọc dữ liệu Viber ngay trên máy** (chỉ đọc, không gửi/sửa gì trong Viber).
2. **Lọc & phân tích** để tìm việc được giao, người nhắc, hạn, độ khẩn.
3. **Hiển thị** trên trang tổng hợp tại máy (`127.0.0.1`), kèm trạng thái mở/xong.
4. **Nhắc** (tuỳ chọn): gửi email cho mỗi việc mới nếu người dùng tự bật.

Có sẵn **tự cập nhật**: khi có bản mới trên Releases, app hiện popup để người dùng bấm cập nhật.

---

## Bảo mật & riêng tư

- **Dữ liệu chạy và lưu tại máy.** Tin nhắn Viber, cơ sở dữ liệu việc (`db.sqlite`), cấu hình cá nhân **không bao giờ** được đóng gói hay gửi đi — gói cài đặt chỉ gồm mã nguồn và công cụ.
- **Chỉ đọc Viber**, không gửi/sửa/xoá tin nhắn.
- **Gửi email là tuỳ chọn và mặc định TẮT.** Chỉ khi người dùng tự bật thì *nội dung việc mới* mới rời máy qua dịch vụ gửi thông báo nội bộ (NobleX) để tạo email. Không bật thì không có gì rời máy.
- **Không thu thập**, không gửi thống kê, không đăng nhập tài khoản.
- **Tự cập nhật** chỉ tải từ trang Releases chính thức của repo này.

---

## Minh bạch

- **Toàn bộ mã nguồn công khai** tại repo này; bản trong [Releases](../../releases/latest) chính là mã chạy, không khác.
- **Không có cửa hậu (backdoor)** — mọi việc app làm đều nằm trong mã, ai cũng đọc và kiểm chứng được.
- Bạn có thể đối chiếu từng dòng để tự xác nhận: app **chỉ đọc Viber tại máy**, không gửi dữ liệu đi đâu, trừ email nhắc **khi bạn tự bật**.

## Phiên bản

File `phien-ban.json` ở nhánh chính là "mốc phiên bản" để app biết có bản mới; bản tải thật nằm trong Releases.
