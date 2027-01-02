"""Bóc việc bằng AI theo NHÓM chat, đọc cả CỬA SỔ ngữ cảnh (lô trượt).

Ý tưởng (anh chốt):
- Dữ liệu cứ vào SQLite thô, không phân loại trước.
- Bóc theo từng nhóm chat, sắp theo thời gian.
- Chia LÔ ~50 tin, CHỒNG MÉP ~15 tin → việc ở ranh giới vẫn đủ ngữ cảnh.
- Mỗi lô gọi DeepSeek 1 lần, bóc MỌI việc trong lô (ngữ cảnh 10-20 câu nằm sẵn trong lô, dùng chung → không đắt gấp 20 lần như "mỗi câu đọc 20 câu").
- Mỗi việc gắn với token tin gốc → quét lại không trùng.
- "quá hạn" để CODE tính từ ngày (đừng phí AI); AI chỉ ghi hạn nguyên văn.
"""
import datetime
import json
import re
import sqlite3

import ai_ngoai
import tim_kiem

DB = "db.sqlite"
KICH_LO = 50        # số tin mỗi lô
CHONG = 15          # số tin chồng mép giữa 2 lô liên tiếp
CAT_TIN = 400       # cắt bớt nội dung 1 tin khi đưa vào prompt (token rẻ)
_CHU_TK = None
def _chu_tk() -> str:
    """Handle chủ máy (@xxx) đọc từ cấu hình máy; trống thì dùng cách gọi chung.

    KHÔNG ghi cứng tài khoản của bất kỳ ai — mỗi máy tự dò handle của mình."""
    global _CHU_TK
    if _CHU_TK is None:
        try:
            import chu_nhan
            h = chu_nhan.doc_chu_nhan().handle
        except Exception:                          # noqa: BLE001 — thiếu cấu hình vẫn bóc được
            h = ""
        _CHU_TK = f"@{h}" if h else "tài khoản của tôi"
    return _CHU_TK

_HE = (
    "Bạn là trợ lý bóc việc từ tin nhắn Viber của một nhóm chat. Người dùng (gọi là 'TÔI') "
    "có tài khoản CHU_TK_HANDLE. Đọc CẢ đoạn hội thoại theo thời gian để hiểu ngữ cảnh, rồi liệt kê "
    "CÁC VIỆC thực sự trong đoạn.\n"
    "MỨC LỌC VỪA PHẢI — CHỈ tính là việc khi có người GIAO/NHỜ/YÊU CẦU ai đó làm một việc cụ thể, "
    "hoặc BÁO CÁO TIẾN ĐỘ một việc được giao, hoặc XIN GẶP/HẸN để xử lý việc. "
    "BỎ QUA: tán gẫu, chào hỏi, cảm ơn, 'ok/vâng/đã nhận', chia sẻ bài viết/tham khảo, thông báo "
    "chung để biết (cc/FYI), tự kể việc mình đang làm mà không nhờ ai.\n"
    "RANH GIỚI QUAN TRỌNG — chỉ giữ VIỆC CẦN NHỚ ĐỂ LÀM (có đầu ra rõ, tốn thời gian, hoặc có hạn). "
    "BỎ các THAO TÁC TỨC THỜI đang làm ngay trong lúc chat/hướng dẫn trực tiếp nhau: 'làm lại đi', "
    "'bấm vào đây', 'thử lại', 'vào đó', 'vào lại', 'vào xem', 'vào live', 'chụp màn hình', 'tải/cài app', "
    "'nhanh tay bấm'... — đây là chỉ dẫn vài giây, xong ngay trong hội thoại, KHÔNG phải việc để nhắc sau. "
    "BỎ chuyện tiền nong/vay mượn/hỗ trợ cá nhân ('cho vay', 'bắn ít tiền', 'thiếu mấy triệu').\n"
    "Với mỗi việc, xác định từ ngữ cảnh:\n"
    "- stt: số [i] của tin PHÁT SINH việc (tin chứa lời giao/nhờ/báo cáo).\n"
    "- ai_giao: ai giao/nhờ (tên người gửi, hoặc 'TÔI').\n"
    "- ai_nhan: ai được giao (tên, 'TÔI', hoặc 'cả nhóm' nếu không rõ).\n"
    "- viec: tóm tắt việc trong 1 câu ngắn.\n"
    "- khan: 'cao'/'vua'/'thap' theo mức khẩn.\n"
    "- han: hạn nguyên văn nếu có ('thứ 2', 'trước 5h', '12/12'...), rỗng nếu không.\n"
    "- da_tra_loi: true nếu trong đoạn thấy người nhận ĐÃ phản hồi/nhận việc; false nếu chưa.\n"
    "- xong: true nếu trong đoạn thấy việc ĐÃ xong; false nếu chưa rõ.\n"
    "CHỈ trả JSON (không markdown, không chữ ngoài JSON): "
    '{"viec":[{"stt":3,"ai_giao":"...","ai_nhan":"...","viec":"...","khan":"vua",'
    '"han":"","da_tra_loi":false,"xong":false}]}. '
    "Nếu đoạn không có việc nào, trả {\"viec\":[]}."
)


