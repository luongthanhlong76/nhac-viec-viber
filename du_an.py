"""Hồ sơ gom nhóm Viber & bảng điều hành (GĐ2 ④).

Một DỰ ÁN gom nhiều NHÓM Viber lại để nhìn công việc theo đầu việc lớn,
thay vì rải rác từng nhóm. Dữ liệu để ở 2 bảng phụ (không đụng dữ liệu gốc):
    du_an(id, ten, mo_ta, tao_luc)
    du_an_nhom(du_an_id, chat_id)   -- mỗi nhóm gắn vào 1 gom nhóm Viber
"""
from __future__ import annotations

import re
import sqlite3
from datetime import date
from pathlib import Path

import tim_kiem

DB = Path(__file__).resolve().parent / "db.sqlite"

# Chấm điểm gợi ý nhóm: tên nhóm khớp đáng tin hơn tin khớp nhiều
DIEM_TEN_DAY_DU = 100   # tên nhóm chứa nguyên tên gom nhóm Viber
DIEM_TU_TRONG_TEN = 30  # tên nhóm chứa một từ khoá của gom nhóm Viber
GOI_Y_TOI_DA = 20       # số nhóm gợi ý trả về
NGAY_IM = 7             # nhóm không có tin ≥ ngần này ngày → coi là "im lặng"
TU_BO = {"dự", "an", "án", "dự_án", "du", "project", "group", "nhóm", "viber", "và", "các", "cho",
         "hệ", "thống", "triển", "khai", "xây", "dựng", "thông", "tin", "quản", "lý",
         "công", "việc", "dự", "hợp", "đồng", "phần", "mềm", "của", "về", "theo"}


def _tu_khoa_du_an(ten: str, mo_ta: str) -> list[str]:
    """Từ khoá để tìm nhóm của gom nhóm Viber: các từ ≥2 ký tự trong tên + mô tả, bỏ từ chung."""
    tho = re.sub(r"[^0-9A-Za-zÀ-ỹ\s]", " ", f"{ten} {mo_ta}".lower())
    kq, thay = [], set()
    for w in tho.split():
        if len(w) >= 2 and w not in TU_BO and w not in thay:
            thay.add(w)
            kq.append(w)
    return kq


def _ket_noi() -> sqlite3.Connection:
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute(
        """CREATE TABLE IF NOT EXISTS du_an(
            id      INTEGER PRIMARY KEY AUTOINCREMENT,
            ten     TEXT NOT NULL,
            mo_ta   TEXT DEFAULT '',
            tao_luc TEXT DEFAULT (datetime('now','localtime'))
        )"""
    )
    con.execute(
        """CREATE TABLE IF NOT EXISTS du_an_nhom(
            du_an_id INTEGER NOT NULL,
            chat_id  INTEGER NOT NULL,
            PRIMARY KEY(chat_id)
        )"""
    )
    con.commit()
    return con


def _han_sql(cot_tt: str, cot_v: str) -> tuple[str, str]:
    """Trả về 2 biểu thức SUM(CASE...) đếm việc ĐANG MỞ và việc QUÁ HẠN."""
    mo = f"SUM(CASE WHEN COALESCE({cot_tt}.trang_thai,'mo')='mo' THEN 1 ELSE 0 END)"
    qh = (f"SUM(CASE WHEN COALESCE({cot_tt}.trang_thai,'mo')='mo' "
          f"AND length(COALESCE({cot_v}.han_ngay,''))=10 AND {cot_v}.han_ngay < ? "
          f"THEN 1 ELSE 0 END)")
    return mo, qh


def lay_ds() -> list[dict]:
    """Danh sách gom nhóm Viber kèm thống kê: số nhóm, việc đang mở, việc quá hạn."""
    con = _ket_noi()
    try:
        hom_nay = date.today().isoformat()
        mo, qh = _han_sql("t", "v")
        sql = f"""
            SELECT da.id, da.ten, da.mo_ta,
                   (SELECT COUNT(*) FROM du_an_nhom n WHERE n.du_an_id = da.id) AS so_nhom,
                   COALESCE({mo}, 0) AS mo,
                   COALESCE({qh}, 0) AS qua_han,
                   COUNT(v.token) AS tong
            FROM du_an da
            LEFT JOIN du_an_nhom n ON n.du_an_id = da.id
            LEFT JOIN viec v ON v.chat_id = n.chat_id
            LEFT JOIN trang_thai_viec t ON t.token = v.token
            GROUP BY da.id
            ORDER BY qua_han DESC, mo DESC, da.ten
        """
        return [dict(r) for r in con.execute(sql, [hom_nay])]
    finally:
        con.close()


