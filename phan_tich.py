"""Phần 3 — AI bóc việc từ các ứng viên đã lọc.

Gộp nhiều tin/lần gọi, yêu cầu JSON, lưu kết quả vào bảng `viec`.
Hai backend dùng chung một hợp đồng JSON:
  - claude  : Claude API (Opus 5.5) — cần ANTHROPIC_API_KEY. Chất lượng cao, tốn phí.
  - ollama  : LLM chạy TẠI MÁY (Qwen2.5 qua Ollama) — miễn phí, dữ liệu không rời máy.

    .venv/bin/python phan_tich.py                       # mặc định claude, điểm >=6
    .venv/bin/python phan_tich.py --backend ollama      # chạy local miễn phí (khuyến nghị)
    .venv/bin/python phan_tich.py --backend ollama --model qwen2.5:7b
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import urllib.error
import urllib.request
from collections import defaultdict
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import chu_nhan  # noqa: E402

THU_MUC = Path(__file__).resolve().parent
DB = THU_MUC / "db.sqlite"

MODEL_CLAUDE = "claude-opus-5-5"
MODEL_OLLAMA = "qwen2.5:14b"
OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
CO_MOT_LAN = 20  # số tin mỗi lần gọi
# Cửa sổ gộp tin chat 1-1 lấy từ cấu hình (chu_nhan.gom_phut), chỉnh được trên web.

GoiAI = Callable[[list], list[dict]]

def _he_thong() -> str:
    """Prompt hệ thống — chèn mô tả CHỦ MÁY (tổng quát, không gắn cứng tên)."""
    chu = chu_nhan.mo_ta_chu()
    return (
        f"Bạn là trợ lý bóc 'việc cần làm' từ tin nhắn Viber mà người dùng ({chu}) "
        "NHẬN được trong công việc. Mỗi tin có thể là một việc ai đó "
        f"nhờ/giao cho {chu}, hoặc chỉ là trò chuyện/thông báo không phải việc.\n"
        "Với MỖI tin, trả về một object:\n"
        "  idx: số thứ tự tin (giữ nguyên)\n"
        f"  la_viec: true nếu là việc cần {chu} làm/xử lý/phản hồi, false nếu không\n"
        "  viec: mô tả ngắn gọn việc cần làm (tiếng Việt, <=140 ký tự). '' nếu la_viec=false\n"
        "  nguoi_nho: ai nhờ (lấy từ tên người gửi). '' nếu không rõ\n"
        "  han: hạn chót nếu tin có nêu (vd '05/10', 'hôm nay', 'trước thứ 6'); '' nếu không nêu\n"
        "  do_khan: 'cao' (gấp/khẩn), 'vua', hoặc 'thap'\n"
        'Chỉ trả về object JSON: {"ket_qua": [ <mỗi tin một object như trên> ]}, '
        "KHÔNG kèm giải thích, không markdown."
    )


def _tao_bang(con: sqlite3.Connection) -> None:
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS viec(
            token     INTEGER PRIMARY KEY,
            chat_id   INTEGER,
            ten_chat  TEXT,
            thoi_gian TEXT,
            nguoi_nho TEXT,
            viec      TEXT,
            han       TEXT,
            do_khan   TEXT,
            diem_loc  INTEGER,
            noi_dung  TEXT
        )
        """
    )
    # Ghi mọi token ĐÃ đưa qua AI (kể cả tin bị xử là không-phải-việc) để
    # lần sau không gửi lại → tiết kiệm token, an toàn khi chạy định kỳ.
    con.execute("CREATE TABLE IF NOT EXISTS da_phan_tich(token INTEGER PRIMARY KEY)")
    # Bảng trạng thái (bang.py cũng tạo) — tạo sẵn để việc GỘP chat riêng biết
    # việc nào còn MỞ, phòng khi tiến trình nền chạy trước cả khi mở bảng web.
    con.execute(
        "CREATE TABLE IF NOT EXISTS trang_thai_viec("
        "token INTEGER PRIMARY KEY, trang_thai TEXT NOT NULL DEFAULT 'mo', "
        "cap_nhat TEXT DEFAULT (datetime('now','localtime')))"
    )


def _lay_ung_vien(
    con: sqlite3.Connection, diem_toi_thieu: int, lam_lai: bool
) -> list[sqlite3.Row]:
    con.row_factory = sqlite3.Row
    loc_moi = "" if lam_lai else "AND token NOT IN (SELECT token FROM da_phan_tich)"
    return con.execute(
        f"SELECT * FROM ung_vien WHERE diem >= ? {loc_moi} ORDER BY ts DESC, diem DESC",
        (diem_toi_thieu,),
    ).fetchall()


