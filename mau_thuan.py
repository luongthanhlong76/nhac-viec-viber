"""Giai đoạn 3 — ⑥ Phát hiện mâu thuẫn chỉ đạo.

Hai lớp:
  • ra_soat()     — CẤU TRÚC, luôn chạy, tin cậy: gom các chỉ đạo TRÙNG nội dung
                    trong CÙNG nhóm nhưng LỆCH hạn / LỆCH người nhận → mâu thuẫn rõ.
  • ra_soat_ai()  — AI (Qwen local), bấm nút, có giới hạn: rà các chỉ đạo LIÊN QUAN
                    (gần nhau nhưng không trùng khít) xem có TRÁI NGƯỢC về ngữ nghĩa.
"""
from __future__ import annotations

import re
import sqlite3
import unicodedata
from datetime import date
from difflib import SequenceMatcher
from pathlib import Path

import hoi_dap

DB = Path(__file__).resolve().parent / "db.sqlite"

VIEC_THAT = ("giao_viec", "chi_dao", "phe_duyet", "cam_ket", "yeu_cau")
NGUONG_TRUNG = 0.72    # trùng khít (cùng một việc)
NGUONG_LIEN_QUAN = 0.45  # liên quan (cùng gom nhóm Viber) — ngưỡng dưới cho lớp AI
TOI_DA_CUM_AI = 6      # số cụm tối đa đưa cho Qwen (vì Qwen chậm)


def _chuan(s: str) -> str:
    s = unicodedata.normalize("NFD", (s or "").lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").replace("đ", "d")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", s)).strip()


