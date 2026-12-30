"""Phần 4b — Nhắc việc qua Telegram (dùng chung bot camera).

Đọc token+chat_id từ Keychain macOS (service 'camera-canh-nha-telegram', giống
recorder) — KHÔNG in mã bot ra đâu cả. Gửi CHỈ chữ.

Hai chế độ:
    .venv/bin/python nhac_telegram.py khan   # báo ngay việc KHẨN mới (chưa báo)
    .venv/bin/python nhac_telegram.py sang    # tóm tắt sáng: khẩn + có hạn, đang mở

Bảng `da_bao` ghi token đã gửi để không báo trùng.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

THU_MUC = Path(__file__).resolve().parent
DB = THU_MUC / "db.sqlite"

DICH_VU_KEYCHAIN = "camera-canh-nha-telegram"
API = "https://api.telegram.org/bot{ma}/{lenh}"
SO_NGAY_GAN = 14


def _doc_keychain(tai_khoan: str) -> str | None:
    """Đọc một mục Keychain macOS. Giá trị chỉ dùng tại chỗ, không in ra.

    Chỉ có trên macOS; HĐH khác (Windows) → None (coi như chưa cài Telegram), không crash."""
    if sys.platform != "darwin":
        return None
    try:
        ra = subprocess.run(
            ["/usr/bin/security", "find-generic-password",
             "-s", DICH_VU_KEYCHAIN, "-a", tai_khoan, "-w"],
            capture_output=True, text=True, timeout=10,
        )
    except (FileNotFoundError, OSError):
        return None
    return (ra.stdout.strip() or None) if ra.returncode == 0 else None


def _gui(noi_dung: str) -> bool:
    """Gửi một tin chữ. Lỗi/chưa cài → False, KHÔNG lộ mã bot."""
    ma, chat = _doc_keychain("bot"), _doc_keychain("chat")
    if not (ma and chat):
        print("Chưa cài Telegram (thiếu bot/chat trong Keychain).")
        return False
    than = urllib.parse.urlencode(
        {"chat_id": chat, "text": noi_dung, "disable_web_page_preview": "true"}
    ).encode()
    try:
        with urllib.request.urlopen(API.format(ma=ma, lenh="sendMessage"), data=than, timeout=10) as r:
            return bool(json.loads(r.read()).get("ok"))
    except urllib.error.HTTPError as loi:
        print(f"Telegram trả lỗi {loi.code}")
        return False
    except (urllib.error.URLError, TimeoutError, OSError) as loi:
        print(f"Không kết nối được Telegram ({type(loi).__name__})")
        return False


def _ket_noi() -> sqlite3.Connection:
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("CREATE TABLE IF NOT EXISTS da_bao(token INTEGER PRIMARY KEY)")
    con.execute(
        """CREATE TABLE IF NOT EXISTS trang_thai_viec(
               token INTEGER PRIMARY KEY, trang_thai TEXT NOT NULL DEFAULT 'mo',
               cap_nhat TEXT DEFAULT (datetime('now','localtime')))"""
    )
    con.commit()
    return con


def _dang_mo(con: sqlite3.Connection, them: str = "") -> str:
    """Mệnh đề lọc việc đang mở, gần đây."""
    return f"""
        FROM viec v LEFT JOIN trang_thai_viec t ON t.token = v.token
        WHERE COALESCE(t.trang_thai,'mo') = 'mo'
          AND v.thoi_gian >= date('now', '-{SO_NGAY_GAN} days')
          {them}
    """


def _dong(r: sqlite3.Row) -> str:
    han = f" — hạn {r['han']}" if r["han"] else ""
    return f"• {r['viec']}{han}\n   ↳ {r['nguoi_nho']} · {r['ten_chat']}"


def _dong_dau(r: sqlite3.Row) -> str:
    """Như _dong nhưng đánh dấu 🔴 nếu khẩn."""
    dau = "🔴 " if r["do_khan"] == "cao" else "• "
    han = f" — hạn {r['han']}" if r["han"] else ""
    return f"{dau}{r['viec']}{han}\n   ↳ {r['nguoi_nho']} · {r['ten_chat']}"


def che_do_moi(gioi_han: int = 15) -> int:
    """Báo MỌI việc mới (đang mở, gần đây, CHƯA từng báo) — không chỉ khẩn."""
    con = _ket_noi()
    try:
        rows = con.execute(
            "SELECT v.token, v.viec, v.han, v.nguoi_nho, v.ten_chat, v.do_khan "
            + _dang_mo(con, "AND v.token NOT IN (SELECT token FROM da_bao)")
            + " ORDER BY (v.do_khan='cao') DESC, v.thoi_gian DESC"
        ).fetchall()
        if not rows:
            return 0
        n = len(rows)
        dau = f"📨 {n} việc mới từ Viber:" if n > 1 else "📨 Việc mới từ Viber:"
        than = "\n\n".join(_dong_dau(r) for r in rows[:gioi_han])
        if n > gioi_han:
            than += f"\n\n…và {n - gioi_han} việc nữa — xem dashboard 127.0.0.1:8787"
        if not _gui(dau + "\n\n" + than):
            return 0
        # Đánh dấu TẤT CẢ (kể cả phần không liệt kê) để lần sau không báo lại.
        con.executemany("INSERT OR IGNORE INTO da_bao(token) VALUES (?)",
                        [(r["token"],) for r in rows])
        con.commit()
        return n
    finally:
        con.close()


def che_do_khan() -> int:
    """Báo ngay việc độ khẩn 'cao', đang mở, gần đây, CHƯA từng báo."""
    con = _ket_noi()
    try:
        rows = con.execute(
            "SELECT v.token, v.viec, v.han, v.nguoi_nho, v.ten_chat "
            + _dang_mo(con, "AND v.do_khan='cao' AND v.token NOT IN (SELECT token FROM da_bao)")
            + " ORDER BY v.thoi_gian DESC"
        ).fetchall()
        if not rows:
            return 0
        tin = "🔴 Việc KHẨN mới từ Viber:\n\n" + "\n\n".join(_dong(r) for r in rows)
        if not _gui(tin):
            return 0
        con.executemany("INSERT OR IGNORE INTO da_bao(token) VALUES (?)",
                        [(r["token"],) for r in rows])
        con.commit()
        return len(rows)
    finally:
        con.close()


def che_do_sang() -> int:
    """Tóm tắt sáng: đếm tổng + liệt kê việc khẩn và việc có hạn, đang mở."""
    con = _ket_noi()
    try:
        (tong,) = con.execute("SELECT COUNT(*) " + _dang_mo(con)).fetchone()
        if not tong:
            return 0
        khan = con.execute(
            "SELECT v.viec, v.han, v.nguoi_nho, v.ten_chat "
            + _dang_mo(con, "AND v.do_khan='cao'") + " ORDER BY v.thoi_gian DESC"
        ).fetchall()
        han = con.execute(
            "SELECT v.viec, v.han, v.nguoi_nho, v.ten_chat "
            + _dang_mo(con, "AND v.do_khan!='cao' AND v.han!=''") + " ORDER BY v.thoi_gian DESC"
        ).fetchall()
        phan = [f"☀️ Tóm tắt việc Viber ({tong} việc đang mở, {SO_NGAY_GAN} ngày qua):"]
        if khan:
            phan.append("\n🔴 Khẩn:\n" + "\n\n".join(_dong(r) for r in khan))
        if han:
            phan.append("\n⏰ Có hạn:\n" + "\n\n".join(_dong(r) for r in han))
        phan.append("\n👉 Xem đầy đủ ở dashboard (bang.py).")
        return len(khan) + len(han) if _gui("\n".join(phan)) else 0
    finally:
        con.close()


def main() -> None:
    p = argparse.ArgumentParser(description="Nhắc việc Viber qua Telegram")
    p.add_argument("che_do", choices=["khan", "moi", "sang"])
    a = p.parse_args()
    if a.che_do == "khan":
        n = che_do_khan()
        print(f"Đã báo {n} việc khẩn mới." if n else "Không có việc khẩn mới.")
    elif a.che_do == "moi":
        n = che_do_moi()
        print(f"Đã báo {n} việc mới." if n else "Không có việc mới.")
    else:
        n = che_do_sang()
        print(f"Đã gửi tóm tắt ({n} việc nổi bật)." if n else "Không có việc nào để tóm tắt.")


if __name__ == "__main__":
    main()
