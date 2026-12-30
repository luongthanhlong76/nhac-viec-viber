"""Gửi THÔNG BÁO VIỆC MỚI qua NobleX Notify — mỗi việc một email, gửi ngay.

Khác gửi SMTP: NobleX không nhận HTML thô. Nội dung đẹp nằm trong TEMPLATE trên
CMS (noblex), code chỉ gọi POST /v1/notifications với templateCode + variables.

- Thông số dịch vụ (máy chủ, mã mẫu, mã truy cập) nằm trong `dich_vu.py`.
- Chỉ email nhận + bật + chỉ-khẩn là tuỳ người dùng (cau-hinh.json qua chu_nhan.mail()).
- Mỗi việc mới gửi NGAY một notification riêng; chống trùng bằng bảng `da_gui_mail`
  và Idempotency-Key = token của việc.

    python gui_mail.py        # gửi các việc mới (nếu đã bật)
    python gui_mail.py thu    # gửi 1 mail thử để kiểm cấu hình

Lưu ý riêng tư: bật mail = nội dung việc rời máy qua CMS NobleX. Mặc định TẮT.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import urllib.error
import urllib.request
from pathlib import Path

import chu_nhan as cn
import dich_vu as dv

THU_MUC = Path(__file__).resolve().parent
DB = THU_MUC / "db.sqlite"

# Nhãn + màu độ khẩn truyền cho template (để template khỏi phải tự xử lý điều kiện).
_NHAN_KHAN = {"cao": "Gấp", "vua": "Vừa", "thap": "Thường"}
_MAU_KHAN = {"cao": "#e5484d", "vua": "#f5a524", "thap": "#8b8d98"}


# --- Sẵn sàng gửi? -----------------------------------------------------------
def co_api_key() -> bool:
    """Đã có mã truy cập dịch vụ + máy chủ chưa."""
    return bool(dv.MA_TRUY_CAP.strip() and dv.MAY_CHU.strip())


# --- Dữ liệu việc mới --------------------------------------------------------
def _ket_noi() -> sqlite3.Connection:
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("CREATE TABLE IF NOT EXISTS da_gui_mail(token INTEGER PRIMARY KEY)")
    con.commit()
    return con


def _viec_moi(con: sqlite3.Connection, chi_khan: bool, so_ngay: int) -> list[sqlite3.Row]:
    dk = ["COALESCE(t.trang_thai,'mo')='mo'", "v.token NOT IN (SELECT token FROM da_gui_mail)"]
    tham: list = []
    if so_ngay:
        dk.append("v.thoi_gian >= date('now', ?)")
        tham.append(f"-{so_ngay} days")
    if chi_khan:
        dk.append("v.do_khan='cao'")
    sql = f"""
        SELECT v.token, v.ten_chat, v.thoi_gian, v.nguoi_nho, v.viec, v.han,
               v.do_khan, v.noi_dung
        FROM viec v LEFT JOIN trang_thai_viec t ON t.token = v.token
        WHERE {' AND '.join(dk)}
        ORDER BY v.thoi_gian ASC
    """
    return list(con.execute(sql, tham))


# --- Biến gửi cho template NobleX --------------------------------------------
def _bien(v: sqlite3.Row) -> dict:
    """Các biến {{...}} template NobleX sẽ dựng nội dung. Luôn là chuỗi."""
    return {
        "viec": (v["viec"] or "Việc mới").strip(),
        "nguoiNho": (v["nguoi_nho"] or "").strip(),
        "tenChat": (v["ten_chat"] or "").strip(),
        "thoiGian": (v["thoi_gian"] or "").strip(),
        "han": (v["han"] or "").strip(),
        "noiDung": (v["noi_dung"] or "").strip(),
        "doKhan": v["do_khan"] or "thap",
        "nhanKhan": _NHAN_KHAN.get(v["do_khan"], "Thường"),
        "mauKhan": _MAU_KHAN.get(v["do_khan"], _MAU_KHAN["thap"]),
    }


# --- Gọi API NobleX ----------------------------------------------------------
class _LoiCauHinh(Exception):
    """Lỗi cấu hình (mã truy cập sai / template chưa xuất bản…) — dừng cả vòng để anh sửa."""


def _gui_notify(nguoi_nhan: str, token: int, bien: dict) -> bool:
    """POST thẳng NobleX /v1/notifications. Hợp đồng 4 nhóm trạng thái:

      202/200/201 đã nhận         → True  (đánh dấu đã gửi)
      409/410/422 bỏ qua vĩnh viễn → True  (chặn/hỏng — đừng gửi lại, đánh dấu để khỏi lặp)
      400/401/403/404 lỗi cấu hình → ném _LoiCauHinh (dừng vòng, báo anh sửa)
      429 / 5xx / mạng            → False (lỗi tạm — thử lại vòng sau)
    """
    payload = {
        "channel": "email",
        "templateCode": dv.MA_MAU,
        "to": {"email": nguoi_nhan},
        "variables": bien,
        "tags": ["viber-nhac-viec"],
    }
    body = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {dv.MA_TRUY_CAP}",
        "Idempotency-Key": f"viber-viec-{token}",
    }
    req = urllib.request.Request(f"{dv.MAY_CHU}/v1/notifications", data=body, method="POST", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status in (200, 201, 202)
    except urllib.error.HTTPError as e:
        if e.code in (409, 410, 422):
            print(f"  việc {token}: người nhận bị chặn/thư hỏng — bỏ qua, không gửi lại.")
            return True  # đánh dấu đã xử lý để khỏi lặp
        if e.code in (400, 401, 403, 404):
            raise _LoiCauHinh(f"HTTP {e.code}")
        print(f"  việc {token}: lỗi tạm thời HTTP {e.code} — thử lại vòng sau.")
        return False
    except OSError as e:
        print(f"  việc {token}: lỗi mạng {type(e).__name__} — thử lại vòng sau.")
        return False


# --- Luồng gửi ---------------------------------------------------------------
def gui_viec_moi() -> int:
    """Gửi MỖI việc mới một notification (nếu đã bật & đủ cấu hình). Trả về số đã gửi."""
    cfg = cn.mail()
    if not cfg["bat"]:
        return 0
    if not (co_api_key() and cfg["nguoi_nhan"]):
        print("Chưa đủ cấu hình (thiếu mã dịch vụ hoặc email nhận) — bỏ qua.")
        return 0
    con = _ket_noi()
    try:
        viec = _viec_moi(con, cfg["chi_khan"], cn.so_ngay())
        if not viec:
            return 0
        so = 0
        for v in viec:
            try:
                xong = _gui_notify(cfg["nguoi_nhan"], v["token"], _bien(v))
            except _LoiCauHinh as loi:
                print(f"Dừng gửi mail — lỗi cấu hình NobleX: {loi}. Sửa rồi chạy lại.")
                break
            if not xong:
                break  # lỗi tạm thời → dừng, vòng sau gửi tiếp
            con.execute("INSERT OR IGNORE INTO da_gui_mail(token) VALUES (?)", (v["token"],))
            con.commit()
            so += 1
        if so:
            print(f"Đã gửi {so} notification việc mới → {cfg['nguoi_nhan']}")
        return so
    finally:
        con.close()


def gui_thu() -> bool:
    """Gửi 1 notification thử để kiểm cấu hình."""
    cfg = cn.mail()
    if not (co_api_key() and cfg["nguoi_nhan"]):
        print("Chưa đủ cấu hình (thiếu mã dịch vụ hoặc email nhận).")
        return False
    mau = {
        "viec": "Thử cấu hình gửi mail", "nguoiNho": "Hệ thống",
        "tenChat": "Nhắc việc Viber", "thoiGian": "bây giờ", "han": "",
        "noiDung": "Nếu bạn nhận được thư này, NobleX đã hoạt động.",
        "doKhan": "vua", "nhanKhan": "Vừa", "mauKhan": _MAU_KHAN["vua"],
    }
    try:
        return _gui_notify(cfg["nguoi_nhan"], 0, mau)
    except _LoiCauHinh as loi:
        print(f"Lỗi cấu hình NobleX: {loi}")
        return False


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "thu":
        print("OK — đã gửi (xem hộp thư)." if gui_thu() else "Thất bại — kiểm cấu hình/mã dịch vụ.")
    else:
        gui_viec_moi()


if __name__ == "__main__":
    main()