def _lay(con: sqlite3.Connection) -> list[dict]:
    """Chỉ đạo/giao việc/... ĐANG MỞ, kèm nhóm + hạn + người."""
    rows = con.execute(
        f"""
        SELECT v.token, v.viec, v.loai AS loai_viec, v.nguoi_giao, v.nguoi_nhan,
               v.han_ngay, v.ten_chat, v.chat_id, v.thoi_gian
        FROM viec v LEFT JOIN trang_thai_viec t ON t.token = v.token
        WHERE COALESCE(t.trang_thai,'mo') = 'mo'
          AND v.loai IN ({','.join('?' * len(VIEC_THAT))})
        ORDER BY v.thoi_gian
        """,
        VIEC_THAT,
    ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["token"] = str(d["token"])
        d["_c"] = _chuan(d["viec"])
        out.append(d)
    return [d for d in out if len(d["_c"]) >= 8]


def _cum_trong_nhom(items: list[dict], nguong: float) -> list[list[dict]]:
    """Gom union-find theo độ giống chữ việc, CHỈ trong cùng một nhóm (chat_id)."""
    n = len(items)
    cha = list(range(n))

    def tim(x):
        while cha[x] != x:
            cha[x] = cha[cha[x]]
            x = cha[x]
        return x

    for i in range(n):
        for j in range(i + 1, n):
            if items[i]["chat_id"] != items[j]["chat_id"]:
                continue
            a, b = items[i]["_c"], items[j]["_c"]
            giong = (a == b
                     or (len(a) >= 12 and len(b) >= 12 and (a in b or b in a))
                     or SequenceMatcher(None, a, b).ratio() >= nguong)
            if giong:
                cha[tim(j)] = tim(i)

    cum: dict[int, list[dict]] = {}
    for i in range(n):
        cum.setdefault(tim(i), []).append(items[i])
    return [v for v in cum.values() if len(v) >= 2]


def _goi(it: dict) -> dict:
    return {k: it[k] for k in
            ("token", "viec", "loai_viec", "nguoi_giao", "nguoi_nhan", "han_ngay", "ten_chat", "thoi_gian")}


def ra_soat() -> list[dict]:
    """Lớp cấu trúc: cụm chỉ đạo TRÙNG nhưng lệch hạn / lệch người nhận."""
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    try:
        items = _lay(con)
    finally:
        con.close()
    ket = []
    for cum in _cum_trong_nhom(items, NGUONG_TRUNG):
        hans = sorted({(c["han_ngay"] or "").strip() for c in cum if (c["han_ngay"] or "").strip()})
        nhans = sorted({(c["nguoi_nhan"] or "").strip() for c in cum if (c["nguoi_nhan"] or "").strip()})
        ly_do = []
        if len(hans) > 1:
            ly_do.append("lech_han")
        if len(nhans) > 1:
            ly_do.append("lech_nguoi")
        if ly_do:
            ket.append({
                "ly_do": ly_do, "nhom": cum[0]["ten_chat"],
                "hans": hans, "nhans": nhans,
                "items": [_goi(c) for c in sorted(cum, key=lambda x: x["thoi_gian"] or "")],
            })
    return ket


def ra_soat_ai() -> dict:
    """Lớp AI: rà cụm chỉ đạo LIÊN QUAN (gần nhau, không trùng khít) xem có trái ngược.
    Trả {ket_qua:[...], so_cum, loi?}."""
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    try:
        items = _lay(con)
    finally:
        con.close()

    # Ứng viên: cụm liên quan nhưng KHÔNG phải trùng khít (đã có lớp cấu trúc lo).
    ung_vien = []
    for cum in _cum_trong_nhom(items, NGUONG_LIEN_QUAN):
        cs = [c["_c"] for c in cum]
        khit = all(SequenceMatcher(None, cs[0], x).ratio() >= 0.9 for x in cs[1:])
        if not khit:
            ung_vien.append(cum)
    ung_vien = ung_vien[:TOI_DA_CUM_AI]
    if not ung_vien:
        return {"ket_qua": [], "so_cum": 0}

    he_thong = (
        "Bạn là trợ lý rà soát chỉ đạo. Dưới đây là VÀI CHỈ ĐẠO cùng một nhóm, CÙNG CHỦ ĐỀ. "
        "Hãy xét xem chúng có MÂU THUẪN / TRÁI NGƯỢC nhau không (ví dụ: đảo ngược quyết định, "
        "đổi phương án, yêu cầu trái nhau, hạn/đối tượng đá nhau). "
        "Trả lời DÒNG ĐẦU đúng 1 từ: CÓ hoặc KHÔNG. Nếu CÓ, dòng sau giải thích NGẮN (1-2 câu) bằng tiếng Việt. "
        "Chỉ dựa trên nội dung cho sẵn, KHÔNG bịa."
    )
    ket = []
    for cum in ung_vien:
        ds = "\n".join(
            f"- ({(c['thoi_gian'] or '')[:10]}) {c['viec']}"
            f"{(' [hạn ' + c['han_ngay'] + ']') if c['han_ngay'] else ''}"
            for c in sorted(cum, key=lambda x: x["thoi_gian"] or ""))
        kq = hoi_dap.goi_ai(he_thong, f"CÁC CHỈ ĐẠO:\n{ds}\n\nCÓ MÂU THUẪN KHÔNG?",
                              num_predict=160, timeout=120)
        if kq.get("loi"):
            return {"ket_qua": ket, "so_cum": len(ung_vien), "loi": kq["loi"]}
        ans = (kq.get("tra_loi") or "").strip()
        dong1 = ans.split("\n", 1)[0].strip().lower()
        if dong1.startswith("có") or dong1.startswith("co"):
            giai_thich = ans.split("\n", 1)[1].strip() if "\n" in ans else ""
            ket.append({
                "nhom": cum[0]["ten_chat"],
                "giai_thich": giai_thich or "(Qwen báo có mâu thuẫn)",
                "items": [_goi(c) for c in sorted(cum, key=lambda x: x["thoi_gian"] or "")],
            })
    return {"ket_qua": ket, "so_cum": len(ung_vien)}


if __name__ == "__main__":
    import json as _j
    print(_j.dumps(ra_soat(), ensure_ascii=False, indent=2))