def chat_ids(du_an_id: int) -> list[int]:
    """Danh sách chat_id các nhóm đã gắn vào một gom nhóm Viber (để hỏi AI trong phạm vi gom nhóm Viber)."""
    con = _ket_noi()
    try:
        return [r[0] for r in con.execute(
            "SELECT chat_id FROM du_an_nhom WHERE du_an_id=?", [du_an_id])]
    finally:
        con.close()


def chi_tiet(du_an_id: int) -> dict:
    """Hồ sơ 1 gom nhóm Viber: thông tin + các nhóm (kèm đếm việc) + việc đang mở."""
    con = _ket_noi()
    try:
        hom_nay = date.today().isoformat()
        da = con.execute("SELECT id, ten, mo_ta FROM du_an WHERE id=?", [du_an_id]).fetchone()
        if not da:
            return {"loi": "Không có gom nhóm Viber này"}

        mo, qh = _han_sql("t", "v")
        xong = "SUM(CASE WHEN t.trang_thai='xong' THEN 1 ELSE 0 END)"
        sql_nhom = f"""
            SELECT c.chat_id, c.ten AS ten_chat, c.cuoi_ts,
                   CAST(julianday('now','localtime') - julianday(c.cuoi_ts) AS INTEGER) AS im_lang_ngay,
                   COALESCE({mo}, 0) AS mo,
                   COALESCE({qh}, 0) AS qua_han,
                   COALESCE({xong}, 0) AS xong,
                   COUNT(v.token) AS tong
            FROM du_an_nhom n
            JOIN chat c ON c.chat_id = n.chat_id
            LEFT JOIN viec v ON v.chat_id = n.chat_id
            LEFT JOIN trang_thai_viec t ON t.token = v.token
            WHERE n.du_an_id = ?
            GROUP BY c.chat_id
            ORDER BY qua_han DESC, mo DESC, c.ten
        """
        nhom = [dict(r) for r in con.execute(sql_nhom, [hom_nay, du_an_id])]

        # Tổng quan cả gom nhóm Viber (số liệu chắc chắn, tính bằng code — KHÔNG qua AI)
        tong_quan = {
            "so_nhom": len(nhom),
            "mo": sum(n["mo"] for n in nhom),
            "qua_han": sum(n["qua_han"] for n in nhom),
            "xong": sum(n["xong"] for n in nhom),
            # Nhóm im lặng ≥ NGAY_IM ngày, nhiều ngày nhất lên trước
            "nhom_im": sorted(
                [{"ten_chat": n["ten_chat"], "ngay": n["im_lang_ngay"]}
                 for n in nhom if (n["im_lang_ngay"] or 0) >= NGAY_IM],
                key=lambda x: -x["ngay"]),
        }

        # Việc ĐANG MỞ trong mọi nhóm của gom nhóm Viber (gần hạn / quá hạn lên trước).
        sql_viec = """
            SELECT v.token, v.ten_chat, v.thoi_gian, v.viec, v.do_khan, v.noi_dung,
                   v.loai AS loai_viec, v.nguoi_giao, v.nguoi_nhan, v.han, v.han_ngay,
                   c.loai AS loai_chat, ti.sdt AS sdt
            FROM du_an_nhom n
            JOIN viec v ON v.chat_id = n.chat_id
            LEFT JOIN trang_thai_viec t ON t.token = v.token
            LEFT JOIN chat c ON c.chat_id = v.chat_id
            LEFT JOIN tin ti ON ti.token = v.token
            WHERE n.du_an_id = ? AND COALESCE(t.trang_thai,'mo') = 'mo'
            ORDER BY (CASE WHEN length(COALESCE(v.han_ngay,''))=10 THEN 0 ELSE 1 END),
                     v.han_ngay, v.thoi_gian DESC
        """
        viec = []
        for r in con.execute(sql_viec, [du_an_id]):
            d = dict(r)
            d["token"] = str(d["token"])
            d["trang_thai"] = "mo"
            hn = (d.get("han_ngay") or "").strip()
            d["qua_han"] = bool(hn and len(hn) == 10 and hn < hom_nay)
            d["han_hom_nay"] = bool(hn and len(hn) == 10 and hn == hom_nay)
            viec.append(d)

        return {"du_an": dict(da), "tong_quan": tong_quan, "nhom": nhom, "viec": viec}
    finally:
        con.close()