def _lay_nhom(con: sqlite3.Connection, chat_id) -> list[dict]:
    """Mọi tin (trừ service) của 1 nhóm, sắp theo thời gian."""
    rows = con.execute(
        "SELECT token, ts, thoi_gian, gui_di, nguoi_gui, noi_dung "
        "FROM tin WHERE chat_id=? AND loai!='service' "
        "AND TRIM(COALESCE(noi_dung,''))!='' ORDER BY ts",
        (chat_id,)).fetchall()
    return [dict(r) for r in rows]


def _lo(rows: list[dict], kich: int = KICH_LO, chong: int = CHONG):
    """Chia thành các lô chồng mép. Trả (offset, lát_cắt)."""
    buoc = max(1, kich - chong)
    i = 0
    n = len(rows)
    while i < n:
        yield i, rows[i:i + kich]
        if i + kich >= n:
            break
        i += buoc


def _khoi(rows: list[dict]) -> str:
    """Dựng đoạn hội thoại đánh số [i] cho AI đọc."""
    dong = []
    for i, r in enumerate(rows, 1):
        ai = "TÔI" if (r["gui_di"] or 0) else (r["nguoi_gui"] or "?")
        nd = (r["noi_dung"] or "").replace("\n", " ").strip()
        if len(nd) > CAT_TIN:
            nd = nd[:CAT_TIN] + "…"
        dong.append(f"[{i}] ({(r['thoi_gian'] or '')[:16]}) {ai}: {nd}")
    return "\n".join(dong)


def _doc_json(txt: str) -> dict:
    """Bóc JSON khỏi trả lời (phòng khi model bọc markdown)."""
    txt = (txt or "").strip()
    m = re.search(r"\{.*\}", txt, re.S)
    if not m:
        return {"viec": []}
    try:
        return json.loads(m.group(0))
    except Exception:
        return {"viec": []}


def boc_lo(active: str, rows: list[dict]) -> list[dict]:
    """Bóc 1 lô. Trả list việc, mỗi việc đã gắn token tin gốc."""
    if not rows:
        return []
    txt = ai_ngoai.goi(active, _HE.replace("CHU_TK_HANDLE", _chu_tk()),
                       "ĐOẠN HỘI THOẠI:\n" + _khoi(rows) + "\n\nJSON:", max_tokens=2000)
    data = _doc_json(txt)
    ra = []
    for v in data.get("viec", []):
        try:
            stt = int(v.get("stt"))
        except (TypeError, ValueError):
            continue
        if not (1 <= stt <= len(rows)):
            continue
        r = rows[stt - 1]
        ra.append({
            "token": r["token"], "ts": r["ts"], "thoi_gian": r["thoi_gian"],
            "gui_di": r["gui_di"] or 0,
            "nguoi_gui": r["nguoi_gui"], "noi_dung": r["noi_dung"],
            "ai_giao": v.get("ai_giao", ""), "ai_nhan": v.get("ai_nhan", ""),
            "viec": v.get("viec", ""), "khan": v.get("khan", ""),
            "han": v.get("han", ""),
            "da_tra_loi": 1 if v.get("da_tra_loi") else 0,
            "xong": 1 if v.get("xong") else 0,
        })
    return ra