def _gio(s: str | None) -> datetime | None:
    try:
        return datetime.strptime(s, "%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return None


def _luu_cum(con: sqlite3.Connection, chat_id: int, cl: list[sqlite3.Row], nguong_giay: int) -> int:
    """Lưu MỘT cụm tin chat riêng thành 1 việc. Nếu sát việc MỞ gần nhất của chat
    này thì gộp vào (giữ token cũ để không mất trạng thái, đỡ gửi mail lặp).
    Trả về 1 nếu tạo việc MỚI, 0 nếu chỉ gộp vào việc cũ."""
    dau, cuoi = cl[0], cl[-1]
    noi = "\n".join(m["noi_dung"].strip() for m in cl if (m["noi_dung"] or "").strip())
    diem = max(m["diem"] for m in cl)

    cu = con.execute(
        """SELECT v.token, v.thoi_gian, v.noi_dung FROM viec v
           LEFT JOIN trang_thai_viec t ON t.token = v.token
           WHERE v.chat_id = ? AND COALESCE(t.trang_thai, 'mo') = 'mo'
           ORDER BY v.thoi_gian DESC LIMIT 1""",
        (chat_id,),
    ).fetchone()
    g_dau, g_cu = _gio(dau["thoi_gian"]), (_gio(cu["thoi_gian"]) if cu else None)
    if cu and g_dau and g_cu and (g_dau - g_cu).total_seconds() <= nguong_giay:
        noi_moi = ((cu["noi_dung"] or "").strip() + "\n" + noi).strip()
        con.execute(
            "UPDATE viec SET thoi_gian=?, nguoi_nho=?, viec=?, noi_dung=?, "
            "diem_loc=MAX(diem_loc, ?) WHERE token=?",
            (cuoi["thoi_gian"], cuoi["nguoi_gui"], "Trả lời nhiều tin nhắn",
             noi_moi, diem, cu["token"]),
        )
        return 0

    nhan = "Trả lời tin nhắn" if len(cl) == 1 else f"Trả lời {len(cl)} tin nhắn"
    con.execute(
        "INSERT OR REPLACE INTO viec VALUES (?,?,?,?,?,?,?,?,?,?)",
        (cuoi["token"], chat_id, cuoi["ten_chat"], cuoi["thoi_gian"],
         cuoi["nguoi_gui"], nhan, "", "vua", diem, noi),
    )
    return 1


def _gom_chat_rieng(con: sqlite3.Connection, rieng: list[sqlite3.Row]) -> int:
    """Chèn việc cho chat 1-1, GỘP các tin cùng chat sát giờ nhau thành 1 việc.
    Trả về số việc MỚI tạo."""
    theo_chat: dict[int, list[sqlite3.Row]] = defaultdict(list)
    for r in rieng:
        theo_chat[r["chat_id"]].append(r)
    nguong = chu_nhan.gom_phut() * 60
    moi = 0
    for chat_id, msgs in theo_chat.items():
        msgs.sort(key=lambda r: r["thoi_gian"] or "")
        cum: list[list[sqlite3.Row]] = []
        for r in msgs:
            g, g_cuoi = _gio(r["thoi_gian"]), (_gio(cum[-1][-1]["thoi_gian"]) if cum else None)
            if cum and g and g_cuoi and (g - g_cuoi).total_seconds() <= nguong:
                cum[-1].append(r)
            else:
                cum.append([r])
        for cl in cum:
            moi += _luu_cum(con, chat_id, cl, nguong)
    return moi


def _dung_prompt(lo: list[sqlite3.Row]) -> str:
    dong = []
    for i, r in enumerate(lo):
        noi = (r["noi_dung"] or "").replace("\n", " ").strip()
        dong.append(
            f"[{i}] nhóm: {r['ten_chat']} | người gửi: {r['nguoi_gui']} "
            f"| lúc: {r['thoi_gian']}\n    {noi}"
        )
    return "Các tin cần bóc:\n\n" + "\n".join(dong)


def _doc_json(text: str) -> list[dict]:
    """Bóc danh sách việc từ text model, chịu được cả object lẫn mảng/chữ thừa."""
    text = text.strip()
    for mo, dong in (("{", "}"), ("[", "]")):
        d, c = text.find(mo), text.rfind(dong)
        if d == -1 or c == -1 or c < d:
            continue
        try:
            v = json.loads(text[d : c + 1])
        except json.JSONDecodeError:
            continue
        if isinstance(v, dict):
            return v.get("ket_qua") or []
        if isinstance(v, list):
            return v
    return []


def _goi_claude(client: anthropic.Anthropic, lo: list[sqlite3.Row]) -> list[dict]:
    resp = client.messages.create(
        model=MODEL_CLAUDE,
        max_tokens=8000,
        output_config={"effort": "low"},
        system=_he_thong(),
        messages=[{"role": "user", "content": _dung_prompt(lo)}],
    )
    text = "".join(b.text for b in resp.content if b.type == "text")
    return _doc_json(text)


def _goi_ollama(model: str, lo: list[sqlite3.Row]) -> list[dict]:
    than = json.dumps(
        {
            "model": model,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0, "num_ctx": 8192},
            "messages": [
                {"role": "system", "content": _he_thong()},
                {"role": "user", "content": _dung_prompt(lo)},
            ],
        }
    ).encode()
    req = urllib.request.Request(OLLAMA_URL, data=than, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        data = json.loads(r.read())
    return _doc_json(data.get("message", {}).get("content", ""))


def _tao_client() -> "anthropic.Anthropic":
    """Client đọc API key từ môi trường; thêm workspace-id nếu key cần.

    Import 'anthropic' tại đây (lazy) để máy chỉ dùng Ollama không cần cài gói này.
    """
    import anthropic  # noqa: PLC0415

    ws = os.environ.get("ANTHROPIC_WORKSPACE_ID")
    headers = {"anthropic-workspace-id": ws} if ws else None
    return anthropic.Anthropic(default_headers=headers)


def _chon_backend(backend: str, model_ollama: str) -> GoiAI:
    """Trả về hàm gọi AI theo backend đã chọn."""
    if backend == "ollama":
        return lambda lo: _goi_ollama(model_ollama, lo)
    client = _tao_client()
    return lambda lo: _goi_claude(client, lo)


def phan_tich(
    diem_toi_thieu: int = 6,
    lam_lai: bool = False,
    backend: str = "claude",
    model_ollama: str = MODEL_OLLAMA,
) -> int:
    goi = _chon_backend(backend, model_ollama)
    con = sqlite3.connect(DB)
    try:
        _tao_bang(con)
        if lam_lai:
            con.execute("DELETE FROM viec")
            con.execute("DELETE FROM da_phan_tich")
        ung_vien = _lay_ung_vien(con, diem_toi_thieu, lam_lai)
        if not ung_vien:
            print("Không có ứng viên mới cần phân tích.")
            return 0

        # Chat riêng (1-1): kiểu gì cũng phải trả lời → đưa thẳng vào bảng,
        # KHÔNG cần AI xét (tránh AI loại nhầm, lại nhanh). Nhóm mới cần AI lọc.
        rieng = [r for r in ung_vien if r["loai_chat"] == "direct"]
        nhom = [r for r in ung_vien if r["loai_chat"] != "direct"]
        so_viec = 0
        moi_rieng = _gom_chat_rieng(con, rieng)
        con.executemany("INSERT OR IGNORE INTO da_phan_tich(token) VALUES (?)",
                        [(r["token"],) for r in rieng])
        con.commit()
        so_viec += moi_rieng
        if rieng:
            print(f"Chat riêng: {len(rieng)} tin → {moi_rieng} việc (đã gộp tin sát giờ).")

        nguon = "Ollama/local" if backend == "ollama" else "Claude API"
        print(f"Đưa {len(nhom)} tin nhóm (điểm >= {diem_toi_thieu}) → {nguon}…")
        for b in range(0, len(nhom), CO_MOT_LAN):
            lo = nhom[b : b + CO_MOT_LAN]
            ket = goi(lo)
            con.executemany(
                "INSERT OR IGNORE INTO da_phan_tich(token) VALUES (?)",
                [(r["token"],) for r in lo],
            )
            for item in ket:
                try:
                    idx = int(item.get("idx"))
                except (TypeError, ValueError):
                    continue
                if not (0 <= idx < len(lo)) or not item.get("la_viec"):
                    continue
                r = lo[idx]
                con.execute(
                    "INSERT OR REPLACE INTO viec VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (
                        r["token"], r["chat_id"], r["ten_chat"], r["thoi_gian"],
                        item.get("nguoi_nho") or r["nguoi_gui"],
                        item.get("viec", ""), item.get("han", ""),
                        item.get("do_khan", "vua") or "vua", r["diem"], r["noi_dung"],
                    ),
                )
                so_viec += 1
            con.commit()
            print(f"  …lô {b // CO_MOT_LAN + 1}: tổng {so_viec} việc")
        return so_viec
    finally:
        con.close()


