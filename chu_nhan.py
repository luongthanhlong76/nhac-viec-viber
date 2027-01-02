"""Danh tính CHỦ MÁY — để nhận ra tin nhắn nhờ việc đích danh chủ máy.

Tổng quát cho mọi người cài, KHÔNG gắn cứng tên "Long":
- `handle`  : tên tài khoản Viber (dùng khi @tag). TỰ DÒ từ `viberdb info` nếu để trống.
- `ten_goi` : cách người ta hay gọi tên chủ máy ("Long", "sếp Long", "Tuấn"…) — chủ máy tự khai
              trong cau-hinh.json; dùng dựng mẫu "anh/chị/sếp <tên>" và "<tên> ơi".

Tín hiệu "trả lời tin mình gửi" và "từ khoá việc" không phụ thuộc tên nên không ở đây.
"""
from __future__ import annotations

import functools
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import chung

THU_MUC = Path(__file__).resolve().parent
CAU_HINH = THU_MUC / "cau-hinh.json"

# Từ xưng hô đứng TRƯỚC tên, và từ gọi đứng SAU tên — để bắt "anh Long", "Long ơi".
_XUNG_HO = ("anh", "chị", "chi", "em", "a", "c", "sếp", "sep", "bác", "bac", "chú", "chu")
_GOI_SAU = ("ơi", "oi", "ei")

SO_NGAY_MAC_DINH = 14
DIEM_TOI_THIEU_MAC_DINH = 6
GIU_MODEL_GIAY_MAC_DINH = 60   # giữ model Qwen trong RAM bao lâu sau khi dùng (0 = nhả ngay)
QUET_MOI_GIAY_MAC_DINH = 120   # tiến trình nền quét Viber mỗi ngần này giây
WEB_LAM_MOI_GIAY_MAC_DINH = 20  # trang web tự gọi lại dữ liệu mỗi ngần này giây
GOM_PHUT_MAC_DINH = 15         # gộp tin chat 1-1 cách nhau ≤ ngần này phút thành 1 việc
LAY_TAT_CA_MAC_DINH = False     # True = lấy MỌI tin của mọi người mọi nhóm (không lọc, không AI)


@dataclass(frozen=True)
class ChuNhan:
    """Chủ máy: handle (để @tag) + mẫu nhận biết gọi tên."""

    handle: str
    goi_ten: re.Pattern[str] | None

    def bi_tag(self, text_thuong: str) -> bool:
        """text_thuong: nội dung đã .lower(). True nếu có @tag handle chủ máy."""
        return bool(self.handle) and self.handle in text_thuong

    def bi_goi_ten(self, noi_dung_goc: str) -> bool:
        return self.goi_ten is not None and self.goi_ten.search(noi_dung_goc) is not None


def _mau_goi_ten(ten_goi: list[str]) -> re.Pattern[str] | None:
    """Dựng mẫu: '(anh|chị|sếp…) <tên>' hoặc '<tên> (ơi|oi)'. Rỗng → None."""
    tens = [re.escape(t.strip()) for t in ten_goi if t and t.strip()]
    if not tens:
        return None
    ten = "(?:" + "|".join(tens) + ")"
    xung = "(?:" + "|".join(_XUNG_HO) + ")"
    sau = "(?:" + "|".join(_GOI_SAU) + ")"
    return re.compile(rf"(?:\b{xung}\s+{ten}\b|\b{ten}\s+{sau}\b)", re.IGNORECASE)