def boc_nhom(con: sqlite3.Connection, active: str, chat_id) -> dict:
    """Bóc cả nhóm theo lô trượt. Dedup theo token (mép chồng có thể trùng)."""
    rows = _lay_nhom(con, chat_id)
    theo_token = {}
    so_lo = 0
    for _off, lat in _lo(rows):
        so_lo += 1
        for v in boc_lo(active, lat):
            theo_token[v["token"]] = v   # trùng thì bản sau đè (ngữ cảnh đầy hơn)
    return {"so_tin": len(rows), "so_lo": so_lo, "viec": list(theo_token.values())}


# ---------------------------------------------------------------------------
# Lưu ra bảng viec_ai + tính hạn/quá hạn/đã trả lời (code, không phí AI)
# ---------------------------------------------------------------------------

def dam_bao(con: sqlite3.Connection) -> None:
    """Tạo bảng viec_ai nếu chưa có (không đụng viec / viec_code)."""
    con.execute("""
        CREATE TABLE IF NOT EXISTS viec_ai (
            token       INTEGER PRIMARY KEY,
            chat_id     INTEGER,
            ten_chat    TEXT,
            ts          INTEGER,
            thoi_gian   TEXT,
            gui_di      INTEGER,
            nguoi_gui   TEXT,
            ai_giao     TEXT,
            ai_nhan     TEXT,
            viec        TEXT,
            khan        TEXT,
            han_text    TEXT,
            han_ngay    TEXT,
            da_tra_loi  INTEGER DEFAULT 0,
            xong        INTEGER DEFAULT 0,
            luc_boc     TEXT
        )""")
    con.commit()


_THU = {"thu 2": 0, "thu hai": 0, "thu 3": 1, "thu ba": 1, "thu 4": 2, "thu tu": 2,
        "thu 5": 3, "thu nam": 3, "thu 6": 4, "thu sau": 4, "thu 7": 5, "thu bay": 5,
        "chu nhat": 6, "cn": 6}


def doi_han(han_text: str, base_iso: str) -> str | None:
    """Đổi hạn dạng chữ → ngày YYYY-MM-DD, tính tương đối với ngày tin gốc.
    Trả None nếu không suy ra được ngày cụ thể ('ra Tết', 'sớm', 'gấp'...)."""
    if not han_text or not base_iso:
        return None
    try:
        base = datetime.date.fromisoformat(base_iso[:10])
    except ValueError:
        return None
    s = tim_kiem.bo_dau(han_text).lower().strip()

    # 1) ngày tường minh d/m hoặc d/m/y
    m = re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", s)
    if m:
        d, mo = int(m.group(1)), int(m.group(2))
        y = m.group(3)
        if y:
            y = int(y)
            if y < 100:
                y += 2000
        else:
            y = base.year
            # nếu ngày/tháng đã qua so với base trong cùng năm → sang năm sau
            try:
                if datetime.date(y, mo, d) < base:
                    y += 1
            except ValueError:
                return None
        try:
            return datetime.date(y, mo, d).isoformat()
        except ValueError:
            return None

    # 2) hôm nay / mai / ngày kia
    if re.search(r"\bhom nay\b|\btrong hom nay\b|\bngay hom nay\b", s):
        return base.isoformat()
    if re.search(r"\bngay kia\b", s):
        return (base + datetime.timedelta(days=2)).isoformat()
    if re.search(r"\bmai\b|\bngay mai\b|\bsang mai\b|\bchieu mai\b|\btoi mai\b", s):
        return (base + datetime.timedelta(days=1)).isoformat()

    tuan_sau = bool(re.search(r"\btuan sau\b|\btuan toi\b|\bsang tuan\b", s))

    # 3) thứ trong tuần
    for tu, wd in _THU.items():
        if re.search(rf"\b{tu}\b", s):
            delta = (wd - base.weekday()) % 7
            if delta == 0:
                delta = 7
            if tuan_sau:
                delta += 7
            return (base + datetime.timedelta(days=delta)).isoformat()

    # 4) đầu/cuối tuần, tuần sau chung chung
    if re.search(r"\bcuoi tuan\b", s):
        delta = (5 - base.weekday()) % 7           # thứ 7
        if tuan_sau:
            delta += 7
        return (base + datetime.timedelta(days=delta)).isoformat()
    if re.search(r"\bdau tuan\b", s) or tuan_sau:
        delta = (0 - base.weekday()) % 7           # thứ 2
        if delta == 0:
            delta = 7
        return (base + datetime.timedelta(days=delta)).isoformat()

    return None   # 'ra tet', 'som', 'gap', 'sap toi'... → không có ngày


