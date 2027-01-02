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
import re
import sqlite3
import subprocess
import sys
import time
import unicodedata
from difflib import SequenceMatcher
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import threading

import ai_ngoai
import bao_cao
import boc_ai
import cap_nhat
import chu_nhan as cn
import du_an
import hoi_ai
import tro_chuyen
import mau_thuan
import tim_kiem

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


NGUONG_TRUNG = 0.72   # độ giống tối thiểu để coi 2 việc là trùng


def _chuan_viec(s: str) -> str:
    """Chuẩn hoá chữ việc để so trùng: thường hoá, bỏ dấu, bỏ ký tự lạ."""
    s = unicodedata.normalize("NFD", (s or "").lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").replace("đ", "d")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", s)).strip()


def _danh_dau_trung(rows: list[dict]) -> None:
    """Gom các việc GIỐNG NHAU (cùng việc nhắc ở nhiều nhóm/nhiều lần) thành cụm,
    gắn trung=số bản trùng + trung_ds=[{ten_chat, token}] cho mỗi việc."""
    n = len(rows)
    chuan = [_chuan_viec(r.get("viec")) for r in rows]
    cha = list(range(n))
    # Chỉ so trùng với VIỆC THẬT (chỉ đạo/giao việc/yêu cầu/cam kết/phê duyệt);
    # bỏ qua tin chat riêng dạng "trả lời" vì text mẫu giống nhau hàng loạt.
    viec_that = {"giao_viec", "chi_dao", "phe_duyet", "cam_ket", "yeu_cau"}
    hop_le = [i for i in range(n)
              if rows[i].get("loai_viec") in viec_that and len(chuan[i]) >= 8]

    def tim(x: int) -> int:
        while cha[x] != x:
            cha[x] = cha[cha[x]]
            x = cha[x]
        return x

    for pi in range(len(hop_le)):
        i = hop_le[pi]
        for pj in range(pi + 1, len(hop_le)):
            j = hop_le[pj]
            a, b = chuan[i], chuan[j]
            giong = (a == b
                     or (len(a) >= 12 and len(b) >= 12 and (a in b or b in a))
                     or SequenceMatcher(None, a, b).ratio() >= NGUONG_TRUNG)
            if giong:
                cha[tim(j)] = tim(i)

    cum: dict[int, list[int]] = {}
    for i in range(n):
        cum.setdefault(tim(i), []).append(i)
    for r in rows:
        r["trung"] = 0
        r["trung_ds"] = []
    for idxs in cum.values():
        if len(idxs) < 2:
            continue
        for i in idxs:
            khac = [rows[j] for j in idxs if j != i]
            rows[i]["trung"] = len(khac)
            rows[i]["trung_ds"] = [{"ten_chat": r.get("ten_chat"), "token": r.get("token")} for r in khac]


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
                   v.loai AS loai_viec, v.nguoi_giao, v.nguoi_nhan, v.han_ngay,
                   COALESCE(t.trang_thai,'mo') AS trang_thai,
                   c.loai AS loai_chat, ti.sdt AS sdt
            FROM viec v
            LEFT JOIN trang_thai_viec t ON t.token = v.token
            LEFT JOIN chat c ON c.chat_id = v.chat_id
            LEFT JOIN tin ti ON ti.token = v.token
            WHERE {' AND '.join(dieu_kien)}
            ORDER BY v.thoi_gian DESC
        """
        from datetime import date as _date
        hom_nay = _date.today().isoformat()
        ket = []
        for r in con.execute(sql, tham):
            d = dict(r)
            # token là int64, vượt giới hạn số an toàn của JS → trả về dạng chuỗi
            # để trình duyệt không làm sai lệch giá trị.
            d["token"] = str(d["token"])
            # Cờ hạn: quá hạn / hôm nay / còn hạn (so han_ngay với hôm nay).
            hn = (d.get("han_ngay") or "").strip()
            if hn and len(hn) == 10:
                d["qua_han"] = hn < hom_nay and d["trang_thai"] == "mo"
                d["han_hom_nay"] = hn == hom_nay and d["trang_thai"] == "mo"
            else:
                d["qua_han"] = False
                d["han_hom_nay"] = False
            ket.append(d)
        _danh_dau_trung(ket)   # gắn cờ việc trùng
        return ket
    finally:
        con.close()


def lay_mention(so_ngay: int | None, gom_xong: bool) -> list[dict]:
    """Tab Mention lấy THẲNG tin @tag từ tin gốc (luật bi_tag), KHÔNG qua bóc việc.

    Mỗi lần bị @tag = 1 dòng; trạng thái xong/chưa dùng chung bảng trang_thai_viec
    theo token tin. Không có hạn/loại việc (đó là của tab Việc)."""
    handle = (cn.doc_chu_nhan().handle or "").strip().lower()
    if not handle:
        return []
    tag = "@" + handle
    con = _ket_noi()
    try:
        dieu_kien = ["instr(lower(t.noi_dung), ?) > 0", "t.loai != 'service'", "c.loai != 'direct'"]
        tham: list = [tag]
        if so_ngay:
            dieu_kien.append("t.thoi_gian >= date('now','localtime', ?)")
            tham.append(f"-{so_ngay} days")
        if not gom_xong:
            dieu_kien.append("COALESCE(tt.trang_thai,'mo') = 'mo'")
        sql = f"""
            SELECT t.token, t.chat_id, c.ten AS ten_chat, c.loai AS loai_chat,
                   t.thoi_gian, t.nguoi_gui, t.noi_dung,
                   COALESCE(tt.trang_thai,'mo') AS trang_thai
            FROM tin t
            JOIN chat c ON c.chat_id = t.chat_id
            LEFT JOIN trang_thai_viec tt ON tt.token = t.token
            WHERE {' AND '.join(dieu_kien)}
            ORDER BY t.ts DESC
            LIMIT 500
        """
        ket = []
        for r in con.execute(sql, tham):
            d = dict(r)
            d["token"] = str(d["token"])
            d["nguoi_nho"] = d.pop("nguoi_gui") or "?"   # ai đã nhắc anh
            # Tin gốc — không có việc/loại/hạn (đó là của tab Việc)
            d["viec"] = ""
            d["loai_viec"] = ""
            d["nguoi_giao"] = d["nguoi_nhan"] = ""
            d["han"] = d["han_ngay"] = ""
            d["qua_han"] = d["han_hom_nay"] = False
            d["sdt"] = ""
            ket.append(d)
        return ket
    finally:
        con.close()


def lay_cac_chat(so_ngay: int | None, tim: str) -> list[dict]:
    """Tab 'Tất cả tin' — DANH SÁCH cuộc trò chuyện (giống Viber): mỗi nhóm/người
    một dòng, kèm tin cuối + số tin, mới nhất lên trên. Tìm theo tên chat/nội dung."""
    con = _ket_noi()
    try:
        dk = ["t.loai != 'service'"]
        tham: list = []
        if so_ngay:
            dk.append("t.thoi_gian >= date('now', ?)")
            tham.append(f"-{so_ngay} days")
        if tim:
            # Không dấu: khớp nội dung qua cột no_dau; tên nhóm khớp theo chữ gốc.
            dk.append("(t.no_dau LIKE ? OR c.ten LIKE ?)")
            tham += [f"%{tim_kiem.bo_dau(tim)}%", f"%{tim}%"]
        sql = f"""
            SELECT c.chat_id, c.ten AS ten_chat, c.loai AS loai_chat,
                   COUNT(*) AS so_tin, MAX(t.thoi_gian) AS tin_cuoi_luc,
                   (SELECT {_hien_case('tt')} FROM tin tt
                      WHERE tt.chat_id = c.chat_id AND tt.loai != 'service'
                      ORDER BY tt.ts DESC LIMIT 1) AS tin_cuoi
            FROM tin t JOIN chat c ON c.chat_id = t.chat_id
            WHERE {' AND '.join(dk)}
            GROUP BY c.chat_id
            ORDER BY MAX(t.ts) DESC
            LIMIT 300
        """
        return [dict(r) for r in con.execute(sql, tham)]
    finally:
        con.close()


# Nhãn hiển thị cho tin KHÔNG có chữ (ảnh/file/video…) — ta không trích được media
# từ viberdb nên hiện nhãn thay thế để anh vẫn thấy có tin.
def _hien_case(a: str) -> str:
    return f"""CASE
      WHEN TRIM(COALESCE({a}.noi_dung,'')) != '' THEN {a}.noi_dung
      WHEN {a}.loai='photo'    THEN '🖼 [Hình ảnh]'
      WHEN {a}.loai='file'     THEN '📎 [Tệp đính kèm]'
      WHEN {a}.loai='video'    THEN '🎬 [Video]'
      WHEN {a}.loai='sticker'  THEN '😄 [Nhãn dán]'
      WHEN {a}.loai='call'     THEN '📞 [Cuộc gọi]'
      WHEN {a}.loai='location' THEN '📍 [Vị trí]'
      WHEN {a}.loai='contact'  THEN '👤 [Danh thiếp]'
      WHEN {a}.loai='deleted'  THEN '🚫 [Tin đã thu hồi]'
      ELSE '' END"""


def lay_chat_tin(chat_id: int, so_ngay: int | None) -> dict:
    """Mọi tin trong MỘT cuộc trò chuyện, theo thứ tự thời gian (cũ → mới, giống Viber).
    Gồm cả tin anh gửi (gui_di=1)."""
    con = _ket_noi()
    try:
        dk = ["t.chat_id = ?", "t.loai != 'service'"]
        tham: list = [chat_id]
        if so_ngay:
            dk.append("t.thoi_gian >= date('now', ?)")
            tham.append(f"-{so_ngay} days")
        ten = con.execute("SELECT ten, loai FROM chat WHERE chat_id=?", (chat_id,)).fetchone()
        loai_chat = ten["loai"] if ten else ""
        sdt = ""
        if loai_chat == "direct":
            s = con.execute(
                "SELECT sdt FROM tin WHERE chat_id=? AND gui_di=0 AND COALESCE(sdt,'') != '' LIMIT 1",
                (chat_id,)).fetchone()
            sdt = s["sdt"] if s else ""
        sql = f"""
            SELECT t.thoi_gian, t.nguoi_gui, {_hien_case('t')} AS noi_dung, t.gui_di, t.loai
            FROM tin t WHERE {' AND '.join(dk)}
            ORDER BY t.ts ASC LIMIT 2000
        """
        tin = [dict(r) for r in con.execute(sql, tham) if (r["noi_dung"] or "").strip()]
        return {
            "ten_chat": ten["ten"] if ten else "",
            "loai_chat": loai_chat,
            "sdt": sdt,
            "tin": tin,
        }
    finally:
        con.close()


def lay_ngu_canh(token: str, truoc: int = 4, sau: int = 4) -> dict:
    """Vài tin XUNG QUANH tin gốc của một việc (để xem bối cảnh chỗ được nhắc đến).
    Trả về danh sách tin cũ→mới, đánh dấu la_moc=True ở đúng tin gốc."""
    con = _ket_noi()
    try:
        try:
            tk = int(token)
        except (TypeError, ValueError):
            return {"tin": []}
        moc = con.execute("SELECT chat_id, ts FROM tin WHERE token=?", (tk,)).fetchone()
        if not moc:
            return {"tin": []}
        cid, ts = moc["chat_id"], moc["ts"]
        cot = f"thoi_gian, nguoi_gui, {_hien_case('tin')} AS noi_dung, gui_di, token, loai"
        dk = "chat_id=? AND loai != 'service'"
        truoc_rows = con.execute(
            f"SELECT {cot} FROM tin WHERE {dk} AND ts < ? ORDER BY ts DESC LIMIT ?",
            (cid, ts, max(0, truoc))).fetchall()
        sau_rows = con.execute(
            f"SELECT {cot} FROM tin WHERE {dk} AND ts > ? ORDER BY ts ASC LIMIT ?",
            (cid, ts, max(0, sau))).fetchall()
        moc_row = con.execute(f"SELECT {cot} FROM tin WHERE token=?", (tk,)).fetchone()
        rows = list(reversed(truoc_rows)) + ([moc_row] if moc_row else []) + list(sau_rows)
        tin = []
        for r in rows:
            d = dict(r)
            d["token"] = str(d["token"])
            d["la_moc"] = d["token"] == str(tk)
            # Bỏ tin không nhận dạng (nhãn rỗng), trừ tin gốc thì luôn giữ.
            if not (d.get("noi_dung") or "").strip() and not d["la_moc"]:
                continue
            tin.append(d)
        return {"tin": tin}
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

    KHÔNG trả API key nào ra ngoài.
    """
    ch = cn.nap_cau_hinh()
    return {
        "handle": ch.get("handle", ""),
        "handle_hieu_luc": cn.doc_chu_nhan().handle,  # handle thật sự đang dùng (có thể tự dò)
        "ten_goi": ch.get("ten_goi", []),
        "so_ngay": ch.get("so_ngay", cn.SO_NGAY_MAC_DINH),
        "quet_moi_giay": cn.quet_moi_giay(),
        "web_lam_moi_giay": cn.web_lam_moi_giay(),
    }


