"""Hỏi AI tra THẲNG nội dung tin nhắn (RAG trên FTS5).

Khác với hoi_dap (chỉ dựa trên VIỆC đã bóc), module này:
  1. tách từ khoá từ câu hỏi tiếng Việt (bỏ từ để hỏi / hư từ),
  2. tra FTS5 lấy các TIN liên quan nhất,
  3. đưa các tin đó làm ngữ cảnh cho Qwen trả lời — bám tin thật, không bịa.
"""
from __future__ import annotations

import re
import sqlite3
import sys
from pathlib import Path

import hoi_dap
import tim_kiem

DB = Path(__file__).resolve().parent / "db.sqlite"

GIOI_HAN_TIN = 30       # số tin tối đa đưa vào ngữ cảnh (gọn để Qwen nhanh)
DAI_TIN = 200           # cắt mỗi tin còn ngần này ký tự
MOI_TU_KHOA = 40        # mỗi từ khoá lấy tối đa ngần này tin để chấm điểm
TOI_DA_TU_KHOA = 6      # số từ khoá tối đa

# Từ để hỏi / hư từ / đại từ — bỏ đi, giữ lại từ "nội dung".
TU_DUNG = {
    "ai", "gì", "gi", "nào", "nao", "đâu", "dau", "sao", "thế", "the", "có", "co",
    "không", "khong", "là", "la", "của", "cua", "cho", "về", "ve", "và", "va",
    "với", "voi", "các", "cac", "những", "nhung", "này", "nay", "đó", "do", "kia",
    "tôi", "toi", "anh", "em", "mình", "minh", "bạn", "ban", "họ", "ho",
    "khi", "trong", "ngoài", "ngoai", "lúc", "luc", "bao", "giờ", "gio", "mấy", "may",
    "được", "duoc", "đang", "dang", "đã", "da", "sẽ", "se", "rồi", "roi", "thì", "thi",
    "mà", "ma", "hay", "hoặc", "hoac", "nhé", "nhe", "ạ", "ơi", "oi", "cần", "can",
    "phải", "phai", "nên", "nen", "ở", "o", "đi", "di", "lại", "lai", "ra", "vào", "vao",
    "lên", "len", "xuống", "xuong", "cái", "cai", "một", "mot", "rằng", "rang",
    "liệt", "liet", "kê", "ke", "cho", "biết", "biet", "xem", "hỏi", "hoi", "tìm", "tim",
    "nhắn", "nhan", "tin", "nói", "noi", "bảo", "bao",
}

_BIDI = dict.fromkeys(map(ord, "\u2066\u2067\u2068\u2069\u202a\u202b\u202c\u200e\u200f"), None)


def _sach(s: str) -> str:
    return (s or "").translate(_BIDI).strip()


def _tach_tu_khoa(cau_hoi: str) -> list[str]:
    """Lấy các từ khoá nội dung + cụm 2 từ liền nhau (vd 'hợp đồng')."""
    tho = re.sub(r"[^0-9A-Za-zÀ-ỹ\s]", " ", cau_hoi.lower())
    tu = [w for w in tho.split() if len(w) >= 2]
    noi_dung = [w for w in tu if w not in TU_DUNG]
    cum = []
    # cụm 2 từ liền nhau (cả 2 đều là từ nội dung) → đặc trưng hơn
    for i in range(len(tu) - 1):
        if tu[i] not in TU_DUNG and tu[i + 1] not in TU_DUNG:
            cum.append(f"{tu[i]} {tu[i + 1]}")
    # cụm trước (đặc trưng), rồi từ đơn; bỏ trùng, giữ thứ tự
    kq, thay = [], set()
    for t in cum + noi_dung:
        if t not in thay:
            thay.add(t)
            kq.append(t)
    return kq[:TOI_DA_TU_KHOA]


