"""MCP server — cổng CHỈ ĐỌC cho các chatbot AI (Claude, ChatGPT…) hỏi kho Viber.

Chạy tại máy (stdio), không mở ra internet, không gửi gì đi đâu. Một app AI chạy
trên CHÍNH máy này (vd Claude Desktop) kết nối, gọi các công cụ tìm/đọc bên dưới để
tự lấy tin gốc về và tự tổng hợp câu trả lời. KHÔNG có công cụ ghi/sửa — tuyệt đối
an toàn với dữ liệu.

Thuần thư viện chuẩn Python (không cần cài gì). Ai tải project về cũng dựng được:
    python3 mcp_server.py --cau-hinh   # in sẵn cấu hình dán vào app AI
    python3 mcp_server.py              # chạy server (app AI tự gọi, không gõ tay)

Giao thức: JSON-RPC 2.0 theo dòng qua stdin/stdout (chuẩn MCP stdio).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import bang
import du_an
import tim_kiem

TEN = "viber-nhac-viec"
PHIEN_BAN = "1.0.0"
GIOI_HAN_MAX = 200  # trần số tin mỗi lần tìm, tránh đổ cả kho

# Tay cầm stdout gốc để ghi JSON-RPC (chế độ stdio). KHÔNG đổi hướng stdout ở cấp
# module — để bang.py import an toàn; việc chuyển hướng làm trong chay() thôi.
_OUT = sys.stdout


def _gui(msg: dict) -> None:
    _OUT.write(json.dumps(msg, ensure_ascii=False) + "\n")
    _OUT.flush()


def _so_ngay(a: dict):
    v = a.get("so_ngay")
    return int(v) if v else None


def _han(n: int) -> int:
    return max(1, min(int(n), GIOI_HAN_MAX))


# ---- Các công cụ (CHỈ ĐỌC) — dùng lại đúng engine của dashboard ----

def _tim_tin(a: dict):
    con = bang._ket_noi()
    try:
        rows = tim_kiem.tim(
            con, (a.get("tu_khoa") or "").strip(), _so_ngay(a),
            _han(a.get("gioi_han", 40)), (a.get("nguoi") or "").strip(),
            (a.get("loai") or "").strip(), (a.get("tu_ngay") or "").strip(),
            (a.get("den_ngay") or "").strip(), day_du=True)
    finally:
        con.close()
    return [{"nhom": r["ten_chat"], "nguoi_gui": r["nguoi_gui"],
             "thoi_gian": r["thoi_gian"], "loai": r["loai"],
             "noi_dung": r["doan"], "chat_id": r["chat_id"], "token": r["token"]}
            for r in rows]


def _nhom_cua_tim(a: dict):
    con = bang._ket_noi()
    try:
        return tim_kiem.nhom_khop(
            con, (a.get("tu_khoa") or "").strip(), _so_ngay(a),
            (a.get("nguoi") or "").strip(), (a.get("loai") or "").strip(),
            (a.get("tu_ngay") or "").strip(), (a.get("den_ngay") or "").strip())
    finally:
        con.close()


def _tin_gan_day(a: dict):
    return bang.lay_chat_tin(int(a["chat_id"]), _so_ngay(a))


def _ngu_canh(a: dict):
    return bang.lay_ngu_canh(str(a["token"]),
                             int(a.get("truoc", 4)), int(a.get("sau", 4)))


def _mention(a: dict):
    return bang.lay_mention(_so_ngay(a), True)


def _danh_sach_nhom(a: dict):
    return bang.lay_cac_chat(_so_ngay(a), (a.get("tim") or "").strip())


def _danh_sach_chu_de(a: dict):
    return du_an.lay_ds()


def _chi_tiet_chu_de(a: dict):
    return du_an.chi_tiet(int(a["id"]))


_NGAY = {"type": "integer", "description": "Chỉ lấy trong N ngày gần đây (bỏ trống = tất cả)."}
_LOC = {
    "tu_khoa": {"type": "string", "description": "Cụm từ tìm (không dấu cũng được, ≥3 ký tự)."},
    "nguoi": {"type": "string", "description": "Lọc theo tên người gửi (khớp một phần)."},
    "loai": {"type": "string", "description": "text/photo/video/file/link/call; 'anh'=ảnh+video."},
    "tu_ngay": {"type": "string", "description": "Từ ngày YYYY-MM-DD."},
    "den_ngay": {"type": "string", "description": "Đến ngày YYYY-MM-DD."},
    "so_ngay": _NGAY,
}

CONG_CU = {
    "tim_tin": (_tim_tin,
        "Tìm TIN NHẮN trong kho Viber theo bất kỳ tổ hợp: từ khoá + người gửi + "
        "loại + khoảng ngày. Trả nguyên văn tin + nhóm + người + thời gian. Đây là "
        "công cụ chính để lấy dẫn chứng gốc.",
        {**_LOC, "gioi_han": {"type": "integer", "description": "Số tin tối đa (mặc định 40, trần 200)."}}),
    "nhom_cua_tim": (_nhom_cua_tim,
        "Cùng bộ lọc với tim_tin nhưng GOM theo nhóm: mỗi nhóm + số tin khớp. "
        "Dùng để biết một gom nhóm Viber/từ khoá đang bàn ở những nhóm nào.", _LOC),
    "tin_gan_day": (_tin_gan_day,
        "Đọc toàn bộ tin GẦN ĐÂY của MỘT nhóm (cũ→mới) để nắm diễn biến hội thoại. "
        "Lấy chat_id từ tim_tin hoặc danh_sach_nhom.",
        {"chat_id": {"type": "integer", "description": "ID nhóm/cuộc."}, "so_ngay": _NGAY}),
    "ngu_canh": (_ngu_canh,
        "Vài tin XUNG QUANH một tin cụ thể (xem bối cảnh chỗ được nhắc tới). "
        "Lấy token từ kết quả tim_tin.",
        {"token": {"type": "string", "description": "token của tin (từ tim_tin)."},
         "truoc": {"type": "integer", "description": "Số tin trước (mặc định 4)."},
         "sau": {"type": "integer", "description": "Số tin sau (mặc định 4)."}}),
    "mention": (_mention,
        "Các tin NHẮC TÊN chủ nhân (@tag) — việc/câu hỏi người khác gửi trực tiếp cho mình.",
        {"so_ngay": _NGAY}),
    "danh_sach_nhom": (_danh_sach_nhom,
        "Liệt kê các nhóm/cuộc trò chuyện (kèm tin cuối, số tin), mới nhất lên trên. "
        "Tìm theo tên nhóm hoặc nội dung.",
        {"tim": {"type": "string", "description": "Lọc theo tên nhóm / nội dung."}, "so_ngay": _NGAY}),
    "danh_sach_chu_de": (_danh_sach_chu_de,
        "Liệt kê các CHỦ ĐỀ (gom nhiều nhóm Viber về một mối) kèm số nhóm.", {}),
    "chi_tiet_chu_de": (_chi_tiet_chu_de,
        "Chi tiết một gom nhóm Viber: các nhóm thuộc gom nhóm Viber đó.",
        {"id": {"type": "integer", "description": "ID gom nhóm Viber (từ danh_sach_chu_de)."}}),
}


def _liet_ke_cong_cu() -> list:
    ds = []
    for ten, (_, mota, props) in CONG_CU.items():
        ds.append({
            "name": ten,
            "description": mota,
            "inputSchema": {"type": "object", "properties": props,
                            "required": [k for k, v in props.items()
                                         if k in ("chat_id", "token", "id")]},
        })
    return ds


def _goi_cong_cu(ten: str, args: dict) -> dict:
    if ten not in CONG_CU:
        return {"content": [{"type": "text", "text": f"Không có công cụ '{ten}'."}], "isError": True}
    try:
        kq = CONG_CU[ten][0](args or {})
        return {"content": [{"type": "text",
                             "text": json.dumps(kq, ensure_ascii=False, indent=1)}]}
    except Exception as loi:  # trả lỗi gọn cho model, không làm sập server
        return {"content": [{"type": "text", "text": f"Lỗi khi chạy '{ten}': {loi}"}], "isError": True}


def _xu_ly(req: dict):
    """Trả (result, is_notification). Notification (không id) → không phản hồi."""
    method = req.get("method")
    rid = req.get("id")
    la_tb = rid is None

    if method == "initialize":
        pv = (req.get("params") or {}).get("protocolVersion") or "2025-06-18"
        return {"protocolVersion": pv,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": TEN, "version": PHIEN_BAN}}, la_tb
    if method in ("notifications/initialized", "notifications/cancelled"):
        return None, True
    if method == "ping":
        return {}, la_tb
    if method == "tools/list":
        return {"tools": _liet_ke_cong_cu()}, la_tb
    if method in ("resources/list",):
        return {"resources": []}, la_tb
    if method in ("prompts/list",):
        return {"prompts": []}, la_tb
    if method == "tools/call":
        p = req.get("params") or {}
        return _goi_cong_cu(p.get("name", ""), p.get("arguments") or {}), la_tb
    return "__unknown__", la_tb


def chay() -> None:
    # Chế độ stdio: mọi print lạc của thư viện đẩy sang stderr để không làm hỏng
    # luồng JSON-RPC trên stdout.
    global _OUT
    _OUT = sys.stdout
    sys.stdout = sys.stderr
    for dong in sys.stdin:
        dong = dong.strip()
        if not dong:
            continue
        try:
            req = json.loads(dong)
        except json.JSONDecodeError:
            continue
        rid = req.get("id")
        try:
            kq, la_tb = _xu_ly(req)
        except Exception as loi:
            if rid is not None:
                _gui({"jsonrpc": "2.0", "id": rid,
                      "error": {"code": -32603, "message": str(loi)}})
            continue
        if la_tb:
            continue
        if kq == "__unknown__":
            _gui({"jsonrpc": "2.0", "id": rid,
                  "error": {"code": -32601, "message": f"Không hỗ trợ method: {req.get('method')}"}})
        else:
            _gui({"jsonrpc": "2.0", "id": rid, "result": kq})


def in_cau_hinh() -> None:
    """In sẵn khối cấu hình để dán vào app AI (Claude Desktop…)."""
    thu_muc = Path(__file__).resolve().parent
    venv = thu_muc / ".venv" / "bin" / "python"
    python = str(venv) if venv.exists() else sys.executable
    cau_hinh = {"mcpServers": {TEN: {"command": python, "args": [str(thu_muc / "mcp_server.py")]}}}
    # In ra stderr-đã-thành-stdout? Không — dùng tay cầm gốc để người đọc thấy.
    _OUT.write(json.dumps(cau_hinh, ensure_ascii=False, indent=2) + "\n")
    _OUT.write(
        "\n→ Claude Desktop: dán khối trên vào "
        "~/Library/Application Support/Claude/claude_desktop_config.json "
        "(gộp vào 'mcpServers' nếu đã có), rồi khởi động lại Claude Desktop.\n"
        "→ App khác hỗ trợ MCP: khai báo một server stdio với 'command' và 'args' như trên.\n")
    _OUT.flush()


if __name__ == "__main__":
    if "--cau-hinh" in sys.argv:
        in_cau_hinh()
    else:
        try:
            chay()
        except (KeyboardInterrupt, BrokenPipeError):
            pass