def nhan_dinh(du_an_id: int) -> dict:
    """Qwen NHẬN ĐỊNH ngắn về gom nhóm Viber — chỉ DIỄN GIẢI, dựa trên số liệu + việc gốc
    đã lọc sẵn bằng code (không để model tự đếm, bắt trích dẫn, cấm bịa)."""
    import hoi_dap  # tái dùng goi_ai (API ngoài)

    d = chi_tiet(du_an_id)
    if d.get("loi"):
        return {"loi": d["loi"]}
    tq, viec, ten = d["tong_quan"], d["viec"], d["du_an"]["ten"]
    hom_nay = date.today().isoformat()

    # Lọc sẵn: quá hạn trước, rồi theo hạn — cap 30, đưa nguyên văn cho model trích dẫn
    uu_tien = sorted(viec, key=lambda v: (0 if v.get("qua_han") else 1, v.get("han_ngay") or "9"))
    dong = []
    for v in uu_tien[:30]:
        nhom = v.get("ten_chat") or "?"
        giao = v.get("nguoi_giao") or "?"
        han = v.get("han_ngay") or v.get("han") or ""
        co = "QUÁ HẠN" if v.get("qua_han") else (f"hạn {han}" if han else "chưa có hạn")
        goc = (v.get("noi_dung") or "").replace("\n", " ")[:120]
        dong.append(f"- [{nhom}] {v.get('viec')} (do {giao}, {co}) — gốc: “{goc}”")
    ds_viec = "\n".join(dong) or "(không có việc đang mở)"
    im = ", ".join(f"{x['ten_chat']} ({x['ngay']} ngày)" for x in tq["nhom_im"]) or "không có"

    he_thong = (
        f"Hôm nay {hom_nay}. Bạn là trợ lý điều hành gom nhóm Viber. Hãy nhận định NGẮN GỌN "
        f"(3–5 gạch đầu dòng) về tình hình gom nhóm Viber, dựa DUY NHẤT vào dữ liệu được cung cấp. "
        f"Nêu rõ: điểm đáng lo (việc quá hạn, nhóm im lặng), việc cần ưu tiên, nhóm cần đốc thúc. "
        f"Mỗi nhận định phải DẪN CHỨNG tên nhóm/việc cụ thể. "
        f"TUYỆT ĐỐI không bịa số liệu hay việc không có trong dữ liệu. Trả lời tiếng Việt."
    )
    nguoi = (
        f"DỰ ÁN: {ten}\n"
        f"SỐ LIỆU (đã chốt): {tq['mo']} việc đang mở, {tq['qua_han']} quá hạn, "
        f"{tq['xong']} đã xong, {tq['so_nhom']} nhóm.\n"
        f"NHÓM IM LẶNG (≥{NGAY_IM} ngày không có tin): {im}.\n\n"
        f"VIỆC ĐANG MỞ (quá hạn xếp trước):\n{ds_viec}"
    )
    kq = hoi_dap.goi_ai(he_thong, nguoi, num_predict=500, timeout=180)
    if kq.get("loi"):
        return {"loi": kq["loi"]}
    return {"nhan_dinh": kq["tra_loi"], "so_viec": len(viec), "so_qua_han": tq["qua_han"]}


def nhom_chua_gan(tim: str = "") -> list[dict]:
    """Các nhóm CÓ VIỆC nhưng chưa gắn gom nhóm Viber nào — để chọn khi gắn nhóm."""
    con = _ket_noi()
    try:
        dk = ["c.loai != 'direct'", "c.chat_id NOT IN (SELECT chat_id FROM du_an_nhom)"]
        tham: list = []
        if tim:
            dk.append("c.ten LIKE ?")
            tham.append(f"%{tim}%")
        sql = f"""
            SELECT c.chat_id, c.ten AS ten_chat, COUNT(v.token) AS so_viec
            FROM chat c JOIN viec v ON v.chat_id = c.chat_id
            WHERE {' AND '.join(dk)}
            GROUP BY c.chat_id
            ORDER BY so_viec DESC, c.ten
            LIMIT 200
        """
        return [dict(r) for r in con.execute(sql, tham)]
    finally:
        con.close()