def _tu(viec: str) -> set:
    return set(tim_kiem.bo_dau(viec or "").lower().split())


def _gop_trung(vs: list[dict]) -> list[dict]:
    """Gộp việc trùng nghĩa trong cùng nhóm: cùng người nhận, gần nhau <=15 phút,
    tập từ giống nhau >=0.5 → giữ bản việc DÀI hơn (ngữ cảnh đầy hơn)."""
    vs = sorted(vs, key=lambda v: v.get("ts") or 0)
    ra: list[dict] = []
    for v in vs:
        gop = False
        for i, u in enumerate(ra):
            if (u.get("ai_nhan") or "") != (v.get("ai_nhan") or ""):
                continue
            if abs((v.get("ts") or 0) - (u.get("ts") or 0)) > 15 * 60:
                continue
            a, b = _tu(u["viec"]), _tu(v["viec"])
            if not a or not b:
                continue
            jac = len(a & b) / len(a | b)
            if jac >= 0.5:
                if len(v["viec"]) > len(u["viec"]):
                    ra[i] = v            # giữ bản dài hơn
                gop = True
                break
        if not gop:
            ra.append(v)
    return ra


def _da_tra_loi(con: sqlite3.Connection, chat_id, ts, gui_di) -> int:
    """Code tính: việc người khác gửi tới (gui_di=0) → đã trả lời nếu sau tin đó
    CHỦ (gui_di=1) có nhắn trong nhóm. Việc mình tự giao đi → coi như không chờ mình (1)."""
    if gui_di:
        return 1
    r = con.execute("SELECT 1 FROM tin WHERE chat_id=? AND ts>? AND gui_di=1 LIMIT 1",
                    (chat_id, ts)).fetchone()
    return 1 if r else 0


def luu_viec(con: sqlite3.Connection, chat_id, ten_chat: str, vs: list[dict]) -> int:
    """Lưu danh sách việc 1 nhóm vào viec_ai (đã gộp trùng). Trả số việc lưu."""
    luc = datetime.datetime.now().isoformat(timespec="seconds")
    n = 0
    for v in _gop_trung(vs):
        han_ngay = doi_han(v.get("han", ""), v.get("thoi_gian", ""))
        da_tl = _da_tra_loi(con, chat_id, v.get("ts") or 0, v.get("gui_di") or 0)
        con.execute("""
            INSERT INTO viec_ai (token, chat_id, ten_chat, ts, thoi_gian, gui_di,
                nguoi_gui, ai_giao, ai_nhan, viec, khan, han_text, han_ngay,
                da_tra_loi, xong, luc_boc)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(token) DO UPDATE SET
                ai_giao=excluded.ai_giao, ai_nhan=excluded.ai_nhan, viec=excluded.viec,
                khan=excluded.khan, han_text=excluded.han_text, han_ngay=excluded.han_ngay,
                da_tra_loi=excluded.da_tra_loi, xong=excluded.xong, luc_boc=excluded.luc_boc
            """, (v["token"], chat_id, ten_chat, v.get("ts") or 0, v.get("thoi_gian"),
                  v.get("gui_di") or 0, v.get("nguoi_gui"), v.get("ai_giao", ""),
                  v.get("ai_nhan", ""), v.get("viec", ""), v.get("khan", ""),
                  v.get("han", ""), han_ngay, da_tl, 1 if v.get("xong") else 0, luc))
        n += 1
    con.commit()
    return n


# ---------------------------------------------------------------------------
# Tiến độ bóc (cho màn backfill có progress + chạy ngầm). Lưu trong DB để
# endpoint /api/boc-tiendo (kết nối khác) đọc được trong lúc job đang chạy.
# ---------------------------------------------------------------------------

