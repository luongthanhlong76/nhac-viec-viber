"""Giai đoạn 3 — ⑤ Báo cáo tổng hợp.

Dựng BẢNG ĐIỀU HÀNH từ dữ liệu có cấu trúc (nhanh, chắc chắn, không phụ thuộc AI):
tổng quan việc, theo gom nhóm Viber, theo người (ai đang nợ / ai giao nhiều), việc sắp đến
hạn. Kèm hàm tóm tắt bằng AI (Qwen local) CHẠY THEO YÊU CẦU — vì Qwen chậm.
"""
from __future__ import annotations

import sqlite3
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

import hoi_dap
import mau_thuan

DB = Path(__file__).resolve().parent / "db.sqlite"

VIEC_THAT = ("giao_viec", "chi_dao", "phe_duyet", "cam_ket", "yeu_cau")
SAP_HAN_NGAY = 7   # "sắp đến hạn" trong bao nhiêu ngày tới

# Kỳ báo cáo → số ngày nhìn lại (cuốn chiếu)
KY = {"tuan": (7, "Tuần (7 ngày qua)"), "thang": (30, "Tháng (30 ngày qua)")}


def _ket_noi() -> sqlite3.Connection:
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con


def tong_hop(ky: str | None = None) -> dict:
    """Trả về toàn bộ số liệu cho tab Báo cáo.

    ky=None → ảnh chụp hiện tại (việc đang mở, quá hạn…). ky='tuan'/'thang' →
    thêm số liệu HOẠT ĐỘNG trong kỳ (việc mới, đã xong) bên cạnh ảnh chụp hiện tại."""
    con = _ket_noi()
    try:
        hom_nay = date.today()
        hn = hom_nay.isoformat()
        tuan_toi = (hom_nay + timedelta(days=SAP_HAN_NGAY)).isoformat()

        # Mọi việc + trạng thái + gom nhóm Viber (nếu nhóm đã gắn gom nhóm Viber)
        rows = con.execute(
            """
            SELECT v.token, v.viec, v.loai AS loai_viec, v.nguoi_giao, v.nguoi_nhan,
                   v.han_ngay, v.do_khan, v.ten_chat, v.thoi_gian, v.chat_id,
                   COALESCE(t.trang_thai,'mo') AS trang_thai,
                   da.ten AS ten_du_an
            FROM viec v
            LEFT JOIN trang_thai_viec t ON t.token = v.token
            LEFT JOIN du_an_nhom n ON n.chat_id = v.chat_id
            LEFT JOIN du_an da ON da.id = n.du_an_id
            """
        ).fetchall()

        mo = [r for r in rows if r["trang_thai"] == "mo"]
        that = [r for r in mo if (r["loai_viec"] or "") in VIEC_THAT]

        def _co_han(r):
            h = (r["han_ngay"] or "").strip()
            return h if len(h) == 10 else None

        qua_han = [r for r in mo if (_co_han(r) or "9999") < hn]
        han_hom_nay = [r for r in mo if _co_han(r) == hn]
        sap_han = [r for r in mo if (_co_han(r) or "") and hn < _co_han(r) <= tuan_toi]

        # Hoàn thành gần đây (7 ngày) — dựa mốc cập nhật trạng thái
        ht = con.execute(
            "SELECT COUNT(*) FROM trang_thai_viec WHERE trang_thai='xong' "
            "AND cap_nhat >= datetime('now','localtime','-7 days')"
        ).fetchone()[0]

        tong_quan = {
            "tong_mo": len(mo),
            "viec_that_mo": len(that),
            "qua_han": len(qua_han),
            "han_hom_nay": len(han_hom_nay),
            "sap_han": len(sap_han),
            "xong_7ngay": ht,
            "khan_cao": len([r for r in mo if (r["do_khan"] or "") == "cao"]),
        }

        # Theo gom nhóm Viber (chỉ nhóm đã gắn gom nhóm Viber)
        dem_da: dict[str, dict] = {}
        for r in mo:
            ten = r["ten_du_an"]
            if not ten:
                continue
            d = dem_da.setdefault(ten, {"ten": ten, "mo": 0, "qua_han": 0})
            d["mo"] += 1
            if (_co_han(r) or "9999") < hn:
                d["qua_han"] += 1
        theo_du_an = sorted(dem_da.values(), key=lambda x: (-x["qua_han"], -x["mo"]))

        # Theo người: ai đang NHẬN nhiều việc thật, ai GIAO nhiều (việc đang mở)
        nhan = Counter((r["nguoi_nhan"] or "?").strip() or "?" for r in that)
        giao = Counter((r["nguoi_giao"] or "?").strip() or "?" for r in that)
        theo_nguoi_nhan = [{"ten": k, "so": v} for k, v in nhan.most_common(8)]
        theo_nguoi_giao = [{"ten": k, "so": v} for k, v in giao.most_common(8)]

        # Top nhóm nhiều việc mở
        nhom = Counter((r["ten_chat"] or "?") for r in mo)
        top_nhom = [{"ten": k, "so": v} for k, v in nhom.most_common(8)]

        def _rut(r):
            return {
                "token": str(r["token"]), "viec": r["viec"], "ten_chat": r["ten_chat"],
                "han_ngay": r["han_ngay"], "do_khan": r["do_khan"],
                "nguoi_giao": r["nguoi_giao"], "nguoi_nhan": r["nguoi_nhan"],
                "ten_du_an": r["ten_du_an"],
            }

        qua_han_ds = sorted(qua_han, key=lambda r: _co_han(r) or "")
        sap_han_ds = sorted(sap_han, key=lambda r: _co_han(r) or "")

        # Hoạt động TRONG KỲ (nếu chọn tuần/tháng): việc mới + đã xong trong kỳ
        ky_info = None
        if ky in KY:
            so_ngay, nhan = KY[ky]
            tu = (hom_nay - timedelta(days=so_ngay)).isoformat()
            moi = [r for r in rows if (r["thoi_gian"] or "")[:10] >= tu]
            moi_that = [r for r in moi if (r["loai_viec"] or "") in VIEC_THAT]
            xong_ky = con.execute(
                "SELECT COUNT(*) FROM trang_thai_viec WHERE trang_thai='xong' AND cap_nhat >= ?",
                [tu + " 00:00:00"]).fetchone()[0]
            # Việc mới theo gom nhóm Viber trong kỳ
            dem_moi: dict[str, int] = {}
            for r in moi:
                if r["ten_du_an"]:
                    dem_moi[r["ten_du_an"]] = dem_moi.get(r["ten_du_an"], 0) + 1
            ky_info = {
                "ky": ky, "nhan": nhan, "tu_ngay": tu, "den_ngay": hn, "so_ngay": so_ngay,
                "viec_moi": len(moi), "viec_moi_that": len(moi_that), "da_xong": xong_ky,
                "moi_theo_du_an": sorted(
                    ({"ten": k, "so": v} for k, v in dem_moi.items()), key=lambda x: -x["so"])[:8],
            }

        return {
            "hom_nay": hn,
            "ky": ky_info,
            "tong_quan": tong_quan,
            "theo_du_an": theo_du_an,
            "theo_nguoi_nhan": theo_nguoi_nhan,
            "theo_nguoi_giao": theo_nguoi_giao,
            "top_nhom": top_nhom,
            "qua_han_ds": [_rut(r) for r in qua_han_ds[:20]],
            "sap_han_ds": [_rut(r) for r in sap_han_ds[:20]],
            "mau_thuan": mau_thuan.ra_soat(),   # ⑥ lớp cấu trúc (nhanh)
        }
    finally:
        con.close()


