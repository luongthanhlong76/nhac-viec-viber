"""Lưu các cuộc trò chuyện Hỏi AI (giống ChatGPT): tạo mới, chọn cuộc cũ, chat tiếp.

Dùng file SQLite RIÊNG (tro_chuyen.sqlite) — tách khỏi dữ liệu Viber (db.sqlite).
"""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

DB = Path(__file__).resolve().parent / "tro_chuyen.sqlite"

MAC_DINH = "Cuộc trò chuyện mới"


def _con() -> sqlite3.Connection:
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def dam_bao() -> None:
    con = _con()
    try:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS cuoc (
            id      INTEGER PRIMARY KEY AUTOINCREMENT,
            tieu_de TEXT NOT NULL DEFAULT 'Cuộc trò chuyện mới',
            tao_luc TEXT NOT NULL,
            sua_luc TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS tin_nhan (
            id       INTEGER PRIMARY KEY AUTOINCREMENT,
            cuoc_id  INTEGER NOT NULL,
            vai      TEXT NOT NULL,
            noi_dung TEXT NOT NULL,
            luc      TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_tn_cuoc ON tin_nhan(cuoc_id);
        """)
        con.commit()
    finally:
        con.close()


def tao_cuoc(tieu_de: str = MAC_DINH) -> int:
    dam_bao()
    con = _con()
    try:
        t = _now()
        cur = con.execute("INSERT INTO cuoc(tieu_de, tao_luc, sua_luc) VALUES(?,?,?)",
                          [tieu_de.strip()[:80] or MAC_DINH, t, t])
        con.commit()
        return int(cur.lastrowid)
    finally:
        con.close()


def ds_cuoc() -> list[dict]:
    """Danh sách cuộc trò chuyện, mới sửa gần nhất lên đầu."""
    dam_bao()
    con = _con()
    try:
        rows = con.execute("""
            SELECT c.id, c.tieu_de, c.sua_luc,
                   (SELECT COUNT(*) FROM tin_nhan t WHERE t.cuoc_id = c.id) AS so_tin
            FROM cuoc c ORDER BY c.sua_luc DESC, c.id DESC""").fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


def lay_cuoc(cuoc_id: int) -> dict | None:
    dam_bao()
    con = _con()
    try:
        c = con.execute("SELECT id, tieu_de FROM cuoc WHERE id=?", [cuoc_id]).fetchone()
        if not c:
            return None
        tn = con.execute(
            "SELECT vai, noi_dung, luc FROM tin_nhan WHERE cuoc_id=? ORDER BY id",
            [cuoc_id]).fetchall()
        return {"id": c["id"], "tieu_de": c["tieu_de"], "tin_nhan": [dict(r) for r in tn]}
    finally:
        con.close()


def lich_su(cuoc_id: int) -> list[dict]:
    """[{'vai','noi_dung'}] để đưa vào AI nhiều lượt."""
    c = lay_cuoc(cuoc_id)
    if not c:
        return []
    return [{"vai": t["vai"], "noi_dung": t["noi_dung"]} for t in c["tin_nhan"]]


def them_tin(cuoc_id: int, vai: str, noi_dung: str) -> None:
    con = _con()
    try:
        con.execute("INSERT INTO tin_nhan(cuoc_id, vai, noi_dung, luc) VALUES(?,?,?,?)",
                    [cuoc_id, vai, noi_dung, _now()])
        con.execute("UPDATE cuoc SET sua_luc=? WHERE id=?", [_now(), cuoc_id])
        con.commit()
    finally:
        con.close()


def doi_ten(cuoc_id: int, tieu_de: str) -> None:
    con = _con()
    try:
        con.execute("UPDATE cuoc SET tieu_de=? WHERE id=?",
                    [(tieu_de or "").strip()[:80] or MAC_DINH, cuoc_id])
        con.commit()
    finally:
        con.close()


def xoa_cuoc(cuoc_id: int) -> None:
    con = _con()
    try:
        con.execute("DELETE FROM tin_nhan WHERE cuoc_id=?", [cuoc_id])
        con.execute("DELETE FROM cuoc WHERE id=?", [cuoc_id])
        con.commit()
    finally:
        con.close()
