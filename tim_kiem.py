"""Tìm kiếm toàn văn tin nhắn bằng FTS5 (trigram) — nhanh, có xếp hạng.

Dùng FTS5 EXTERNAL CONTENT trỏ vào bảng `tin` (không nhân đôi dữ liệu) + trigger
tự đồng bộ khi nạp/sửa/xoá tin. Tokenizer `trigram`: tìm chuỗi con như LIKE
nhưng có chỉ mục → nhanh, hợp tiếng Việt (không lệ thuộc dấu cách).
"""
from __future__ import annotations

import sqlite3
import unicodedata

MIN_TRIGRAM = 3   # trigram cần ≥3 ký tự; ngắn hơn → quay về LIKE

# đ/Đ là chữ riêng (không bị NFD tách) nên phải ánh xạ tay → d.
_DU = str.maketrans("đĐ", "dd")


def bo_dau(s: str) -> str:
    """Chuẩn hoá để TÌM KHÔNG DẤU: bỏ dấu tiếng Việt (cả đ→d) + thường hoá.

    Gõ 'hop dong' khớp 'Hợp Đồng'. Giữ nguyên bản gốc để hiển thị; chuỗi này
    chỉ dùng cho chỉ mục/tìm kiếm."""
    if not s:
        return ""
    s = s.translate(_DU)
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return s.lower()


def dam_bao(con: sqlite3.Connection) -> None:
    """Tạo bảng FTS + trigger nếu chưa có; dựng chỉ mục một lần khi mới tạo.

    LƯU Ý: với FTS external-content, COUNT(*) FROM tim_tin đọc từ bảng `tin`
    (không phản ánh chỉ mục), nên KHÔNG dùng nó để biết đã dựng hay chưa —
    thay vào đó kiểm tra bảng ảo đã tồn tại từ trước hay chưa."""
    da_co = con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='tim_tin'"
    ).fetchone()
    con.executescript(
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS tim_tin USING fts5(
            noi_dung, nguoi_gui,
            content='tin', content_rowid='rowid',
            tokenize='trigram'
        );
        CREATE TRIGGER IF NOT EXISTS tin_fts_ai AFTER INSERT ON tin BEGIN
            INSERT INTO tim_tin(rowid, noi_dung, nguoi_gui)
            VALUES (new.rowid, new.noi_dung, new.nguoi_gui);
        END;
        CREATE TRIGGER IF NOT EXISTS tin_fts_ad AFTER DELETE ON tin BEGIN
            INSERT INTO tim_tin(tim_tin, rowid, noi_dung, nguoi_gui)
            VALUES ('delete', old.rowid, old.noi_dung, old.nguoi_gui);
        END;
        CREATE TRIGGER IF NOT EXISTS tin_fts_au AFTER UPDATE ON tin BEGIN
            INSERT INTO tim_tin(tim_tin, rowid, noi_dung, nguoi_gui)
            VALUES ('delete', old.rowid, old.noi_dung, old.nguoi_gui);
            INSERT INTO tim_tin(rowid, noi_dung, nguoi_gui)
            VALUES (new.rowid, new.noi_dung, new.nguoi_gui);
        END;
        """
    )
    # Mới tạo bảng ảo lần đầu → dựng chỉ mục từ toàn bộ tin hiện có.
    if not da_co:
        con.execute("INSERT INTO tim_tin(tim_tin) VALUES('rebuild')")

    # --- Chỉ mục TÌM KHÔNG DẤU: cột tin.no_dau + FTS tim_kd (external content) ---
    cols = [r[1] for r in con.execute("PRAGMA table_info(tin)").fetchall()]
    if "no_dau" not in cols:
        con.execute("ALTER TABLE tin ADD COLUMN no_dau TEXT")
    # Backfill bản không dấu cho tin còn thiếu (một lần; lần sau WHERE khớp 0 dòng).
    # Chạy TRƯỚC khi tạo trigger tim_kd để không đụng chỉ mục khi nội dung chưa sẵn.
    con.create_function("bo_dau", 1, bo_dau, deterministic=True)
    con.execute(
        "UPDATE tin SET no_dau = bo_dau(COALESCE(noi_dung,'')||' '||COALESCE(nguoi_gui,'')) "
        "WHERE no_dau IS NULL"
    )
    da_co_kd = con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='tim_kd'"
    ).fetchone()
    con.executescript(
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS tim_kd USING fts5(
            no_dau, content='tin', content_rowid='rowid', tokenize='trigram'
        );
        CREATE TRIGGER IF NOT EXISTS tin_kd_ai AFTER INSERT ON tin BEGIN
            INSERT INTO tim_kd(rowid, no_dau) VALUES (new.rowid, new.no_dau);
        END;
        CREATE TRIGGER IF NOT EXISTS tin_kd_ad AFTER DELETE ON tin BEGIN
            INSERT INTO tim_kd(tim_kd, rowid, no_dau) VALUES ('delete', old.rowid, old.no_dau);
        END;
        CREATE TRIGGER IF NOT EXISTS tin_kd_au AFTER UPDATE ON tin BEGIN
            INSERT INTO tim_kd(tim_kd, rowid, no_dau) VALUES ('delete', old.rowid, old.no_dau);
            INSERT INTO tim_kd(rowid, no_dau) VALUES (new.rowid, new.no_dau);
        END;
        """
    )
    if not da_co_kd:
        con.execute("INSERT INTO tim_kd(tim_kd) VALUES('rebuild')")
    con.commit()


