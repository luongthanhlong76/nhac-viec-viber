"""Tiện ích chung: chạy viberdb đọc lịch sử Viber, bảo đảm KHÔNG gửi dữ liệu ra ngoài.

- macOS: bọc bằng sandbox-exec (deny network*) — dù công cụ có muốn gửi cũng không gửi được.
- Windows: không có sandbox-exec; thay bằng tắt kiểm tra cập nhật của viberdb (biến môi trường
  VIBERDB_NO_UPDATE_CHECK) — đó là kết nối ra ngoài duy nhất của viberdb; nó chỉ đọc file local.
  Viber trên Windows lưu ở %APPDATA%\\ViberPC (viberdb mặc định ~/.ViberPC nên phải chỉ --profile).

viberdb chỉ ĐỌC file local, không sửa gì.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

THU_MUC = Path(__file__).resolve().parent
_WIN = sys.platform == "win32"
_MAC = sys.platform == "darwin"
VIBERDB = THU_MUC / "bin" / ("viberdb.exe" if _WIN else "viberdb")

# Hộp cát macOS: cho phép mọi thứ TRỪ mạng. viberdb chỉ đọc file nên không cần mạng.
_SANDBOX = "(version 1)(allow default)(deny network*)"

# Tắt mọi kết nối ra ngoài của viberdb (kiểm tra bản mới) — giữ dữ liệu trong máy.
_MOI_TRUONG = {**os.environ, "VIBERDB_NO_UPDATE_CHECK": "1"}


def _lenh(args: list[str]) -> list[str]:
    if _MAC:  # bọc hộp cát chặn mạng; viberdb tự dò profile ở ~/Library/Application Support/ViberPC
        return ["sandbox-exec", "-p", _SANDBOX, str(VIBERDB), *args]
    base = [str(VIBERDB)]
    if _WIN:  # Viber Desktop Windows: %APPDATA%\ViberPC
        base += ["--profile", str(Path(os.environ.get("APPDATA", str(Path.home()))) / "ViberPC")]
    return [*base, *args]


def chay_json(args: list[str]) -> Iterator[dict]:
    """Chạy một lệnh viberdb với --format json, trả về từng dòng JSON đã phân tích.

    Dòng cảnh báo (không phải JSON) trên stdout được bỏ qua; stderr để nguyên.
    """
    proc = subprocess.Popen(
        _lenh([*args, "--format", "json"]),
        stdout=subprocess.PIPE,
        text=True,
        env=_MOI_TRUONG,
    )
    assert proc.stdout is not None
    for dong in proc.stdout:
        dong = dong.strip()
        if not dong or not dong.startswith("{"):
            continue
        try:
            yield json.loads(dong)
        except json.JSONDecodeError:
            continue
    proc.wait()
    if proc.returncode not in (0, None):
        raise RuntimeError(f"viberdb lỗi (mã {proc.returncode}): {' '.join(args)}")
