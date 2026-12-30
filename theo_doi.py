"""Tiến trình NỀN: canh tệp Viber đổi là quét NGAY (gần như tức thì).

Thay vì chỉ quét theo giờ cứng, tiến trình theo dõi THỜI ĐIỂM SỬA của tệp cơ sở
dữ liệu Viber (`viber.db` và các tệp `-wal` đi kèm). Viber vừa ghi tin mới là mốc
này đổi → quét ngay trong vài giây. Vẫn giữ một nhịp quét ĐỊNH KỲ làm dự phòng
(cau-hinh.json → quet_moi_giay) phòng khi không tìm được tệp hoặc lỡ một thay đổi.

Mỗi lần quét: nạp tin mới → lọc → AI bóc việc (tin nhóm) → gửi mail (nếu bật).
Kiểm mốc tệp rất nhẹ (chỉ `stat`, không giải mã gì) nên canh dày vẫn không tốn máy.

    python theo_doi.py               # backend trong VIBER_BACKEND (mặc định ollama)

An toàn chạy liên tục: phan_tich chỉ xử lý tin CHƯA bóc. Dừng bằng Ctrl+C.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import chu_nhan as cn

THU_MUC = Path(__file__).resolve().parent
PY = sys.executable
BACKEND = os.environ.get("VIBER_BACKEND", "ollama")
MODEL = os.environ.get("VIBER_MODEL") or (
    (THU_MUC / ".model").read_text().strip() if (THU_MUC / ".model").exists() else "qwen2.5:14b"
)

KIEM_GIAY = 5      # kiểm mốc tệp mỗi ngần này giây (chỉ stat — rất nhẹ)
CHO_GHI_XONG = 2   # thấy tệp đổi, đợi chút cho Viber ghi xong rồi mới quét


def _thu_muc_viber() -> Path | None:
    """Thư mục dữ liệu Viber Desktop theo hệ điều hành."""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "ViberPC"
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", str(Path.home()))) / "ViberPC"
    return None


def _tep_canh() -> list[Path]:
    """Các tệp cần canh: viber.db/data.db và các sidecar -wal/-shm của chúng."""
    goc = _thu_muc_viber()
    if not goc or not goc.exists():
        return []
    tep: list[Path] = []
    for ten in ("viber.db", "data.db"):
        for p in goc.glob(f"*/{ten}"):
            tep.append(p)
            for hau in ("-wal", "-shm"):
                phu = p.with_name(p.name + hau)
                if phu.exists():
                    tep.append(phu)
    return tep


def _moc_doi() -> float:
    """Mốc sửa MỚI NHẤT trong các tệp Viber (0.0 nếu không tìm thấy tệp nào)."""
    moc = 0.0
    for p in _tep_canh():
        try:
            moc = max(moc, p.stat().st_mtime)
        except OSError:
            pass
    return moc


def _chay(args: list[str]) -> None:
    """Chạy một bước; nuốt lỗi để vòng lặp không chết vì một lần trục trặc."""
    try:
        subprocess.run([PY, *args], cwd=THU_MUC, timeout=1800)
    except (OSError, subprocess.SubprocessError) as loi:
        print(f"  (bỏ qua lỗi {args[0]}: {type(loi).__name__})", flush=True)


def mot_vong() -> None:
    ngay = str(cn.so_ngay())
    diem = str(cn.diem_toi_thieu())
    _chay(["nap.py"])
    _chay(["loc.py", "--ngay", ngay, "--xem", "0"])
    _chay(["phan_tich.py", "--backend", BACKEND, "--model", MODEL, "--diem", diem, "--xem", "0"])
    _chay(["gui_mail.py"])


def main() -> None:
    co_tep = bool(_tep_canh())
    kieu = "canh tệp Viber đổi là quét ngay" if co_tep else "KHÔNG thấy tệp Viber — chỉ quét định kỳ"
    print(f"Theo dõi Viber — {kieu}; dự phòng mỗi {cn.quet_moi_giay()}s "
          f"(backend {BACKEND}). Ctrl+C để dừng.", flush=True)

    print(f"[{time.strftime('%F %T')}] quét lần đầu…", flush=True)
    mot_vong()
    moc_cu = _moc_doi()
    lan_quet = time.monotonic()

    try:
        while True:
            time.sleep(KIEM_GIAY)
            moc = _moc_doi()
            tep_doi = moc > moc_cu
            den_ky = time.monotonic() - lan_quet >= cn.quet_moi_giay()
            if not (tep_doi or den_ky):
                continue
            if tep_doi:
                time.sleep(CHO_GHI_XONG)  # đợi Viber ghi xong rồi mới đọc
                ly_do = "tệp Viber vừa đổi"
            else:
                ly_do = "đến nhịp định kỳ"
            print(f"[{time.strftime('%F %T')}] quét ({ly_do})…", flush=True)
            mot_vong()
            moc_cu = _moc_doi()  # lấy lại SAU khi quét để khỏi tự kích hoạt bởi chính mình
            lan_quet = time.monotonic()
    except KeyboardInterrupt:
        print("\nĐã dừng theo dõi.", flush=True)


if __name__ == "__main__":
    main()
