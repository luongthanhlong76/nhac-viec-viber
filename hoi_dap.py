"""Giai đoạn 2 — ③ Hỏi đáp tiếng Việt tự nhiên về công việc.

Người dùng hỏi bằng tiếng Việt ("tuần này ai giao việc gì cho tôi?", "việc nào
quá hạn?", "nhóm X có việc gì?"). Ta nạp danh sách việc đã bóc được làm ngữ
cảnh rồi để AI trả lời NGẮN GỌN, bám sát dữ liệu — không bịa.

    .venv/bin/python hoi_dap.py "việc nào đang quá hạn?"

Dùng AI qua API key người dùng (DeepSeek/Claude/…) — xem module ai_ngoai.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from datetime import date
from pathlib import Path

import ai_ngoai

THU_MUC = Path(__file__).resolve().parent
DB = THU_MUC / "db.sqlite"

GIOI_HAN = 45           # số việc tối đa đưa vào ngữ cảnh (gọn để trả nhanh)
DAI_VIEC = 90           # cắt bớt chữ việc cho gọn

_NHAN = {
    "giao_viec": "giao việc", "chi_dao": "chỉ đạo", "phe_duyet": "phê duyệt",
    "cam_ket": "cam kết", "yeu_cau": "yêu cầu", "tra_loi": "trao đổi", "khac": "khác",
}


def goi_ai(he_thong: str, nguoi: str, num_predict: int = 320, timeout: int = 180) -> dict:
    """Gọi AI (API key người dùng) một lượt. Trả {tra_loi} hoặc {loi}.

    Dùng chung cho hỏi-đáp ③, báo cáo tổng hợp ⑤ và rà mâu thuẫn ⑥ — để một
    chỗ quản, tránh lặp code. (timeout giữ cho tương thích chữ ký cũ.)"""
    active = ai_ngoai.doc_cau_hinh().get("active", "")
    if not active or not ai_ngoai.doc_key(active):
        return {"loi": "Chưa kết nối AI — vào tab Hỏi AI để kết nối API key."}
    try:
        txt = ai_ngoai.goi(active, he_thong, nguoi, max_tokens=num_predict)
    except Exception as loi:                       # noqa: BLE001 — gói lỗi gọn cho UI
        return {"loi": f"Lỗi gọi AI ({type(loi).__name__})."}
    return {"tra_loi": (txt or "").strip()}


def _lay_viec(con: sqlite3.Connection) -> list[sqlite3.Row]:
    """Chỉ VIỆC THẬT (chỉ đạo/giao việc/yêu cầu/cam kết/phê duyệt) — bỏ tin 'trao đổi'
    chung chung để ngữ cảnh gọn, AI trả nhanh. Mới nhất lên trước."""
    return con.execute(
        """
        SELECT v.viec, v.loai, v.nguoi_giao, v.nguoi_nhan, v.han_ngay,
               v.chat_id, v.ten_chat, v.thoi_gian, COALESCE(t.trang_thai,'mo') AS tt
        FROM viec v LEFT JOIN trang_thai_viec t ON t.token = v.token
        WHERE v.loai IS NOT NULL AND v.loai NOT IN ('tra_loi', 'khac')
        ORDER BY v.thoi_gian DESC
        LIMIT ?
        """,
        (GIOI_HAN,),
    ).fetchall()


def _ngu_canh(rows: list[sqlite3.Row]) -> str:
    dong = []
    for i, r in enumerate(rows, 1):
        loai = _NHAN.get(r["loai"] or "", r["loai"] or "")
        giao = r["nguoi_giao"] or "?"
        nhan = r["nguoi_nhan"] or "?"
        han = f", hạn {r['han_ngay']}" if r["han_ngay"] else ""
        viec = (r["viec"] or "")[:DAI_VIEC]
        dong.append(
            f"{i}. [{loai}] {viec} (giao: {giao} → nhận: {nhan}{han}; "
            f"nhóm: {r['ten_chat']}; trạng thái: {r['tt']}; ngày: {(r['thoi_gian'] or '')[:10]})"
        )
    return "\n".join(dong)


def tra_loi(cau_hoi: str) -> dict:
    """Trả lời một câu hỏi tiếng Việt về công việc. Trả {tra_loi, so_viec, loi?}."""
    cau_hoi = (cau_hoi or "").strip()
    if not cau_hoi:
        return {"tra_loi": "", "so_viec": 0}
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    try:
        rows = _lay_viec(con)
    finally:
        con.close()
    if not rows:
        return {"tra_loi": "Chưa có dữ liệu việc nào trong hệ thống.", "so_viec": 0}

    hom_nay = date.today().isoformat()
    he_thong = (
        f"Hôm nay là {hom_nay}. Bạn là trợ lý quản lý công việc nội bộ. "
        "Dưới đây là DANH SÁCH VIỆC đã trích từ chat Viber (mỗi dòng một việc, có số thứ tự). "
        "Hãy trả lời câu hỏi của người dùng NGẮN GỌN, rõ ràng, bằng tiếng Việt, "
        "CHỈ dựa trên danh sách này. Khi nêu một việc, GHI RÕ: nội dung việc (trích ngắn), "
        "AI GIAO/CHỈ ĐẠO (trường 'giao'), Ở NHÓM nào (trường 'nhóm'), và HẠN nếu có. "
        "Mẫu mỗi việc: «<nội dung> — do <người giao> ở nhóm <tên nhóm>, hạn <hạn>». "
        "Nếu trường 'giao' là '?' thì ghi 'không rõ người giao'. "
        "TUYỆT ĐỐI KHÔNG dùng số thứ tự hay mã như '#3' vì người đọc không nhìn thấy danh sách. "
        "Hiểu các mốc thời gian tương đối (hôm nay, tuần này, quá hạn) theo ngày hôm nay ở trên. "
        "TRẢ LỜI RẤT NGẮN GỌN: tối đa 8 dòng; nếu nhiều việc chỉ liệt kê tối đa 8 việc rồi ghi '…và N việc nữa'. "
        "Nếu không có việc nào phù hợp, nói thẳng: 'Không tìm thấy việc phù hợp.' Tuyệt đối KHÔNG bịa."
    )
    nguoi = f"DANH SÁCH VIỆC:\n{_ngu_canh(rows)}\n\nCÂU HỎI: {cau_hoi}\n\nTRẢ LỜI (ngắn gọn):"
    kq = goi_ai(he_thong, nguoi, num_predict=320, timeout=180)
    if kq.get("loi"):
        return {"tra_loi": "", "so_viec": len(rows), "loi": kq["loi"]}
    return {"tra_loi": kq["tra_loi"], "so_viec": len(rows)}


def main() -> None:
    if len(sys.argv) < 2:
        print('Dùng: python hoi_dap.py "câu hỏi tiếng Việt"')
        return
    d = tra_loi(" ".join(sys.argv[1:]))
    if d.get("loi"):
        print("Lỗi:", d["loi"])
    else:
        print(f"(dựa trên {d['so_viec']} việc)\n")
        print(d["tra_loi"])


if __name__ == "__main__":
    main()