def tien_do_dam_bao(con: sqlite3.Connection) -> None:
    con.execute("""
        CREATE TABLE IF NOT EXISTS boc_trang_thai (
            id INTEGER PRIMARY KEY CHECK (id=1),
            dang_chay INTEGER DEFAULT 0, pham_vi TEXT, tong INTEGER DEFAULT 0,
            da_lam INTEGER DEFAULT 0, so_viec INTEGER DEFAULT 0, xong INTEGER DEFAULT 0,
            loi TEXT, da_backfill INTEGER DEFAULT 0, moc_ts INTEGER DEFAULT 0,
            bat_dau TEXT, cap_nhat TEXT)""")
    con.execute("INSERT OR IGNORE INTO boc_trang_thai(id) VALUES(1)")
    con.commit()


def doc_tien_do(con: sqlite3.Connection) -> dict:
    tien_do_dam_bao(con)
    r = con.execute("SELECT * FROM boc_trang_thai WHERE id=1").fetchone()
    d = dict(r) if r else {}
    tong = d.get("tong") or 0
    d["phan_tram"] = round(100 * (d.get("da_lam") or 0) / tong) if tong else (100 if d.get("da_backfill") else 0)
    return d


def _dat_tien_do(con: sqlite3.Connection, **kw) -> None:
    kw["cap_nhat"] = datetime.datetime.now().isoformat(timespec="seconds")
    cot = ", ".join(f"{k}=?" for k in kw)
    con.execute(f"UPDATE boc_trang_thai SET {cot} WHERE id=1", list(kw.values()))
    con.commit()


def da_co_backfill(con: sqlite3.Connection) -> bool:
    """Đã backfill lần đầu chưa (để biết có cần hiện màn xử-lý-dữ-liệu-cũ không)."""
    tien_do_dam_bao(con)
    r = con.execute("SELECT da_backfill FROM boc_trang_thai WHERE id=1").fetchone()
    return bool(r and r[0])


def chay_boc(active: str, dieu_kien: str, tham: list, pham_vi: str, la_backfill: bool) -> dict:
    """Worker bóc theo điều kiện WHERE trên `tin`, gom theo nhóm, CẬP NHẬT tiến độ.
    Mở kết nối riêng (chạy trong thread). Chỉ bóc tin CHƯA có trong viec_ai (tiết kiệm)."""
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    try:
        dam_bao(con)
        tien_do_dam_bao(con)
        loc = (f"loai!='service' AND TRIM(COALESCE(noi_dung,''))!='' AND {dieu_kien} "
               f"AND token NOT IN (SELECT token FROM viec_ai)")
        tong = con.execute(f"SELECT COUNT(*) FROM tin WHERE {loc}", tham).fetchone()[0]
        _dat_tien_do(con, dang_chay=1, pham_vi=pham_vi, tong=tong, da_lam=0, so_viec=0,
                     xong=0, loi=None, bat_dau=datetime.datetime.now().isoformat(timespec="seconds"))
        chats = [r[0] for r in con.execute(
            f"SELECT DISTINCT chat_id FROM tin WHERE {loc}", tham)]
        da_lam = 0
        so_viec = 0
        moc = con.execute("SELECT COALESCE(MAX(moc_ts),0) FROM boc_trang_thai").fetchone()[0] or 0
        for cid in chats:
            rows = [dict(r) for r in con.execute(
                f"SELECT token, ts, thoi_gian, gui_di, nguoi_gui, noi_dung FROM tin "
                f"WHERE chat_id=? AND {loc} ORDER BY ts", [cid] + tham)]
            if not rows:
                continue
            r = con.execute("SELECT ten FROM chat WHERE chat_id=?", (cid,)).fetchone()
            ten = (r[0] if r else "") or "?"
            theo_token = {}
            for _off, lat in _lo(rows):
                for v in boc_lo(active, lat):
                    theo_token[v["token"]] = v
            if theo_token:
                so_viec += luu_viec(con, cid, ten, list(theo_token.values()))
            da_lam += len(rows)
            moc = max(moc, max((x["ts"] or 0) for x in rows))
            _dat_tien_do(con, da_lam=da_lam, so_viec=so_viec, moc_ts=moc)
        kw = dict(dang_chay=0, xong=1, da_lam=da_lam, so_viec=so_viec, moc_ts=moc)
        if la_backfill:
            kw["da_backfill"] = 1
        _dat_tien_do(con, **kw)
        return {"tong": tong, "da_lam": da_lam, "so_viec": so_viec}
    except Exception as e:
        _dat_tien_do(con, dang_chay=0, loi=str(e))
        raise
    finally:
        con.close()