def dung_lai(con: sqlite3.Connection) -> None:
    """Dựng lại chỉ mục từ đầu (khi nghi chỉ mục hỏng/thiếu)."""
    con.execute("INSERT INTO tim_tin(tim_tin) VALUES('rebuild')")
    con.commit()


def _match(q: str) -> str:
    """Biến câu tìm của người dùng thành truy vấn FTS5 khớp CHUỖI CON (cụm)."""
    return '"' + q.replace('"', '""') + '"'


def _match_kd(tu_khoa: str) -> str | None:
    """Chuẩn hoá (bỏ dấu) → truy vấn FTS5 khớp ĐÚNG CỤM LIỀN NHAU (chính xác).

    'thẻ tín dụng' → "the tin dung": tin phải chứa đúng chuỗi con liền đó
    (gồm cả dấu cách). KHÔNG tách âm tiết — tiếng Việt viết cách theo âm tiết nên
    tách ra sẽ khớp lung tung ('the'→'có thể', 'dung'→'nội dung'…). Không dấu vẫn
    giữ nhờ so trên cột chuẩn hoá. Trả None nếu <3 ký tự (trigram không chạy)."""
    chuan = bo_dau(tu_khoa).strip()
    if len(chuan) < MIN_TRIGRAM:
        return None
    return '"' + chuan.replace('"', '""') + '"'


# Loại media lọc được một mình (không cần từ khoá); 'text' quá rộng nên không tính.
LOAI_LOC_DU = {"photo", "video", "file", "link", "call"}


def _xay_loc(tu_khoa: str, so_ngay: int | None, nguoi: str, loai: str,
             tu_ngay: str, den_ngay: str):
    """Dựng phần FROM + WHERE DÙNG CHUNG cho tìm tin và gom nhóm.

    Trả (nguon, dieu_kien, tham, co_kw) — hoặc None nếu không có bộ lọc có nghĩa."""
    tu_khoa = (tu_khoa or "").strip()
    nguoi = (nguoi or "").strip()
    loai = (loai or "").strip()
    tu_ngay = (tu_ngay or "").strip()
    den_ngay = (den_ngay or "").strip()

    loai_du = loai in LOAI_LOC_DU or loai == "anh"
    if not (tu_khoa or nguoi or tu_ngay or den_ngay or loai_du):
        return None

    match_kd = _match_kd(tu_khoa) if tu_khoa else None
    co_kw = match_kd is not None
    dieu_kien = ["t.loai != 'service'"]
    tham: list = []

    if co_kw:
        nguon = "tim_kd f JOIN tin t ON t.rowid = f.rowid"
        dieu_kien.insert(0, "tim_kd MATCH ?")
        tham.append(match_kd)
    elif tu_khoa:
        nguon = "tin t"  # từ khoá <3 ký tự → LIKE trên bản không dấu
        dieu_kien.insert(0, "t.no_dau LIKE ?")
        tham.append(f"%{bo_dau(tu_khoa)}%")
    else:
        nguon = "tin t"  # không từ khoá → lọc thuần người/loại/ngày

    if nguoi:
        dieu_kien.append("lower(t.nguoi_gui) LIKE ?")
        tham.append(f"%{nguoi.lower()}%")
    if loai == "anh":
        dieu_kien.append("t.loai IN ('photo','video')")
    elif loai:
        dieu_kien.append("t.loai = ?")
        tham.append(loai)
    if tu_ngay:
        dieu_kien.append("t.thoi_gian >= ?")
        tham.append(tu_ngay)
    if den_ngay:
        dieu_kien.append("t.thoi_gian < date(?, '+1 day')")
        tham.append(den_ngay)
    if not tu_ngay and not den_ngay and so_ngay:
        dieu_kien.append("t.thoi_gian >= date('now', ?)")
        tham.append(f"-{so_ngay} days")
    return nguon, dieu_kien, tham, co_kw


