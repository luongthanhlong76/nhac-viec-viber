"""Tín hiệu nhận biết „việc cần nhắc" trong một tin nhắn Viber.

Tách riêng để dễ tinh chỉnh: từ khoá việc và hàm chấm điểm một tin.
Danh tính chủ máy (handle @tag, cách gọi tên) nằm ở `chu_nhan.ChuNhan` và được
TRUYỀN VÀO — module này KHÔNG gắn cứng tên ai, dùng được cho mọi người cài.
KHÔNG đụng tới DB ở đây — chỉ thuần logic văn bản.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass

from chu_nhan import ChuNhan

# --- Từ khoá việc (trọng số) --------------------------------------------------
# Mạnh: gần như chắc là nhờ/giao việc.
TU_MANH = (
    "nhờ", "giúp", "deadline", "hạn chót", "gấp", "duyệt", "phê duyệt",
    "xử lý", "hoàn thành", "nộp", "báo cáo", "báo giá", "chốt", "triển khai",
    "cần gấp", "ưu tiên", "xong trước", "kịp",
)
# Vừa: hay đi kèm việc nhưng cũng dùng trong nói chuyện thường.
TU_VUA = (
    "gửi", "check", "kiểm tra", "xem giúp", "xem hộ", "cần", "cập nhật",
    "confirm", "xác nhận", "phản hồi", "trả lời", "làm giúp", "hạn",
    "khi nào xong", "tiến độ", "update",
)


@dataclass(frozen=True)
class KetQua:
    """Kết quả chấm điểm một tin."""

    diem: int
    ly_do: tuple[str, ...]

    @property
    def la_ung_vien(self) -> bool:
        return self.diem >= NGUONG


# Điểm tối thiểu để coi là ứng viên việc.
NGUONG = 4

# Chat 1-1 (riêng): ai nhắn riêng cho mình thì gần như đều cần trả lời → cộng đủ điểm
# để luôn đưa vào cho AI xét (AI sẽ loại những tin chỉ là xã giao). Bằng ngưỡng lên bảng.
DIEM_CHAT_RIENG = 6
# KHÔNG phụ thuộc độ dài: mọi tin chat riêng có chữ (>=1 ký tự) đều đưa lên bảng.
DAI_TOI_THIEU_CHAT_RIENG = 1


def _bo_dau_thap(s: str) -> str:
    """Chữ thường, giữ nguyên tiếng Việt (lower() đã xử lý dấu đúng)."""
    return unicodedata.normalize("NFC", s).lower()


def cham_diem(
    noi_dung: str | None,
    *,
    gui_di: bool,
    tra_loi_minh: bool,
    chu_nhan: ChuNhan,
    chat_rieng: bool = False,
    co_dau_hoi: bool | None = None,
) -> KetQua:
    """Chấm điểm một tin nhắn NHẬN ĐƯỢC.

    - noi_dung: nội dung text (có thể None).
    - gui_di: True nếu chủ máy là người gửi (những tin này không phải việc nhờ mình).
    - tra_loi_minh: True nếu tin này trả lời/đáp một tin do chủ máy gửi.
    - chu_nhan: danh tính chủ máy (handle @tag + mẫu gọi tên) — tổng quát, không gắn cứng.
    - chat_rieng: True nếu là chat 1-1 → ai nhắn riêng gần như đều cần trả lời, luôn đưa vào.
    - co_dau_hoi: nếu None thì tự suy từ nội dung.
    """
    if gui_di or not noi_dung:
        return KetQua(0, ())

    text = _bo_dau_thap(noi_dung)
    diem = 0
    ly_do: list[str] = []

    # Chat riêng (đủ dài): nhắn trực tiếp cho mình → coi như đã nhắm vào mình.
    if chat_rieng and len(noi_dung.strip()) >= DAI_TOI_THIEU_CHAT_RIENG:
        diem += DIEM_CHAT_RIENG
        ly_do.append("chat riêng (cần trả lời)")

    # Gọi đích danh chủ máy → tín hiệu mạnh nhất.
    if chu_nhan.bi_tag(text):
        diem += 4
        ly_do.append(f"tag @{chu_nhan.handle}")
    elif chu_nhan.bi_goi_ten(noi_dung):
        diem += 4
        ly_do.append("gọi tên chủ máy")

    # Trả lời tin của chủ máy.
    if tra_loi_minh:
        diem += 3
        ly_do.append("trả lời tin của mình")

    # Từ khoá việc.
    manh = [t for t in TU_MANH if t in text]
    if manh:
        diem += 3
        ly_do.append("từ mạnh: " + ", ".join(manh[:3]))
    vua = [t for t in TU_VUA if t in text]
    if vua:
        diem += 2
        ly_do.append("từ vừa: " + ", ".join(vua[:3]))

    # Câu hỏi.
    hoi = ("?" in noi_dung) if co_dau_hoi is None else co_dau_hoi
    if hoi:
        diem += 1
        ly_do.append("câu hỏi")

    return KetQua(diem, tuple(ly_do))
