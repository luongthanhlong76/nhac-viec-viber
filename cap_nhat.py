"""Tự cập nhật — web dò bản mới trên Drive công khai, cho người dùng bấm cập nhật.

Cách hoạt động:
  • Trên Drive (công khai) có 2 file cố định:
      - phien-ban.json  : {"ma": <số>, "ten": "...", "ghi_chu": "...", "tai_ve": "<URL zip>"}
      - nhac-viec-viber.zip : gói mã nguồn mới (cấu trúc nhac-viec-viber/Mac|Windows/...)
  • App đọc phien-ban.json. Nếu ma trên Drive > ma máy (file PHIEN_BAN) → có bản mới.
  • Người dùng bấm "Cập nhật" → tải zip → chép đè mã nguồn (GIỮ NGUYÊN db.sqlite,
    cau-hinh.json, .model, .venv) → khởi động lại.

KHÔNG gửi gì ra ngoài: chỉ TẢI VỀ từ Drive. Dữ liệu Viber vẫn ở máy.
"""
from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

THU_MUC = Path(__file__).resolve().parent
TEP_PHIEN_BAN = THU_MUC / "PHIEN_BAN"

# Manifest cố định (GitHub, công khai). Số version + đường tải nằm trong file này.
# Đổi host sau này chỉ cần sửa URL này.
MANIFEST_URL = (
    "https://raw.githubusercontent.com/"
    "luongthanhlong76/nhac-viec-viber/main/phien-ban.json"
)

_MAC = sys.platform == "darwin"
_WIN = sys.platform == "win32"
_CHO = 20  # giây timeout mạng


def _tai(url: str, cho: int = _CHO) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "nhac-viec-viber"})
    with urllib.request.urlopen(req, timeout=cho) as r:
        return r.read()


def doc_phien_ban_may() -> dict:
    """Phiên bản đang cài ở máy (file PHIEN_BAN). Thiếu/hỏng → coi như ma=0."""
    try:
        d = json.loads(TEP_PHIEN_BAN.read_text(encoding="utf-8"))
        return {"ma": int(d.get("ma", 0)), "ten": str(d.get("ten", "?"))}
    except Exception:
        return {"ma": 0, "ten": "?"}


def kiem_tra() -> dict:
    """Hỏi Drive xem có bản mới không. Không raise ra ngoài — lỗi mạng → báo gọn."""
    may = doc_phien_ban_may()
    try:
        xa = json.loads(_tai(MANIFEST_URL).decode("utf-8"))
    except Exception as loi:
        return {"ok": False, "loi": f"{type(loi).__name__}", "ten_may": may["ten"]}
    ma_xa = int(xa.get("ma", 0))
    return {
        "ok": True,
        "co_ban_moi": ma_xa > may["ma"],
        "ten_may": may["ten"],
        "ten_moi": str(xa.get("ten", "?")),
        "ghi_chu": str(xa.get("ghi_chu", "")),
    }


def _thu_muc_nen() -> str:
    """Trong zip, chép thư mục đúng nền của máy này."""
    return "Windows" if _WIN else "Mac"


def cap_nhat() -> dict:
    """Tải gói mới, chép đè mã nguồn, giữ nguyên dữ liệu. Trả {ok, ten} hoặc {ok:False, loi}."""
    try:
        xa = json.loads(_tai(MANIFEST_URL).decode("utf-8"))
    except Exception as loi:
        return {"ok": False, "loi": f"Không đọc được bản mới: {type(loi).__name__}"}

    url_zip = str(xa.get("tai_ve", "")).strip()
    if not url_zip:
        return {"ok": False, "loi": "Thiếu đường tải trong phien-ban.json"}

    try:
        raw = _tai(url_zip, cho=120)
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except Exception as loi:
        return {"ok": False, "loi": f"Tải gói lỗi: {type(loi).__name__}"}

    nen = _thu_muc_nen()
    # Tiền tố trong zip: "nhac-viec-viber/<Mac|Windows>/"
    goc = None
    for ten in zf.namelist():
        phan = ten.split("/")
        if len(phan) >= 2 and phan[1] == nen:
            goc = f"{phan[0]}/{nen}/"
            break
    if not goc:
        return {"ok": False, "loi": f"Gói không có thư mục {nen}/"}

    with tempfile.TemporaryDirectory() as tmp:
        tmp_p = Path(tmp)
        zf.extractall(tmp_p)
        nguon = tmp_p / goc.rstrip("/")
        if not nguon.is_dir():
            return {"ok": False, "loi": "Giải nén lỗi (không thấy thư mục nguồn)"}
        # Chép đè TẤT CẢ file mã nguồn vào thư mục đang chạy. Dữ liệu (db.sqlite,
        # cau-hinh.json, .model, .venv) KHÔNG có trong gói nên được giữ nguyên.
        for p in nguon.rglob("*"):
            dich = THU_MUC / p.relative_to(nguon)
            if p.is_dir():
                dich.mkdir(parents=True, exist_ok=True)
            else:
                dich.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, dich)
                # giữ cờ thực thi cho script/binary
                try:
                    dich.chmod(p.stat().st_mode)
                except Exception:
                    pass

    moi = doc_phien_ban_may()
    _hen_khoi_dong_lai()
    return {"ok": True, "ten": moi["ten"]}


def _hen_khoi_dong_lai() -> None:
    """Sau khi chép xong, khởi động lại tiến trình nền để nạp mã mới.

    Chạy tiến trình RỜI (detached) ngủ 2s rồi restart — để kịp trả lời trình duyệt
    trước khi web server tự tắt. Chỉ làm trên Mac (launchd); Windows báo người dùng
    tự mở lại Chay-Windows.bat.
    """
    if not _MAC:
        return
    import os

    uid = os.getuid()
    lenh = (
        "sleep 2; "
        f"launchctl kickstart -k gui/{uid}/com.viber-nhac-viec.bang; "
        f"launchctl kickstart -k gui/{uid}/com.viber-nhac-viec.theodoi"
    )
    try:
        subprocess.Popen(
            ["/bin/sh", "-c", lenh],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except Exception:
        pass


if __name__ == "__main__":
    import pprint

    pprint.pp(kiem_tra())