def goi_y_nhom(du_an_id: int) -> list[dict]:
    """TỰ ĐỘNG gợi ý nhóm nên gắn vào gom nhóm Viber — dựa trên tên nhóm + nội dung tin.

    Tin cậy trước, không bịa: chấm điểm = (tên nhóm chứa tên gom nhóm Viber / từ khoá)
    + (số tin trong nhóm khớp từ khoá gom nhóm Viber, qua FTS). Trả danh sách kèm bằng chứng
    để người dùng TỰ DUYỆT, không tự gắn."""
    con = _ket_noi()
    try:
        da = con.execute("SELECT ten, mo_ta FROM du_an WHERE id=?", [du_an_id]).fetchone()
        if not da:
            return []
        ten_da = (da["ten"] or "").strip()
        tukhoa = _tu_khoa_du_an(ten_da, da["mo_ta"] or "")
        if not tukhoa:
            return []

        # Ứng viên: nhóm (không phải chat 1-1) có việc, chưa gắn gom nhóm Viber nào.
        ung_vien = {r["chat_id"]: {"ten_chat": r["ten_chat"], "so_viec": r["so_viec"],
                                   "ten_khop": False, "tin_khop": 0}
                    for r in con.execute("""
                        SELECT c.chat_id, c.ten AS ten_chat, COUNT(v.token) AS so_viec
                        FROM chat c JOIN viec v ON v.chat_id = c.chat_id
                        WHERE c.loai != 'direct'
                          AND c.chat_id NOT IN (SELECT chat_id FROM du_an_nhom)
                        GROUP BY c.chat_id
                    """)}
        if not ung_vien:
            return []

        # (1) Tên nhóm khớp — tín hiệu mạnh
        ten_da_l = ten_da.lower()
        for cid, u in ung_vien.items():
            tl = (u["ten_chat"] or "").lower()
            if ten_da_l and ten_da_l in tl:
                u["ten_khop"] = "day_du"
            elif any(k in tl for k in tukhoa):
                u["ten_khop"] = "tu_khoa"

        # (2) Đếm tin khớp theo nhóm qua FTS (1 truy vấn, OR các từ khoá ≥3 ký tự)
        tim_kiem.dam_bao(con)
        dai = [k for k in tukhoa if len(k) >= tim_kiem.MIN_TRIGRAM]
        if dai:
            match = " OR ".join('"%s"' % k.replace('"', '') for k in dai)
            for r in con.execute(
                "SELECT t.chat_id, COUNT(*) n FROM tim_tin f JOIN tin t ON t.rowid=f.rowid "
                "WHERE tim_tin MATCH ? GROUP BY t.chat_id", [match]):
                if r["chat_id"] in ung_vien:
                    ung_vien[r["chat_id"]]["tin_khop"] = r["n"]

        kq = []
        for cid, u in ung_vien.items():
            diem = u["tin_khop"]
            if u["ten_khop"] == "day_du":
                diem += DIEM_TEN_DAY_DU
            elif u["ten_khop"] == "tu_khoa":
                diem += DIEM_TU_TRONG_TEN
            if diem <= 0:
                continue
            kq.append({"chat_id": cid, "ten_chat": u["ten_chat"], "so_viec": u["so_viec"],
                       "ten_khop": u["ten_khop"], "tin_khop": u["tin_khop"], "diem": diem})
        kq.sort(key=lambda x: (-x["diem"], -x["tin_khop"], x["ten_chat"] or ""))
        return kq[:GOI_Y_TOI_DA]
    finally:
        con.close()


def gan_nhieu(du_an_id: int, chat_ids: list[int]) -> int:
    """Gắn nhiều nhóm vào gom nhóm Viber một lần (sau khi người dùng duyệt gợi ý)."""
    con = _ket_noi()
    try:
        n = 0
        for cid in chat_ids:
            con.execute("DELETE FROM du_an_nhom WHERE chat_id=?", [cid])
            con.execute("INSERT INTO du_an_nhom(du_an_id, chat_id) VALUES(?,?)", [du_an_id, cid])
            n += 1
        con.commit()
        return n
    finally:
        con.close()


def tao(ten: str, mo_ta: str = "") -> int:
    ten = (ten or "").strip()
    if not ten:
        raise ValueError("Thiếu tên gom nhóm Viber")
    con = _ket_noi()
    try:
        cur = con.execute("INSERT INTO du_an(ten, mo_ta) VALUES(?,?)", [ten, (mo_ta or "").strip()])
        con.commit()
        return int(cur.lastrowid)
    finally:
        con.close()


def sua(du_an_id: int, ten: str, mo_ta: str) -> bool:
    ten = (ten or "").strip()
    if not ten:
        raise ValueError("Thiếu tên gom nhóm Viber")
    con = _ket_noi()
    try:
        con.execute("UPDATE du_an SET ten=?, mo_ta=? WHERE id=?", [ten, (mo_ta or "").strip(), du_an_id])
        con.commit()
        return True
    finally:
        con.close()


def xoa(du_an_id: int) -> bool:
    con = _ket_noi()
    try:
        con.execute("DELETE FROM du_an_nhom WHERE du_an_id=?", [du_an_id])
        con.execute("DELETE FROM du_an WHERE id=?", [du_an_id])
        con.commit()
        return True
    finally:
        con.close()


def gan_nhom(chat_id: int, du_an_id: int | None) -> bool:
    """Gắn 1 nhóm vào gom nhóm Viber. du_an_id=None → gỡ nhóm khỏi mọi gom nhóm Viber."""
    con = _ket_noi()
    try:
        con.execute("DELETE FROM du_an_nhom WHERE chat_id=?", [chat_id])
        if du_an_id is not None:
            con.execute("INSERT INTO du_an_nhom(du_an_id, chat_id) VALUES(?,?)", [du_an_id, chat_id])
        con.commit()
        return True
    finally:
        con.close()