def _lay_tin(con: sqlite3.Connection, tu_khoa: list[str], so_ngay: int | None) -> list[dict]:
    """Tra FTS từng từ khoá, gộp & chấm điểm (cụm 2 từ tính 2 điểm), mới hơn ưu tiên."""
    gom: dict[str, dict] = {}
    for tk in tu_khoa:
        diem_tk = len(tk.split())   # cụm 2 từ = 2 điểm
        for m in tim_kiem.tim(con, tk, so_ngay, gioi_han=MOI_TU_KHOA):
            e = gom.get(m["token"])
            if e is None:
                gom[m["token"]] = {"m": m, "diem": diem_tk}
            else:
                e["diem"] += diem_tk
    ds = sorted(gom.values(), key=lambda e: (-e["diem"], e["m"]["thoi_gian"] or ""))
    return [e["m"] for e in ds[:GIOI_HAN_TIN]]


def _ngu_canh(con: sqlite3.Connection, tins: list[dict]) -> str:
    """Dựng ngữ cảnh: mỗi tin một dòng, theo thứ tự thời gian, có nội dung đầy đủ hơn."""
    # lấy nội dung đầy đủ (doan từ FTS bị cắt) theo token
    toks = [t["token"] for t in tins]
    noi = {}
    if toks:
        q = ",".join("?" * len(toks))
        for r in con.execute(f"SELECT token, noi_dung FROM tin WHERE token IN ({q})", toks):
            noi[str(r[0])] = r[1] or ""
    tins = sorted(tins, key=lambda t: t["thoi_gian"] or "")
    dong = []
    for t in tins:
        nd = _sach(noi.get(t["token"], t.get("doan", "")))[:DAI_TIN]
        nguoi = "(bạn)" if t.get("gui_di") else _sach(t.get("nguoi_gui") or "?")
        dong.append(f"[{(t['thoi_gian'] or '')[:16]}] {_sach(t.get('ten_chat') or '?')} — {nguoi}: {nd}")
    return "\n".join(dong)


def tra_loi(cau_hoi: str, so_ngay: int | None = None) -> dict:
    """Trả lời câu hỏi dựa trên NỘI DUNG TIN. Trả {tra_loi, so_tin, tu_khoa, loi?}."""
    cau_hoi = _sach(cau_hoi)
    if not cau_hoi:
        return {"tra_loi": "", "so_tin": 0, "tu_khoa": []}
    tu_khoa = _tach_tu_khoa(cau_hoi)
    if not tu_khoa:
        return {"tra_loi": "Câu hỏi chưa có từ khoá để tra. Thử nêu tên nhóm / việc / người cụ thể.",
                "so_tin": 0, "tu_khoa": []}

    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    try:
        tim_kiem.dam_bao(con)
        tins = _lay_tin(con, tu_khoa, so_ngay)
        if not tins:
            return {"tra_loi": f"Không tìm thấy tin nào khớp: {', '.join(tu_khoa)}.",
                    "so_tin": 0, "tu_khoa": tu_khoa}
        ngu_canh = _ngu_canh(con, tins)
    finally:
        con.close()

    he_thong = (
        "Bạn là trợ lý đọc tin nhắn Viber. Dưới đây là CÁC TIN NHẮN liên quan (mỗi dòng: "
        "[thời gian] nhóm — người gửi: nội dung), đã sắp theo thời gian. "
        "Hãy trả lời câu hỏi NGẮN GỌN bằng tiếng Việt, CHỈ dựa trên các tin này. "
        "Nêu rõ ai nói gì / ở nhóm nào / khi nào khi cần. "
        "Nếu các tin không đủ để trả lời, nói thẳng 'Các tin tìm được chưa đủ để trả lời'. "
        "Tuyệt đối KHÔNG bịa thông tin ngoài các tin trên."
    )
    nguoi = f"CÁC TIN NHẮN:\n{ngu_canh}\n\nCÂU HỎI: {cau_hoi}\n\nTRẢ LỜI (ngắn gọn, bám tin):"
    kq = hoi_dap.goi_ai(he_thong, nguoi, num_predict=400, timeout=180)
    if kq.get("loi"):
        return {"tra_loi": "", "so_tin": len(tins), "tu_khoa": tu_khoa, "loi": kq["loi"]}
    return {"tra_loi": kq["tra_loi"], "so_tin": len(tins), "tu_khoa": tu_khoa}