def _doan_canh(noi_dung: str, tu_khoa: str, dai: int = 150, truoc: int = 45) -> str:
    """Đoạn trích CANH quanh chỗ khớp + đánh dấu «cụm» để client bôi vàng.

    bo_dau giữ nguyên độ dài ký tự (văn bản NFC) nên vị trí khớp trên bản không
    dấu = vị trí trên bản gốc → cắt đúng đoạn có dấu. Không khớp/bất thường → 150 đầu."""
    nd = noi_dung or ""
    q = bo_dau(tu_khoa).strip()
    if not q:
        return nd[:dai]
    chuan = bo_dau(nd)
    if len(chuan) != len(nd):
        return nd[:dai]
    pos = chuan.find(q)
    if pos < 0:
        return nd[:dai]
    bat = max(0, pos - truoc)
    het = min(len(nd), max(bat + dai, pos + len(q)))
    than = nd[bat:pos] + "«" + nd[pos:pos + len(q)] + "»" + nd[pos + len(q):het]
    return ("…" if bat > 0 else "") + than + ("…" if het < len(nd) else "")


def tim(con: sqlite3.Connection, tu_khoa: str, so_ngay: int | None = None,
        gioi_han: int = 80, nguoi: str = "", loai: str = "",
        tu_ngay: str = "", den_ngay: str = "", day_du: bool = False) -> list[dict]:
    """Tìm TIN NHẮN theo BẤT KỲ tổ hợp: từ khoá + người gửi + loại + khoảng ngày.
    Mỗi kết quả kèm đoạn trích canh đúng chỗ khớp (đánh dấu «cụm» để bôi vàng)."""
    loc = _xay_loc(tu_khoa, so_ngay, nguoi, loai, tu_ngay, den_ngay)
    if not loc:
        return []
    nguon, dieu_kien, tham, co_kw = loc
    sap = "ORDER BY rank, t.ts DESC" if co_kw else "ORDER BY t.ts DESC"
    sql = f"""
        SELECT t.chat_id, c.ten AS ten_chat, c.loai AS loai_chat,
               t.nguoi_gui, t.thoi_gian, t.token, t.gui_di, t.loai,
               t.noi_dung AS noi_full
        FROM {nguon}
        LEFT JOIN chat c ON c.chat_id = t.chat_id
        WHERE {' AND '.join(dieu_kien)}
        {sap}
        LIMIT ?
    """
    tkw = (tu_khoa or "").strip()
    ket = []
    for r in con.execute(sql, tham + [gioi_han]):
        d = dict(r)
        d["token"] = str(d["token"])
        full = d.pop("noi_full") or ""
        d["doan"] = full if day_du else _doan_canh(full, tkw)
        ket.append(d)
    return ket


def nhom_khop(con: sqlite3.Connection, tu_khoa: str, so_ngay: int | None = None,
              nguoi: str = "", loai: str = "", tu_ngay: str = "", den_ngay: str = "",
              gioi_han: int = 60) -> list[dict]:
    """Gom kết quả tìm theo NHÓM: mỗi nhóm + SỐ TIN KHỚP (đếm toàn bộ, không giới hạn 80).

    Cùng bộ lọc với tim() nên danh sách nhóm khớp hệt kết quả tin."""
    loc = _xay_loc(tu_khoa, so_ngay, nguoi, loai, tu_ngay, den_ngay)
    if not loc:
        return []
    nguon, dieu_kien, tham, _ = loc
    sql = f"""
        SELECT t.chat_id, c.ten AS ten_chat, c.loai AS loai_chat, COUNT(*) AS so_tin
        FROM {nguon}
        LEFT JOIN chat c ON c.chat_id = t.chat_id
        WHERE {' AND '.join(dieu_kien)}
        GROUP BY t.chat_id
        ORDER BY so_tin DESC
        LIMIT ?
    """
    return [dict(r) for r in con.execute(sql, tham + [gioi_han])]


def chat_id_khop(con: sqlite3.Connection, tu_khoa: str) -> list[int]:
    """Các chat_id có ÍT NHẤT một tin khớp (để lọc nhanh danh sách nhóm), không dấu."""
    match_kd = _match_kd(tu_khoa)
    if not match_kd:
        return []
    rows = con.execute(
        "SELECT DISTINCT t.chat_id FROM tim_kd f JOIN tin t ON t.rowid = f.rowid "
        "WHERE tim_kd MATCH ?",
        [match_kd],
    ).fetchall()
    return [r[0] for r in rows]
