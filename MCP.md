# Cổng MCP — hỏi kho Viber bằng Claude / ChatGPT

`mcp_server.py` là một **cổng CHỈ ĐỌC** để các chatbot AI kết nối vào kho Viber của
bạn, tự lấy tin gốc về và tự tổng hợp câu trả lời. Thuần thư viện chuẩn Python —
**không cần cài gì thêm**.

## An toàn & riêng tư
- **Chỉ đọc**: không có công cụ ghi/sửa/xoá. Chatbot không thể đổi dữ liệu.
- **Chạy tại máy (stdio)**: server không mở ra internet. Chỉ app AI chạy trên
  **chính máy này** (vd Claude Desktop) mới kết nối được.
- Lưu ý: khi chatbot đám mây trả lời, **nội dung tin nó đọc sẽ được gửi lên máy
  chủ hãng AI** (OpenAI/Anthropic…). Đây là đánh đổi của việc dùng chatbot đám mây.

## Cài đặt (mỗi máy tải project về làm 1 lần)
```bash
python3 mcp_server.py --cau-hinh     # in ra khối cấu hình với đường dẫn đúng của máy
```
Dán khối đó vào cấu hình app AI, rồi khởi động lại app.

- **Claude Desktop**: file `~/Library/Application Support/Claude/claude_desktop_config.json`
  (macOS) — gộp vào mục `mcpServers` nếu đã có.
- **App khác hỗ trợ MCP**: khai báo một MCP server kiểu *stdio* với `command` và
  `args` y như khối in ra.

> Mức hỗ trợ MCP khác nhau theo app: Claude Desktop nối thẳng; ChatGPT/Gemini/Grok/
> DeepSeek tuỳ phiên bản (thường cần bật connector hoặc qua API). Server này chuẩn
> MCP nên app nào hỗ trợ là chạy được.

## Các công cụ (8, đều chỉ đọc)
| Công cụ | Làm gì |
|---|---|
| `tim_tin` | Tìm tin theo từ khoá (không dấu được) + người + loại + khoảng ngày; trả nguyên văn |
| `nhom_cua_tim` | Cùng bộ lọc, gom theo nhóm + số tin khớp |
| `tin_gan_day` | Đọc toàn bộ tin gần đây của một nhóm (nắm diễn biến) |
| `ngu_canh` | Vài tin quanh một tin cụ thể |
| `mention` | Các tin nhắc tên mình (@tag) |
| `danh_sach_nhom` | Liệt kê/tìm các nhóm, cuộc trò chuyện |
| `danh_sach_chu_de` | Liệt kê các chủ đề (gom nhiều nhóm) |
| `chi_tiet_chu_de` | Các nhóm thuộc một chủ đề |

## Ví dụ câu hỏi (gõ thẳng trong Claude/ChatGPT đã nối MCP)
- "Trong Viber tháng này ai nhắc tôi việc gì? Tổng hợp giúp."
- "Tìm mọi trao đổi về *hợp đồng Accor* và tóm tắt tình hình."
- "Nhóm nào đang bàn nhiều về *báo giá* nhất tuần qua?"

## Cách nhanh nhất: tab "Kết nối AI" trong dashboard
Mở dashboard (http://127.0.0.1:8787) → tab **⚙️ Kết nối AI**. Ở đó có sẵn:
- **URL kết nối** `http://127.0.0.1:8787/mcp` (nút sao chép) — dùng cho ChatGPT / Claude **desktop chạy trên chính máy này**.
- Hướng dẫn từng bước cho ChatGPT và Claude, kèm khối cấu hình stdio cho Claude Desktop.

> Endpoint `/mcp` nhúng thẳng trong server dashboard (luôn chạy qua launchd) — không cần bật thêm tiến trình.
> Chỉ nghe ở 127.0.0.1 (máy này). Điện thoại muốn dùng phải bật chế độ LAN (chưa bật).
