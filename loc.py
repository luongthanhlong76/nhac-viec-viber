"""Lọc phễu: từ các tin NHẬN ĐƯỢC gần đây → chấm điểm → bảng `ung_vien`.

Chạy hoàn toàn local, không mạng, không tốn tiền. Mục tiêu: cắt hàng chục nghìn
tin xuống còn vài trăm „ứng viên việc" để bước AI sau chỉ xử lý phần tinh.

    python3 loc.py            # 120 ngày gần đây (mặc định)
    python3 loc.py --ngay 60  # 60 ngày gần đây
"""
from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

import chu_nhan as cn
from tin_hieu import cham_diem

THU_MUC = Path(__file__).resolve().parent
DB = THU_MUC / "db.sqlite"

SO_NGAY_MAC_DINH = cn.SO_NGAY_MAC_DINH
MOT_NGAY_MS = 86_400_000


def _tao_bang(con: sqlite3.Connection) -> None:
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS ung_vien(
            token     INTEGER PRIMARY KEY,
            chat_id   INTEGER,
            ten_chat  TEXT,
            loai_chat TEXT,
            ts        INTEGER,
            thoi_gian TEXT,
            nguoi_gui TEXT,
            noi_dung  TEXT,
            diem      INTEGER,
            ly_do     TEXT
        )
        """
    )
    con.execute("CREATE INDEX IF NOT EXISTS idx_uv_diem ON ung_vien(diem DESC)")


def _moc_thoi_gian(con: sqlite3.Connection, so_ngay: int) -> int:
    (cuoi,) = con.execute("SELECT MAX(ts) FROM tin").fetchone()
    return int(cuoi) - so_ngay * MOT_NGAY_MS


def loc(so_ngay: int = SO_NGAY_MAC_DINH) -> int:
    """Quét tin gần đây, chấm điểm, ghi ứng viên. Trả về số ứng viên."""
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    try:
        _tao_bang(con)
        con.execute("DELETE FROM ung_vien")
        moc = _moc_thoi_gian(con, so_ngay)

        chu = cn.doc_chu_nhan()  # danh tính chủ máy (tổng quát, tự dò handle)

        # Tập token tin do chủ máy gửi → để biết tin nào trả lời mình.
        token_cua_minh = {
            r[0] for r in con.execute(
                "SELECT token FROM tin WHERE gui_di = 1 AND ts >= ?", (moc,)
            )
        }

        hang = con.execute(
            """
            SELECT t.token, t.chat_id, t.ts, t.thoi_gian, t.gui_di,
                   t.nguoi_gui, t.noi_dung, t.tra_loi_cho,
                   c.ten AS ten_chat, c.loai AS loai_chat
            FROM tin t
            LEFT JOIN chat c ON c.chat_id = t.chat_id
            WHERE t.gui_di = 0 AND t.ts >= ? AND t.loai = 'text'
            """,
            (moc,),
        )

        ghi: list[tuple] = []
        for r in hang:
            kq = cham_diem(
                r["noi_dung"],
                gui_di=bool(r["gui_di"]),
                tra_loi_minh=r["tra_loi_cho"] in token_cua_minh,
                chu_nhan=chu,
                chat_rieng=(r["loai_chat"] == "direct"),
            )
            if kq.la_ung_vien:
                ghi.append(
                    (
                        r["token"], r["chat_id"], r["ten_chat"], r["loai_chat"],
                        r["ts"], r["thoi_gian"], r["nguoi_gui"], r["noi_dung"],
                        kq.diem, " | ".join(kq.ly_do),
                    )
                )

        con.executemany(
            "INSERT OR REPLACE INTO ung_vien VALUES (?,?,?,?,?,?,?,?,?,?)", ghi
        )
        con.commit()
        return len(ghi)
    finally:
        con.close()


def tom_tat(gioi_han: int = 15) -> None:
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    try:
        (tong,) = con.execute("SELECT COUNT(*) FROM ung_vien").fetchone()
        print(f"\n== {tong} ứng viên việc ==\n")
        for r in con.execute(
            "SELECT * FROM ung_vien ORDER BY diem DESC, ts DESC LIMIT ?",
            (gioi_han,),
        ):
            noi = (r["noi_dung"] or "").replace("\n", " ")
            if len(noi) > 90:
                noi = noi[:90] + "…"
            print(f"[{r['diem']}] {r['thoi_gian']} · {r['ten_chat']}")
            print(f"     {r['nguoi_gui']}: {noi}")
            print(f"     ↳ {r['ly_do']}\n")
    finally:
        con.close()


def main() -> None:
    p = argparse.ArgumentParser(description="Lọc ứng viên việc từ Viber")
    p.add_argument("--ngay", type=int, default=SO_NGAY_MAC_DINH)
    p.add_argument("--xem", type=int, default=15, help="số ứng viên in ra")
    a = p.parse_args()
    n = loc(a.ngay)
    print(f"Đã lọc {a.ngay} ngày gần đây → {n} ứng viên.")
    tom_tat(a.xem)


if __name__ == "__main__":
    main()
