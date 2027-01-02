"""Nạp tin nhắn Viber vào DB SQLite riêng (chạy tăng dần theo con trỏ).

- Lần đầu: nạp toàn bộ lịch sử (từ con trỏ 0.0.0).
- Lần sau: chỉ nạp tin MỚI kể từ con trỏ đã lưu → nhanh, không trùng.

Chạy:  python3 nap.py
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import tim_kiem
from chung import chay_json

DB = Path(__file__).resolve().parent / "db.sqlite"
CON_TRO_DAU = "0.0.0"
LO = 20000  # số event mỗi lượt gọi viberdb

SCHEMA = """
CREATE TABLE IF NOT EXISTS chat(
  chat_id  INTEGER PRIMARY KEY,
  ten      TEXT,
  loai     TEXT,            -- direct / group
  so_nguoi INTEGER,
  so_tin   INTEGER,
  dau_ts   TEXT,
  cuoi_ts  TEXT
);
CREATE TABLE IF NOT EXISTS tin(
  token        INTEGER PRIMARY KEY,
  chat_id      INTEGER,
  ts           INTEGER,
  thoi_gian    TEXT,
  gui_di       INTEGER,     -- 1 = anh gửi, 0 = người khác gửi
  nguoi_gui    TEXT,
  nguoi_gui_id INTEGER,
  sdt          TEXT,
  loai         TEXT,
  noi_dung     TEXT,
  tra_loi_cho  INTEGER,
  tra_loi_text TEXT,
  ten_file     TEXT,
  da_sua       INTEGER,
  chuyen_tiep  INTEGER,
  con_tro      TEXT
);
CREATE INDEX IF NOT EXISTS idx_tin_chat ON tin(chat_id);
CREATE INDEX IF NOT EXISTS idx_tin_ts   ON tin(ts);
CREATE TABLE IF NOT EXISTS trang_thai(khoa TEXT PRIMARY KEY, gia_tri TEXT);
"""


def mo_db() -> sqlite3.Connection:
    con = sqlite3.connect(DB)
    con.executescript(SCHEMA)
    return con


def lay_con_tro(con: sqlite3.Connection) -> str:
    hang = con.execute("SELECT gia_tri FROM trang_thai WHERE khoa='con_tro'").fetchone()
    return hang[0] if hang else CON_TRO_DAU


def luu_con_tro(con: sqlite3.Connection, ct: str) -> None:
    con.execute(
        "INSERT INTO trang_thai(khoa,gia_tri) VALUES('con_tro',?) "
        "ON CONFLICT(khoa) DO UPDATE SET gia_tri=excluded.gia_tri",
        (ct,),
    )


def nap_danh_sach_chat(con: sqlite3.Connection) -> int:
    """Cập nhật bảng chat (nhóm/chat riêng, số tin, mốc thời gian)."""
    n = 0
    for c in chay_json(["chats"]):
        con.execute(
            "INSERT INTO chat(chat_id,ten,loai,so_nguoi,so_tin,dau_ts,cuoi_ts) "
            "VALUES(?,?,?,?,?,?,?) ON CONFLICT(chat_id) DO UPDATE SET "
            "ten=excluded.ten, loai=excluded.loai, so_nguoi=excluded.so_nguoi, "
            "so_tin=excluded.so_tin, dau_ts=excluded.dau_ts, cuoi_ts=excluded.cuoi_ts",
            (c.get("id"), c.get("name"), c.get("kind"), c.get("members"),
             c.get("messages"), c.get("first"), c.get("last")),
        )
        n += 1
    con.commit()
    return n


def _chen_tin(con: sqlite3.Connection, e: dict) -> None:
    # Bản không dấu để tìm kiếm (gõ 'hop dong' khớp 'Hợp Đồng').
    no_dau = tim_kiem.bo_dau((e.get("text") or "") + " " + (e.get("sender") or ""))
    con.execute(
        "INSERT OR IGNORE INTO tin(token,chat_id,ts,thoi_gian,gui_di,nguoi_gui,"
        "nguoi_gui_id,sdt,loai,noi_dung,tra_loi_cho,tra_loi_text,ten_file,da_sua,"
        "chuyen_tiep,con_tro,no_dau) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (e.get("token"), e.get("chat_id"), e.get("ts"), e.get("time"),
         1 if e.get("outgoing") else 0, e.get("sender"), e.get("sender_id"),
         e.get("sender_phone"), e.get("type"), e.get("text"), e.get("reply_to"),
         e.get("reply_text"), e.get("file_name"),
         1 if e.get("edited") else 0, 1 if e.get("forwarded") else 0,
         e.get("cursor"), no_dau),
    )


def nap_tin(con: sqlite3.Connection) -> int:
    """Nạp tin mới theo từng lượt; dừng khi không còn event message nào."""
    tong = 0
    while True:
        ct = lay_con_tro(con)
        so_tin_luot = 0
        ct_moi = ct
        for e in chay_json(["events", "--after", ct, "--limit", str(LO)]):
            loai = e.get("event")
            if loai == "cursor":
                ct_moi = e.get("cursor", ct_moi)
            elif loai == "message":
                _chen_tin(con, e)
                so_tin_luot += 1
                if e.get("cursor"):
                    ct_moi = e["cursor"]
        if ct_moi != ct:
            luu_con_tro(con, ct_moi)
        con.commit()
        tong += so_tin_luot
        print(f"  …nạp {so_tin_luot} tin (tổng {tong}), con trỏ {ct_moi}")
        if so_tin_luot == 0 or ct_moi == ct:
            break
    return tong


def main() -> int:
    con = mo_db()
    # Đảm bảo cột no_dau + chỉ mục tìm kiếm có trước khi chèn tin (tin mới có sẵn bản không dấu).
    tim_kiem.dam_bao(con)
    print("1) Cập nhật danh sách chat…")
    sc = nap_danh_sach_chat(con)
    print(f"   {sc} chat.")
    print("2) Nạp tin nhắn (tăng dần)…")
    st = nap_tin(con)
    tong_tin = con.execute("SELECT COUNT(*) FROM tin").fetchone()[0]
    print(f"\nXONG. Nạp thêm {st} tin lần này. Tổng trong DB: {tong_tin} tin / {sc} chat.")
    print(f"DB: {DB}")
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