TOI_DA_NHOM = 8   # số nút "Mở Viber" tối đa hiện dưới câu trả lời


def _nhom_nguon(con: sqlite3.Connection, viec_rows, tins) -> list[dict]:
    """Danh sách nhóm/chat đã dùng làm ngữ cảnh — để hiện nút Mở Viber.
    Ưu tiên nhóm của VIỆC (thường là cái người hỏi quan tâm), rồi đến nhóm của tin."""
    thu_tu, thay = [], set()
    for r in viec_rows:                       # viec trước
        cid = r["chat_id"]
        if cid is not None and cid not in thay:
            thay.add(cid); thu_tu.append(cid)
    for t in tins:                            # rồi tới tin
        cid = t.get("chat_id")
        if cid is not None and cid not in thay:
            thay.add(cid); thu_tu.append(cid)
    thu_tu = thu_tu[:TOI_DA_NHOM]
    if not thu_tu:
        return []
    q = ",".join("?" * len(thu_tu))
    meta = {r["chat_id"]: r for r in
            con.execute(f"SELECT chat_id, ten, loai FROM chat WHERE chat_id IN ({q})", thu_tu)}
    kq = []
    for cid in thu_tu:
        m = meta.get(cid)
        if not m:
            continue
        sdt = ""
        if m["loai"] == "direct":             # chat 1-1: lấy 1 số để mở đúng người
            row = con.execute(
                "SELECT sdt FROM tin WHERE chat_id=? AND sdt IS NOT NULL AND sdt<>'' LIMIT 1",
                (cid,)).fetchone()
            sdt = row[0] if row else ""
        kq.append({"chat_id": cid, "ten": _sach(m["ten"] or ""), "loai": m["loai"] or "group", "sdt": sdt})
    return kq


GIOI_HAN_HIEN = 18   # số tin hiển thị tức thì (trước khi Qwen viết xong)


def tra_nhanh(cau_hoi: str, so_ngay: int | None = None) -> dict:
    """CHỈ tra FTS — trả về tin khớp + nhóm liên quan TỨC THÌ, KHÔNG gọi Qwen.
    Dùng để hiện ngay trong lúc chờ tra_loi_gop viết câu trả lời.
    Trả {tu_khoa, so_tin, nhom, tins}."""
    cau_hoi = _sach(cau_hoi)
    if not cau_hoi:
        return {"tu_khoa": [], "so_tin": 0, "nhom": [], "tins": []}
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    try:
        tim_kiem.dam_bao(con)
        viec_rows = hoi_dap._lay_viec(con)
        tu_khoa = _tach_tu_khoa(cau_hoi)
        tins = _lay_tin(con, tu_khoa, so_ngay) if tu_khoa else []
        nhom = _nhom_nguon(con, viec_rows, tins)
    finally:
        con.close()
    ds = [{"chat_id": t.get("chat_id"), "ten_chat": _sach(t.get("ten_chat") or "?"),
           "thoi_gian": (t.get("thoi_gian") or "")[:16],
           "nguoi": "(bạn)" if t.get("gui_di") else _sach(t.get("nguoi_gui") or "?"),
           "doan": _sach(t.get("doan", ""))} for t in tins[:GIOI_HAN_HIEN]]
    return {"tu_khoa": tu_khoa, "so_tin": len(tins), "nhom": nhom, "tins": ds}