def mo_viber() -> bool:
    """Đưa app Viber lên trước (để anh Cmd+V tên nhóm đã chép vào ô Tìm).

    Chỉ MỞ app, KHÔNG tự gõ/dán gì vào Viber (tránh lỡ dán nhầm vào khung soạn tin).
    """
    try:
        if sys.platform == "darwin":
            subprocess.run(["open", "-a", "Viber"], check=False, timeout=8)
            return True
        if sys.platform.startswith("win"):
            os.startfile("viber://")  # type: ignore[attr-defined]  # scheme đã đăng ký
            return True
    except Exception:
        return False
    return False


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

    # ---- MCP (cổng CHỈ-ĐỌC cho chatbot AI, cùng cổng dashboard: /mcp) ----
    # Chỉ phục vụ app desktop gọi HTTP trực tiếp tại localhost; KHÔNG đặt CORS mở
    # để tránh trang web ngoài đọc trộm dữ liệu.
    def do_DELETE(self) -> None:
        self.send_response(200 if urlparse(self.path).path == "/mcp" else 404)
        self.end_headers()

    def _mcp(self) -> None:
        import mcp_server  # nội bộ để tránh vòng import lúc nạp module
        n = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(n) or b"{}"
        try:
            goi = json.loads(raw)
        except json.JSONDecodeError:
            self._mcp_tra({"jsonrpc": "2.0", "id": None,
                           "error": {"code": -32700, "message": "Parse error"}})
            return
        nhieu = isinstance(goi, list)
        reqs = goi if nhieu else [goi]
        out = []
        for r in reqs:
            kq, la_tb = mcp_server._xu_ly(r)
            if la_tb:
                continue
            if kq == "__unknown__":
                out.append({"jsonrpc": "2.0", "id": r.get("id"),
                            "error": {"code": -32601, "message": f"method không hỗ trợ: {r.get('method')}"}})
            else:
                out.append({"jsonrpc": "2.0", "id": r.get("id"), "result": kq})
        if not out:  # toàn notification → 202, không thân phản hồi
            self.send_response(202)
            self.end_headers()
            return
        self._mcp_tra(out if nhieu else out[0])

    def _mcp_tra(self, data) -> None:
        raw = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Mcp-Session-Id", self.headers.get("Mcp-Session-Id") or "viber-nhac-viec")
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
        elif u.path == "/mcp":
            # MCP Streamable HTTP dùng POST; GET (luồng SSE) không hỗ trợ → 405.
            self.send_response(405)
            self.send_header("Allow", "POST, DELETE")
            self.end_headers()
        elif u.path == "/api/ai-cau-hinh":
            # Chỉ trả TRẠNG THÁI (nhà cung cấp nào có key, model, đang chọn) — KHÔNG trả key.
            self._json(ai_ngoai.trang_thai())
        elif u.path == "/api/boc-tiendo":
            # Tiến độ bóc việc (cho màn backfill + gác cổng Hỏi AI).
            con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
            try:
                td = boc_ai.doc_tien_do(con)
            finally:
                con.close()
            active = ai_ngoai.doc_cau_hinh().get("active", "")
            td["active"] = active
            td["co_key"] = bool(active and ai_ngoai.doc_key(active))
            self._json(td)
        elif u.path == "/api/mcp-config":
            venv = THU_MUC / ".venv" / "bin" / "python"
            python = str(venv) if venv.exists() else sys.executable
            script = str(THU_MUC / "mcp_server.py")
            self._json({
                "python": python,
                "script": script,
                "stdio": {"mcpServers": {"viber-nhac-viec":
                          {"command": python, "args": [script]}}},
            })
        elif u.path == "/api/viec":
            q = parse_qs(u.query)
            so_ngay = int(q.get("ngay", ["0"])[0]) or None
            do_khan = q.get("khan", [""])[0] or None
            gom_xong = q.get("xong", ["0"])[0] == "1"
            self._json({"viec": lay_viec(so_ngay, do_khan, gom_xong), "dem": dem(so_ngay)})
        elif u.path == "/api/mention":
            q = parse_qs(u.query)
            so_ngay = int(q.get("ngay", ["0"])[0]) or None
            gom_xong = q.get("xong", ["0"])[0] == "1"
            self._json({"viec": lay_mention(so_ngay, gom_xong)})
        elif u.path == "/api/nhom-khop":
            q = parse_qs(u.query)
            con = _ket_noi()
            try:
                tim_kiem.dam_bao(con)
                self._json({"nhom": tim_kiem.nhom_khop(
                    con, q.get("q", [""])[0].strip(),
                    int(q.get("ngay", ["0"])[0]) or None,
                    nguoi=q.get("nguoi", [""])[0].strip(),
                    loai=q.get("loai", [""])[0].strip(),
                    tu_ngay=q.get("tu", [""])[0].strip(),
                    den_ngay=q.get("den", [""])[0].strip())})
            finally:
                con.close()
        elif u.path == "/api/cac-chat":
            q = parse_qs(u.query)
            so_ngay = int(q.get("ngay", ["0"])[0]) or None
            tim = q.get("tim", [""])[0].strip()
            self._json({"chat": lay_cac_chat(so_ngay, tim)})
        elif u.path == "/api/chat-tin":
            q = parse_qs(u.query)
            chat_id = int(q.get("chat", ["0"])[0])
            so_ngay = int(q.get("ngay", ["0"])[0]) or None
            self._json(lay_chat_tin(chat_id, so_ngay))
        elif u.path == "/api/ngu-canh":
            q = parse_qs(u.query)
            token = q.get("token", [""])[0]
            truoc = int(q.get("truoc", ["4"])[0])
            sau = int(q.get("sau", ["4"])[0])
            self._json(lay_ngu_canh(token, truoc, sau))
        elif u.path == "/api/tim-tin":
            q = parse_qs(u.query)
            tu_khoa = q.get("q", [""])[0].strip()
            so_ngay = int(q.get("ngay", ["0"])[0]) or None
            nguoi = q.get("nguoi", [""])[0].strip()
            loai = q.get("loai", [""])[0].strip()
            tu_ngay = q.get("tu", [""])[0].strip()
            den_ngay = q.get("den", [""])[0].strip()
            con = _ket_noi()
            try:
                tim_kiem.dam_bao(con)
                self._json({"tin": tim_kiem.tim(
                    con, tu_khoa, so_ngay, nguoi=nguoi, loai=loai,
                    tu_ngay=tu_ngay, den_ngay=den_ngay)})
            finally:
                con.close()
        elif u.path == "/api/hoi":
            # Hỏi AI trên TOÀN BỘ kho Viber (dùng API key người dùng đã cấu hình).
            q = parse_qs(u.query)
            cau_hoi = q.get("q", [""])[0].strip()
            so_ngay = int(q.get("ngay", ["0"])[0]) or None
            self._json(hoi_ai.hoi(cau_hoi, so_ngay))
        elif u.path == "/api/hoi-chu-de":
            # Hỏi AI chỉ trong các nhóm thuộc MỘT gom nhóm Viber.
            q = parse_qs(u.query)
            cau_hoi = q.get("q", [""])[0].strip()
            so_ngay = int(q.get("ngay", ["0"])[0]) or None
            try:
                du_an_id = int(q.get("id", ["0"])[0])
            except ValueError:
                du_an_id = 0
            cids = du_an.chat_ids(du_an_id) if du_an_id else []
            if not cids:
                self._json({"tra_loi": "Gom nhóm Viber này chưa gắn nhóm nào — hãy gắn nhóm rồi hỏi lại.",
                            "so_tin": 0, "tu_khoa": []})
            else:
                self._json(hoi_ai.hoi(cau_hoi, so_ngay, chat_ids=cids))
        elif u.path == "/api/hoi-cuoc":
            # Danh sách cuộc trò chuyện Hỏi AI (mới nhất lên đầu).
            self._json({"ds": tro_chuyen.ds_cuoc()})
        elif u.path == "/api/hoi-cuoc-mot":
            q = parse_qs(u.query)
            try:
                cid = int(q.get("id", ["0"])[0])
            except ValueError:
                cid = 0
            self._json(tro_chuyen.lay_cuoc(cid) or {"loi": "Không tìm thấy cuộc trò chuyện"})
        elif u.path == "/api/bao-cao":
            ky = parse_qs(u.query).get("ky", [""])[0].strip() or None
            self._json(bao_cao.tong_hop(ky))
        elif u.path == "/api/bao-cao/tom-tat":
            ky = parse_qs(u.query).get("ky", [""])[0].strip() or None
            self._json(bao_cao.tom_tat_ai(ky))
        elif u.path == "/api/mau-thuan-ai":
            self._json(mau_thuan.ra_soat_ai())
        elif u.path == "/api/du-an":
            self._json({"du_an": du_an.lay_ds()})
        elif u.path == "/api/du-an/chi-tiet":
            q = parse_qs(u.query)
            self._json(du_an.chi_tiet(int(q.get("id", ["0"])[0])))
        elif u.path == "/api/du-an/nhom-chua-gan":
            q = parse_qs(u.query)
            self._json({"nhom": du_an.nhom_chua_gan(q.get("tim", [""])[0].strip())})
        elif u.path == "/api/du-an/goi-y-nhom":
            q = parse_qs(u.query)
            self._json({"nhom": du_an.goi_y_nhom(int(q.get("id", ["0"])[0]))})
        elif u.path == "/api/du-an/nhan-dinh":
            q = parse_qs(u.query)
            self._json(du_an.nhan_dinh(int(q.get("id", ["0"])[0])))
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
        if path == "/mcp":
            self._mcp()
            return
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
            elif path == "/api/du-an/tao":
                body = self._doc_body()
                idx = du_an.tao(str(body.get("ten", "")), str(body.get("mo_ta", "")))
                self._json({"ok": True, "id": idx})
            elif path == "/api/du-an/sua":
                body = self._doc_body()
                du_an.sua(int(body["id"]), str(body.get("ten", "")), str(body.get("mo_ta", "")))
                self._json({"ok": True})
            elif path == "/api/du-an/xoa":
                body = self._doc_body()
                self._json({"ok": du_an.xoa(int(body["id"]))})
            elif path == "/api/du-an/gan-nhom":
                body = self._doc_body()
                da = body.get("du_an_id")
                du_an.gan_nhom(int(body["chat_id"]), int(da) if da not in (None, "") else None)
                self._json({"ok": True})
            elif path == "/api/du-an/gan-nhieu":
                body = self._doc_body()
                so = du_an.gan_nhieu(int(body["du_an_id"]), [int(x) for x in body.get("chat_ids", [])])
                self._json({"ok": True, "so": so})
            elif path == "/api/ai-key":
                # Lưu API key vào Keychain (tại máy người dùng). Không echo lại key.
                body = self._doc_body()
                provider = str(body.get("provider", "")).strip()
                key = str(body.get("key", ""))
                if key.strip():
                    ai_ngoai.luu_key(provider, key)
                # CHỈ đặt "đang dùng" khi nhà cung cấp ĐÃ có key (vừa dán, hoặc đã lưu trước đó).
                if ai_ngoai.doc_key(provider):
                    ai_ngoai.dat_active(provider, str(body.get("model", "")))
                    self._json({"ok": True})
                else:
                    self._json({"ok": False,
                                "loi": "Chưa có key — hãy dán API key vào ô rồi bấm Lưu & dùng."})
            elif path == "/api/ai-xoa-key":
                body = self._doc_body()
                ai_ngoai.xoa_key(str(body.get("provider", "")).strip())
                self._json({"ok": True})
            elif path == "/api/boc-batdau":
                # Bắt đầu bóc việc (backfill lần đầu) trong THREAD; engine cố định DeepSeek
                # (rẻ nhất) nếu có key, không thì dùng nền đang active.
                body = self._doc_body()
                pham_vi = str(body.get("pham_vi", "90ngay")).strip() or "90ngay"
                engine = "deepseek" if ai_ngoai.doc_key("deepseek") else ai_ngoai.doc_cau_hinh().get("active", "")
                if not engine or not ai_ngoai.doc_key(engine):
                    self._json({"ok": False, "loi": "Chưa kết nối AI. Vào Kết nối AI, chọn nền và dán key."})
                else:
                    con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
                    try:
                        dang = boc_ai.doc_tien_do(con).get("dang_chay")
                    finally:
                        con.close()
                    if dang:
                        self._json({"ok": False, "dang_chay": True})
                    else:
                        threading.Thread(target=boc_ai.bat_dau_backfill,
                                         args=(engine, pham_vi), daemon=True).start()
                        self._json({"ok": True, "dang_chay": True})
            elif path == "/api/ai-thu":
                body = self._doc_body()
                self._json(ai_ngoai.thu(str(body.get("provider", "")).strip(),
                                        str(body.get("model", ""))))
            elif path == "/api/hoi-chat":
                # Chat nhiều lượt như ChatGPT. Body {cuoc_id?, q, ngay}. Thiếu cuoc_id → tạo cuộc mới.
                body = self._doc_body()
                cau_hoi = str(body.get("q", "")).strip()
                try:
                    so_ngay = int(body.get("ngay", 0)) or None
                except (ValueError, TypeError):
                    so_ngay = None
                cuoc_id = body.get("cuoc_id") or 0
                try:
                    cuoc_id = int(cuoc_id)
                except (ValueError, TypeError):
                    cuoc_id = 0
                if not cuoc_id or not tro_chuyen.lay_cuoc(cuoc_id):
                    cuoc_id = tro_chuyen.tao_cuoc()
                kq = hoi_ai.hoi_chat(cuoc_id, cau_hoi, so_ngay)
                kq["cuoc_id"] = cuoc_id
                self._json(kq)
            elif path == "/api/hoi-cuoc-xoa":
                body = self._doc_body()
                try:
                    tro_chuyen.xoa_cuoc(int(body.get("id", 0)))
                except (ValueError, TypeError):
                    pass
                self._json({"ok": True})
            elif path == "/api/hoi-cuoc-doi-ten":
                body = self._doc_body()
                try:
                    tro_chuyen.doi_ten(int(body.get("id", 0)), str(body.get("tieu_de", "")))
                    self._json({"ok": True})
                except (ValueError, TypeError):
                    self._json({"ok": False})
            elif path == "/api/mo-viber":
                self._json({"ok": mo_viber()})
            elif path == "/api/cap-nhat":
                kq = cap_nhat.cap_nhat()
                self._json(kq, 200 if kq.get("ok") else 400)
            else:
                self._json({"loi": "không tìm thấy"}, 404)
        except Exception as loi:  # gồm cả lỗi gọi AI (Ollama tắt…) → báo gọn, không sập luồng
            self._json({"ok": False, "loi": f"{type(loi).__name__}: {loi}"}, 400)


def _quet_nen() -> None:
    """Luồng nền: định kỳ nạp tin Viber mới (tăng dần) để bảng luôn cập nhật.

    Thay cho tiến trình theo_doi cũ — giờ server tự lo, app chạy một mình là đủ."""
    while True:
        try:
            time.sleep(max(15, cn.quet_moi_giay()))
            subprocess.run([sys.executable, str(THU_MUC / "nap.py")], cwd=str(THU_MUC),
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300)
        except Exception:                          # noqa: BLE001 — không để luồng nền làm sập server
            pass


def main() -> None:
    # Dựng chỉ mục tìm kiếm toàn văn (một lần) khi khởi động.
    try:
        con = _ket_noi()
        tim_kiem.dam_bao(con)
        con.close()
    except Exception as loi:  # không chặn server nếu FTS lỗi
        print(f"(cảnh báo) không dựng được FTS: {loi}")
    threading.Thread(target=_quet_nen, daemon=True).start()   # nạp tin mới định kỳ
    srv = ThreadingHTTPServer((HOST, CONG), Handler)
    print(f"Dashboard việc Viber: http://{HOST}:{CONG}  (Ctrl+C để dừng)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.shutdown()


if __name__ == "__main__":
    main()