# phạm vi backfill → số ngày lùi (None = toàn bộ lịch sử)
_PHAM_VI_NGAY = {"30ngay": 30, "90ngay": 90, "tatca": None, "tu_gio": 0}


def bat_dau_backfill(active: str, pham_vi: str) -> dict:
    """Khởi động backfill theo phạm vi, CHẠY NGAY trong thread gọi (bang.py spawn thread).
    Chống chạy trùng: nếu đang chạy thì trả đang_chay."""
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    try:
        tien_do_dam_bao(con)
        if doc_tien_do(con).get("dang_chay"):
            return {"ok": False, "dang_chay": True}
    finally:
        con.close()
    ngay = _PHAM_VI_NGAY.get(pham_vi, 90)
    if pham_vi == "tu_gio":
        # chỉ từ giờ: đánh dấu đã backfill, không bóc gì cũ (ngầm sẽ lo tin mới)
        c2 = sqlite3.connect(DB)
        try:
            tien_do_dam_bao(c2)
            mx = c2.execute("SELECT COALESCE(MAX(ts),0) FROM tin").fetchone()[0] or 0
            _dat_tien_do(c2, da_backfill=1, xong=1, dang_chay=0, tong=0, da_lam=0, moc_ts=mx)
        finally:
            c2.close()
        return {"ok": True, "bo_qua_lich_su": True}
    if ngay is None:
        return chay_boc(active, "1=1", [], pham_vi, True)
    return chay_boc(active, "thoi_gian >= date('now','localtime',?)", [f"-{ngay} days"], pham_vi, True)


def chay_ngam(active: str) -> dict:
    """Incremental ngầm: bóc tin MỚI (ts > mốc đã xử lý). An toàn gọi định kỳ."""
    con = sqlite3.connect(DB)
    try:
        tien_do_dam_bao(con)
        if doc_tien_do(con).get("dang_chay"):
            return {"ok": False, "dang_chay": True}
        moc = con.execute("SELECT COALESCE(moc_ts,0) FROM boc_trang_thai WHERE id=1").fetchone()[0] or 0
    finally:
        con.close()
    return chay_boc(active, "ts > ?", [moc], "ngam", False)


def boc_va_luu(con: sqlite3.Connection, active: str, tu: str, den: str) -> dict:
    """Bóc MỌI nhóm có tin trong [tu, den) rồi lưu vào viec_ai. Trả thống kê."""
    dam_bao(con)
    chats = [r[0] for r in con.execute(
        "SELECT DISTINCT chat_id FROM tin WHERE loai!='service' "
        "AND TRIM(COALESCE(noi_dung,''))!='' AND thoi_gian>=? AND thoi_gian<?", (tu, den))]
    tong_tin = 0
    tong_viec = 0
    for cid in chats:
        rows = [dict(r) for r in con.execute(
            "SELECT token, ts, thoi_gian, gui_di, nguoi_gui, noi_dung FROM tin "
            "WHERE chat_id=? AND loai!='service' AND TRIM(COALESCE(noi_dung,''))!='' "
            "AND thoi_gian>=? AND thoi_gian<? ORDER BY ts", (cid, tu, den))]
        tong_tin += len(rows)
        r = con.execute("SELECT ten FROM chat WHERE chat_id=?", (cid,)).fetchone()
        ten = (r[0] if r else "") or "?"
        theo_token = {}
        for _off, lat in _lo(rows):
            for v in boc_lo(active, lat):
                theo_token[v["token"]] = v
        if theo_token:
            tong_viec += luu_viec(con, cid, ten, list(theo_token.values()))
    return {"so_nhom": len(chats), "so_tin": tong_tin, "so_viec_luu": tong_viec}