def _van_ban(d: dict) -> str:
    """Gói số liệu thành văn bản gọn để đưa cho Qwen tóm tắt."""
    tq = d["tong_quan"]
    dong = [f"Hôm nay: {d['hom_nay']}"]
    if d.get("ky"):
        k = d["ky"]
        dong.append(f"Kỳ báo cáo: {k['nhan']} ({k['tu_ngay']} → {k['den_ngay']}) — "
                    f"việc mới: {k['viec_moi']} (việc-thật {k['viec_moi_that']}), đã xong: {k['da_xong']}")
        if k["moi_theo_du_an"]:
            dong.append("Việc mới theo gom nhóm Viber: " + "; ".join(
                f"{x['ten']}={x['so']}" for x in k["moi_theo_du_an"][:6]))
    dong += [
        f"Việc đang mở: {tq['tong_mo']} (việc-thật: {tq['viec_that_mo']}, khẩn cao: {tq['khan_cao']})",
        f"Quá hạn: {tq['qua_han']}; đến hạn hôm nay: {tq['han_hom_nay']}; "
        f"sắp đến hạn ({SAP_HAN_NGAY} ngày): {tq['sap_han']}; đã xong 7 ngày: {tq['xong_7ngay']}",
    ]
    if d["theo_du_an"]:
        dong.append("Theo gom nhóm Viber: " + "; ".join(
            f"{x['ten']} ({x['mo']} mở, {x['qua_han']} quá hạn)" for x in d["theo_du_an"][:6]))
    if d["theo_nguoi_nhan"]:
        dong.append("Người đang nhận nhiều việc: " + ", ".join(
            f"{x['ten']}={x['so']}" for x in d["theo_nguoi_nhan"][:6]))
    if d["qua_han_ds"]:
        dong.append("Một số việc quá hạn: " + " | ".join(
            f"{(x['viec'] or '')[:60]} (hạn {x['han_ngay']}, nhóm {x['ten_chat']})"
            for x in d["qua_han_ds"][:6]))
    return "\n".join(dong)


def tom_tat_ai(ky: str | None = None) -> dict:
    """Qwen viết đoạn tóm tắt điều hành ngắn. Trả {tra_loi} hoặc {loi}."""
    d = tong_hop(ky)
    if d["tong_quan"]["tong_mo"] == 0 and not (d.get("ky") and d["ky"]["viec_moi"]):
        return {"tra_loi": "Hiện không có việc nào đang mở.", "so_viec": 0}
    bao_ky = f" cho {d['ky']['nhan']}" if d.get("ky") else ""
    he_thong = (
        f"Bạn là trợ lý điều hành. Dưới đây là SỐ LIỆU công việc tổng hợp{bao_ky}. "
        "Hãy viết một đoạn TÓM TẮT ĐIỀU HÀNH bằng tiếng Việt, tối đa 6-7 câu: "
        "nêu bức tranh chung (nếu có kỳ: nhắc việc mới/đã xong trong kỳ), điểm nóng cần ưu tiên "
        "(quá hạn/khẩn), và 1-2 khuyến nghị hành động. Chỉ dựa trên số liệu, KHÔNG bịa thêm con số."
    )
    nguoi = f"SỐ LIỆU:\n{_van_ban(d)}\n\nTÓM TẮT ĐIỀU HÀNH:"
    kq = hoi_dap.goi_ai(he_thong, nguoi, num_predict=400, timeout=180)
    if kq.get("loi"):
        return {"tra_loi": "", "loi": kq["loi"]}
    return {"tra_loi": kq["tra_loi"]}


if __name__ == "__main__":
    import json as _j
    print(_j.dumps(tong_hop(), ensure_ascii=False, indent=2))