def tra_loi_gop(cau_hoi: str, so_ngay: int | None = None) -> dict:
    """Trả lời DÙNG CẢ 2 NGUỒN: việc đã bóc (hạn/người/trạng thái) + tin nhắn thô.

    Người dùng chỉ hỏi một câu, không cần biết/không cần chọn nguồn. Hệ thống tự
    đưa cả danh sách việc lẫn các tin liên quan cho Qwen chọn dùng cái phù hợp.
    Trả {tra_loi, so_viec, so_tin, tu_khoa, loi?}."""
    cau_hoi = _sach(cau_hoi)
    if not cau_hoi:
        return {"tra_loi": "", "so_viec": 0, "so_tin": 0, "tu_khoa": []}

    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    try:
        tim_kiem.dam_bao(con)
        viec_rows = hoi_dap._lay_viec(con)            # việc đã bóc (gọn, có hạn/người)
        tu_khoa = _tach_tu_khoa(cau_hoi)
        tins = _lay_tin(con, tu_khoa, so_ngay) if tu_khoa else []
        nc_viec = hoi_dap._ngu_canh(viec_rows) if viec_rows else "(chưa có việc nào)"
        nc_tin = _ngu_canh(con, tins) if tins else "(không tìm thấy tin liên quan)"
        nhom = _nhom_nguon(con, viec_rows, tins)
    finally:
        con.close()

    from datetime import date
    he_thong = (
        f"Hôm nay là {date.today().isoformat()}. Bạn là trợ lý công việc. "
        "Có HAI nguồn dữ liệu: (A) DANH SÁCH VIỆC đã bóc từ chat (có số thứ tự, hạn, người giao→nhận, "
        "trạng thái); (B) TIN NHẮN gốc liên quan đến câu hỏi. "
        "Trả lời câu hỏi NGẮN GỌN bằng tiếng Việt, dùng nguồn phù hợp nhất: "
        "hỏi về hạn/khẩn/trạng thái/ai giao việc → ưu tiên (A); "
        "hỏi ai đã nói gì / nội dung trao đổi → ưu tiên (B), nêu người/nhóm/thời gian. "
        "Khi nêu một việc, GHI RÕ: nội dung việc (trích ngắn), AI GIAO/CHỈ ĐẠO (trường 'giao'), "
        "Ở NHÓM nào (trường 'nhóm'), HẠN nếu có — mẫu: «<nội dung> — do <người giao> ở nhóm <tên nhóm>, hạn <hạn>»; "
        "nếu 'giao' là '?' ghi 'không rõ người giao'. TUYỆT ĐỐI KHÔNG dùng số thứ tự hay mã như '#3'. "
        "Chỉ dựa trên dữ liệu cho sẵn, tuyệt đối KHÔNG bịa. Nếu không đủ dữ liệu, nói thẳng."
    )
    nguoi = (f"(A) DANH SÁCH VIỆC:\n{nc_viec}\n\n(B) TIN NHẮN LIÊN QUAN:\n{nc_tin}\n\n"
             f"CÂU HỎI: {cau_hoi}\n\nTRẢ LỜI (ngắn gọn):")
    kq = hoi_dap.goi_ai(he_thong, nguoi, num_predict=400, timeout=180)
    if kq.get("loi"):
        return {"tra_loi": "", "so_viec": len(viec_rows), "so_tin": len(tins),
                "tu_khoa": tu_khoa, "nhom": nhom, "loi": kq["loi"]}
    return {"tra_loi": kq["tra_loi"], "so_viec": len(viec_rows), "so_tin": len(tins),
            "tu_khoa": tu_khoa, "nhom": nhom}


def main() -> None:
    if len(sys.argv) < 2:
        print('Dùng: python hoi_tin.py "câu hỏi"')
        return
    d = tra_loi_gop(" ".join(sys.argv[1:]))
    if d.get("loi"):
        print("Lỗi:", d["loi"])
    else:
        print(f"(từ khoá: {', '.join(d['tu_khoa'])} · {d['so_tin']} tin)\n")
        print(d["tra_loi"])


if __name__ == "__main__":
    main()
