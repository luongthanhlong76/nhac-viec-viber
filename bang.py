"""Phần 4a — Dashboard web local xem & quản lý việc.

Chạy máy chủ nhỏ (stdlib, chỉ localhost), đọc bảng `viec` trong db.sqlite,
cho anh lọc theo độ khẩn / số ngày và đánh dấu Xong / Bỏ qua. Trạng thái lưu
ở bảng `trang_thai_viec` để nhắc không lặp lại việc đã xử lý.

    .venv/bin/python bang.py        # mở http://127.0.0.1:8787

Không gửi gì ra ngoài — toàn bộ chạy tại máy.
"""
from __future__ import annotations

import json
import os
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import cap_nhat
import chu_nhan as cn
import gui_mail

THU_MUC = Path(__file__).resolve().parent
DB = THU_MUC / "db.sqlite"
TRANG = THU_MUC / "trang.html"
HOST, CONG = "127.0.0.1", 8787

HOP_LE = {"mo", "xong", "bo"}


def _ket_noi() -> sqlite3.Connection:
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS trang_thai_viec(
            token      INTEGER PRIMARY KEY,
            trang_thai TEXT NOT NULL DEFAULT 'mo',
            cap_nhat   TEXT DEFAULT (datetime('now','localtime'))
        )
        """
    )
    con.commit()
    return con


def lay_viec(so_ngay: int | None, do_khan: str | None, gom_xong: bool) -> list[dict]:
    con = _ket_noi()
    try:
        dieu_kien = ["1=1"]
        tham: list = []
        if so_ngay:
            dieu_kien.append("v.thoi_gian >= date('now', ?)")
            tham.append(f"-{so_ngay} days")
        if do_khan:
            dieu_kien.append("v.do_khan = ?")
            tham.append(do_khan)
        if not gom_xong:
            dieu_kien.append("COALESCE(t.trang_thai,'mo') = 'mo'")

        sql = f"""
            SELECT v.token, v.ten_chat, v.thoi_gian, v.nguoi_nho, v.viec,
                   v.han, v.do_khan, v.noi_dung,
                   COALESCE(t.trang_thai,'mo') AS trang_thai,
                   c.loai AS loai_chat, ti.sdt AS sdt
            FROM viec v
            LEFT JOIN trang_thai_viec t ON t.token = v.token
            LEFT JOIN chat c ON c.chat_id = v.chat_id
            LEFT JOIN tin ti ON ti.token = v.token
            WHERE {' AND '.join(dieu_kien)}
            ORDER BY v.thoi_gian DESC
        """
        ket = []
        for r in con.execute(sql, tham):
            d = dict(r)
            # token là int64, vượt giới hạn số an toàn của JS → trả về dạng chuỗi
            # để trình duyệt không làm sai lệch giá trị.
            d["token"] = str(d["token"])
            ket.append(d)
        return ket
    finally:
        con.close()


def dem(so_ngay: int | None = None) -> dict:
    """Đếm theo ĐÚNG khoảng ngày đang xem (để khớp với danh sách hiển thị
    và với nút 'Xong tất cả'). so_ngay=None nghĩa là tính tất cả."""
    con = _ket_noi()
    try:
        loc_ngay, tham = "", []
        if so_ngay:
            loc_ngay = "WHERE v.thoi_gian >= date('now', ?)"
            tham.append(f"-{int(so_ngay)} days")
        row = con.execute(
            f"""
            SELECT
              SUM(CASE WHEN COALESCE(t.trang_thai,'mo')='mo' THEN 1 ELSE 0 END) AS mo,
              SUM(CASE WHEN v.do_khan='cao' AND COALESCE(t.trang_thai,'mo')='mo'
                       THEN 1 ELSE 0 END) AS cao_mo,
              SUM(CASE WHEN v.thoi_gian >= date('now','-7 days')
                       AND COALESCE(t.trang_thai,'mo')='mo' THEN 1 ELSE 0 END) AS tuan,
              COUNT(*) AS tong
            FROM viec v LEFT JOIN trang_thai_viec t ON t.token = v.token
            {loc_ngay}
            """,
            tham,
        ).fetchone()
        return {k: (row[k] or 0) for k in row.keys()}
    finally:
        con.close()


def doc_cau_hinh_web() -> dict:
    """Cấu hình cho trang web: giá trị thô + handle thực dùng + có mật khẩu chưa.

    KHÔNG trả API key NobleX ra ngoài.
    """
    ch = cn.nap_cau_hinh()
    return {
        "handle": ch.get("handle", ""),
        "handle_hieu_luc": cn.doc_chu_nhan().handle,  # handle thật sự đang dùng (có thể tự dò)
        "ten_goi": ch.get("ten_goi", []),
        "so_ngay": ch.get("so_ngay", cn.SO_NGAY_MAC_DINH),
        "diem_toi_thieu": ch.get("diem_toi_thieu", cn.DIEM_TOI_THIEU_MAC_DINH),
        "quet_moi_giay": cn.quet_moi_giay(),
        "web_lam_moi_giay": cn.web_lam_moi_giay(),
        "gom_phut": cn.gom_phut(),
        "mail": cn.mail(),
        "co_api_key": gui_mail.co_api_key(),  # key dùng chung đã có sẵn trong bản cài chưa
    }


def luu_cau_hinh_web(body: dict) -> bool:
    """Ghi cấu hình từ web (chỉ phần người dùng khai; key dùng chung đã hardcode)."""
    cn.ghi_cau_hinh(body)
    return True


def dat_trang_thai(token: int, trang_thai: str) -> bool:
    if trang_thai not in HOP_LE:
        return False
    con = _ket_noi()
    try:
        con.execute(
            """
            INSERT INTO trang_thai_viec(token, trang_thai, cap_nhat)
            VALUES (?, ?, datetime('now','localtime'))
            ON CONFLICT(token) DO UPDATE SET
              trang_thai = excluded.trang_thai, cap_nhat = excluded.cap_nhat
            """,
            (token, trang_thai),
        )
        con.commit()
        return True
    finally:
        con.close()


def dat_trang_thai_nhieu(tokens: list, trang_thai: str) -> int:
    """Đặt trạng thái cho nhiều việc cùng lúc. Trả về số việc đã đổi."""
    if trang_thai not in HOP_LE or not tokens:
        return 0
    con = _ket_noi()
    try:
        con.executemany(
            """
            INSERT INTO trang_thai_viec(token, trang_thai, cap_nhat)
            VALUES (?, ?, datetime('now','localtime'))
            ON CONFLICT(token) DO UPDATE SET
              trang_thai = excluded.trang_thai, cap_nhat = excluded.cap_nhat
            """,
            [(int(t), trang_thai) for t in tokens],
        )
        con.commit()
        return len(tokens)
    finally:
        con.close()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # tắt log ồn
        pass

    def _json(self, data, ma=200) -> None:
        raw = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(ma)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        u = urlparse(self.path)
        if u.path in ("/", "/index.html"):
            html = TRANG.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
        elif u.path == "/api/viec":
            q = parse_qs(u.query)
            so_ngay = int(q.get("ngay", ["0"])[0]) or None
            do_khan = q.get("khan", [""])[0] or None
            gom_xong = q.get("xong", ["0"])[0] == "1"
            self._json({"viec": lay_viec(so_ngay, do_khan, gom_xong), "dem": dem(so_ngay)})
        elif u.path == "/api/cau-hinh":
            self._json(doc_cau_hinh_web())
        elif u.path == "/api/kiem-tra-cap-nhat":
            self._json(cap_nhat.kiem_tra())
        else:
            self._json({"loi": "không tìm thấy"}, 404)

    def _doc_body(self) -> dict:
        n = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(n) or b"{}")

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            if path == "/api/trangthai":
                body = self._doc_body()
                ok = dat_trang_thai(int(body["token"]), str(body["trang_thai"]))
                self._json({"ok": ok}, 200 if ok else 400)
            elif path == "/api/xong-tat-ca":
                body = self._doc_body()
                so = dat_trang_thai_nhieu(body.get("tokens", []), str(body.get("trang_thai", "xong")))
                self._json({"ok": True, "so": so})
            elif path == "/api/cau-hinh":
                luu_cau_hinh_web(self._doc_body())
                self._json({"ok": True})
            elif path == "/api/thu-mail":
                ok = gui_mail.gui_thu()
                self._json({"ok": ok}, 200 if ok else 400)
            elif path == "/api/cap-nhat":
                kq = cap_nhat.cap_nhat()
                self._json(kq, 200 if kq.get("ok") else 400)
            else:
                self._json({"loi": "không tìm thấy"}, 404)
        except Exception as loi:  # gồm cả lỗi gọi AI (Ollama tắt…) → báo gọn, không sập luồng
            self._json({"ok": False, "loi": f"{type(loi).__name__}: {loi}"}, 400)


def main() -> None:
    srv = ThreadingHTTPServer((HOST, CONG), Handler)
    print(f"Dashboard việc Viber: http://{HOST}:{CONG}  (Ctrl+C để dừng)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.shutdown()


if __name__ == "__main__":
    main()