def _do_handle() -> str:
    """Tự dò handle tài khoản mặc định từ `viberdb info`. Lỗi → chuỗi rỗng."""
    try:
        out = subprocess.run(
            chung._lenh(["info"]), capture_output=True, text=True,
            env=chung._MOI_TRUONG, timeout=30,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    dong_mac_dinh = ""
    for dong in out.splitlines():
        if dong.startswith("account") and "default=true" in dong:
            dong_mac_dinh = dong
            break
        if dong.startswith("account") and not dong_mac_dinh:
            dong_mac_dinh = dong  # dự phòng: account đầu tiên
    if not dong_mac_dinh:
        return ""
    phan = dong_mac_dinh.split(":", 1)[1].split()  # [phone, handle, ...]
    return phan[1].lower() if len(phan) >= 2 else ""


def nap_cau_hinh() -> dict:
    """Đọc cau-hinh.json (nếu có). Thiếu file → mặc định rỗng."""
    if CAU_HINH.exists():
        try:
            return json.loads(CAU_HINH.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    return {}


def doc_chu_nhan() -> ChuNhan:
    """Danh tính chủ máy: handle từ config, trống thì tự dò; tên gọi từ config."""
    ch = nap_cau_hinh()
    handle = (ch.get("handle") or "").strip().lower() or _do_handle()
    ten_goi = ch.get("ten_goi") or []
    if isinstance(ten_goi, str):
        ten_goi = [ten_goi]
    return ChuNhan(handle=handle, goi_ten=_mau_goi_ten(ten_goi))


@functools.lru_cache(maxsize=1)
def mo_ta_chu() -> str:
    """Mô tả chủ máy cho prompt AI — tổng quát, lấy từ config/handle tự dò."""
    ch = nap_cau_hinh()
    tens = ch.get("ten_goi") or []
    if isinstance(tens, str):
        tens = [tens]
    tens = [t.strip() for t in tens if t and t.strip()]
    handle = (ch.get("handle") or "").strip().lower() or _do_handle()
    phan: list[str] = []
    if tens:
        phan.append("tên gọi: " + ", ".join(tens))
    if handle:
        phan.append(f"tài khoản @{handle}")
    return "chủ máy (" + "; ".join(phan) + ")" if phan else "chủ máy này"


def so_ngay() -> int:
    return int(nap_cau_hinh().get("so_ngay", SO_NGAY_MAC_DINH))


def diem_toi_thieu() -> int:
    return int(nap_cau_hinh().get("diem_toi_thieu", DIEM_TOI_THIEU_MAC_DINH))


def quet_moi_giay() -> int:
    return max(15, int(nap_cau_hinh().get("quet_moi_giay", QUET_MOI_GIAY_MAC_DINH)))


def web_lam_moi_giay() -> int:
    return max(5, int(nap_cau_hinh().get("web_lam_moi_giay", WEB_LAM_MOI_GIAY_MAC_DINH)))


def giu_model_giay() -> int:
    """Thời gian giữ model Qwen trong RAM sau mỗi lần dùng (giây). 0 = nhả ngay.
    Ngắn → nhẹ RAM khi rảnh nhưng lần gọi sau phải nạp lại; dài → ngốn RAM lâu hơn."""
    return max(0, int(nap_cau_hinh().get("giu_model_giay", GIU_MODEL_GIAY_MAC_DINH)))


def gom_phut() -> int:
    """Cửa sổ gộp tin chat 1-1 (phút). Tối thiểu 1, tối đa 240 (4 giờ)."""
    return min(240, max(1, int(nap_cau_hinh().get("gom_phut", GOM_PHUT_MAC_DINH))))


def lay_tat_ca() -> bool:
    """True = lấy mọi tin của mọi người ở mọi nhóm (gom theo người gửi, không lọc/không AI)."""
    return bool(nap_cau_hinh().get("lay_tat_ca", LAY_TAT_CA_MAC_DINH))


def ghi_cau_hinh(data: dict) -> None:
    """Ghi cau-hinh.json (các mục cấu hình, KHÔNG bao gồm mật khẩu).

    Nhận dict từ trang web; chỉ giữ các khoá hợp lệ, ép kiểu an toàn.
    """
    ten_goi = data.get("ten_goi") or []
    if isinstance(ten_goi, str):
        ten_goi = [t.strip() for t in ten_goi.split(",")]
    ten_goi = [str(t).strip() for t in ten_goi if str(t).strip()]

    sach = {
        "handle": str(data.get("handle", "")).strip().lower(),
        "ten_goi": ten_goi,
        "so_ngay": max(1, int(data.get("so_ngay", SO_NGAY_MAC_DINH))),
        "diem_toi_thieu": max(1, int(data.get("diem_toi_thieu", DIEM_TOI_THIEU_MAC_DINH))),
        "quet_moi_giay": max(15, int(data.get("quet_moi_giay", QUET_MOI_GIAY_MAC_DINH))),
        "web_lam_moi_giay": max(5, int(data.get("web_lam_moi_giay", WEB_LAM_MOI_GIAY_MAC_DINH))),
        "gom_phut": min(240, max(1, int(data.get("gom_phut", GOM_PHUT_MAC_DINH)))),
        "giu_model_giay": max(0, int(data.get("giu_model_giay", GIU_MODEL_GIAY_MAC_DINH))),
        "lay_tat_ca": bool(data.get("lay_tat_ca", LAY_TAT_CA_MAC_DINH)),
    }
    CAU_HINH.write_text(
        json.dumps(sach, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    mo_ta_chu.cache_clear()  # cấu hình đổi → bỏ cache mô tả chủ máy