def tom_tat(gioi_han: int = 25) -> None:
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    try:
        (tong,) = con.execute("SELECT COUNT(*) FROM viec").fetchone()
        print(f"\n== {tong} việc AI bóc được ==\n")
        thu_tu = "CASE do_khan WHEN 'cao' THEN 0 WHEN 'vua' THEN 1 ELSE 2 END"
        for r in con.execute(
            f"SELECT * FROM viec ORDER BY {thu_tu}, thoi_gian DESC LIMIT ?",
            (gioi_han,),
        ):
            han = f" · hạn: {r['han']}" if r["han"] else ""
            print(f"[{r['do_khan'].upper()}] {r['viec']}{han}")
            print(f"     ← {r['nguoi_nho']} · {r['ten_chat']} · {r['thoi_gian']}\n")
    finally:
        con.close()


def main() -> None:
    p = argparse.ArgumentParser(description="AI bóc việc từ ứng viên Viber")
    p.add_argument("--diem", type=int, default=6, help="điểm lọc tối thiểu")
    p.add_argument("--xem", type=int, default=25)
    p.add_argument("--lam-lai", action="store_true",
                   help="bóc lại toàn bộ (xoá kết quả cũ) thay vì chỉ tin mới")
    p.add_argument("--backend", choices=["claude", "ollama"], default="claude")
    p.add_argument("--model", default=MODEL_OLLAMA, help="tên model Ollama")
    a = p.parse_args()
    phan_tich(a.diem, a.lam_lai, a.backend, a.model)
    tom_tat(a.xem)


if __name__ == "__main__":
    main()
