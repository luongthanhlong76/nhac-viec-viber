"""Kết nối AI đám mây bằng API KEY của chính người dùng (Claude/OpenAI/DeepSeek/Grok/Gemini).

Mỗi người nhập key của họ → lưu TẠI MÁY họ trong macOS Keychain (không vào file nào,
không lộ ra trình duyệt). Server chỉ GỌI RA (outbound HTTPS) tới nhà cung cấp; không mở
cổng cho ai vào. Key chỉ được đọc ở phía server lúc gọi, không bao giờ trả về trình duyệt.

Thuần thư viện chuẩn (urllib) — đúng tinh thần 0 phụ thuộc của dự án.
"""
from __future__ import annotations

import json
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

THU_MUC = Path(__file__).resolve().parent
CAU_HINH = THU_MUC / "ai_cau_hinh.json"   # chỉ lưu: nhà cung cấp đang chọn + model (KHÔNG có key)
SERVICE = "viber-nhac-viec-ai"            # tên service trong Keychain

# Siêu dữ liệu từng nhà cung cấp. 'kieu' quyết định định dạng request/response.
NHA_CUNG_CAP = {
    "claude": {"ten": "Claude (Anthropic)", "kieu": "anthropic",
               "url": "https://api.anthropic.com/v1/messages",
               "model": "claude-opus-5-5", "lay_key": "console.anthropic.com"},
    "openai": {"ten": "OpenAI (ChatGPT)", "kieu": "openai",
               "url": "https://api.openai.com/v1/chat/completions",
               "model": "gpt-4o", "lay_key": "platform.openai.com/api-keys"},
    "deepseek": {"ten": "DeepSeek", "kieu": "openai",
                 "url": "https://api.deepseek.com/chat/completions",
                 "model": "deepseek-chat", "lay_key": "platform.deepseek.com"},
    "grok": {"ten": "Grok (xAI)", "kieu": "openai",
             "url": "https://api.x.ai/v1/chat/completions",
             "model": "grok-2-latest", "lay_key": "console.x.ai"},
    "gemini": {"ten": "Gemini (Google)", "kieu": "gemini",
               "url": "https://generativelanguage.googleapis.com/v1beta/models",
               "model": "gemini-2.0-flash", "lay_key": "aistudio.google.com/apikey"},
}


# ---- Lưu/đọc KEY trong Keychain (không bao giờ ghi ra file) ----

def luu_key(provider: str, key: str) -> None:
    if provider not in NHA_CUNG_CAP:
        raise ValueError("Nhà cung cấp không hợp lệ")
    if not (key or "").strip():
        raise ValueError("Key rỗng")
    subprocess.run(
        ["security", "add-generic-password", "-U", "-a", provider, "-s", SERVICE, "-w", key.strip()],
        check=True, capture_output=True)


def doc_key(provider: str) -> str:
    r = subprocess.run(
        ["security", "find-generic-password", "-a", provider, "-s", SERVICE, "-w"],
        capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def xoa_key(provider: str) -> None:
    subprocess.run(
        ["security", "delete-generic-password", "-a", provider, "-s", SERVICE],
        capture_output=True)


# ---- Cấu hình KHÔNG bí mật (nhà cung cấp đang chọn + model mỗi bên) ----

def doc_cau_hinh() -> dict:
    if CAU_HINH.exists():
        try:
            return json.loads(CAU_HINH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"active": "", "models": {}}


def luu_cau_hinh(d: dict) -> None:
    CAU_HINH.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def model_cua(provider: str) -> str:
    m = doc_cau_hinh().get("models", {}).get(provider, "").strip()
    return m or NHA_CUNG_CAP[provider]["model"]


# Nền khuyến nghị (rẻ nhất mà vẫn hiệu quả cho bóc việc)
KHUYEN_NGHI = "deepseek"

# Hướng dẫn lấy API key từng nền (hiện khi người dùng chọn nền đó).
HUONG_DAN = {
    "deepseek": {"url": "https://platform.deepseek.com", "buoc": [
        "Mở platform.deepseek.com, đăng ký / đăng nhập.",
        "Vào mục Top up nạp một ít tín dụng (rất rẻ, vài đô dùng được lâu).",
        "Vào API keys → Create new API key.",
        "Sao chép key (dạng sk-...) rồi dán vào ô bên dưới."]},
    "openai": {"url": "https://platform.openai.com/api-keys", "buoc": [
        "Mở platform.openai.com/api-keys, đăng nhập.",
        "Nạp tín dụng ở mục Billing (OpenAI không cho dùng miễn phí).",
        "Bấm Create new secret key.",
        "Sao chép key (sk-...) dán vào ô bên dưới."]},
    "claude": {"url": "https://console.anthropic.com", "buoc": [
        "Mở console.anthropic.com, đăng nhập.",
        "Vào Billing nạp tín dụng.",
        "Vào API Keys → Create Key.",
        "Sao chép key (sk-ant-...) dán vào ô bên dưới."]},
    "grok": {"url": "https://console.x.ai", "buoc": [
        "Mở console.x.ai, đăng nhập.",
        "Tạo API key trong mục API Keys.",
        "Sao chép key dán vào ô bên dưới."]},
    "gemini": {"url": "https://aistudio.google.com/apikey", "buoc": [
        "Mở aistudio.google.com/apikey, đăng nhập Google.",
        "Bấm Create API key.",
        "Sao chép key dán vào ô bên dưới."]},
}


def trang_thai() -> dict:
    """Cho trình duyệt: nhà cung cấp nào ĐÃ có key (chỉ boolean) + model + đang chọn
    + khuyến nghị + hướng dẫn lấy key. TUYỆT ĐỐI không trả giá trị key."""
    ch = doc_cau_hinh()
    ds = []
    for pid, m in NHA_CUNG_CAP.items():
        ds.append({
            "id": pid, "ten": m["ten"], "lay_key": m["lay_key"],
            "co_key": bool(doc_key(pid)),
            "khuyen_nghi": pid == KHUYEN_NGHI,
            "huong_dan": HUONG_DAN.get(pid, {}),
            "model": ch.get("models", {}).get(pid, "") or m["model"],
            "model_mac_dinh": m["model"],
        })
    return {"active": ch.get("active", ""), "khuyen_nghi": KHUYEN_NGHI, "nha_cung_cap": ds}


def dat_active(provider: str, model: str = "") -> None:
    if provider not in NHA_CUNG_CAP:
        raise ValueError("Nhà cung cấp không hợp lệ")
    ch = doc_cau_hinh()
    ch["active"] = provider
    if model.strip():
        ch.setdefault("models", {})[provider] = model.strip()
    luu_cau_hinh(ch)


# ---- Gọi API (adapter theo từng kiểu). Không để key lọt vào thông báo lỗi ----

def _post(url: str, headers: dict, body: dict, timeout: int = 60) -> dict:
    raw = json.dumps(body).encode()
    req = urllib.request.Request(url, data=raw, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        thong_bao = ""
        try:
            ct = json.loads(e.read())
            thong_bao = (ct.get("error", {}) or {}).get("message", "") if isinstance(ct.get("error"), dict) else ""
        except Exception:
            pass
        # KHÔNG kèm url (Gemini nhét key trong url) — chỉ mã lỗi + thông báo của hãng.
        raise RuntimeError(f"API báo lỗi {e.code}: {thong_bao or 'kiểm tra lại key/model'}") from None
    except urllib.error.URLError:
        raise RuntimeError("Không gọi được API (kiểm tra mạng).") from None


def goi(provider: str, he_thong: str, cau_hoi: str,
        model: str = "", max_tokens: int = 1500) -> str:
    if provider not in NHA_CUNG_CAP:
        raise ValueError("Nhà cung cấp không hợp lệ")
    key = doc_key(provider)
    if not key:
        raise RuntimeError(f"Chưa có API key cho {NHA_CUNG_CAP[provider]['ten']}")
    meta = NHA_CUNG_CAP[provider]
    model = (model or "").strip() or model_cua(provider)
    kieu = meta["kieu"]

    if kieu == "anthropic":
        data = _post(meta["url"],
                     {"x-api-key": key, "anthropic-version": "2023-06-01",
                      "content-type": "application/json"},
                     {"model": model, "max_tokens": max_tokens, "system": he_thong,
                      "messages": [{"role": "user", "content": cau_hoi}]})
        return "".join(p.get("text", "") for p in data.get("content", []))

    if kieu == "openai":
        data = _post(meta["url"],
                     {"Authorization": f"Bearer {key}", "content-type": "application/json"},
                     {"model": model, "max_tokens": max_tokens,
                      "messages": [{"role": "system", "content": he_thong},
                                   {"role": "user", "content": cau_hoi}]})
        return data["choices"][0]["message"]["content"]

    if kieu == "gemini":
        url = f"{meta['url']}/{model}:generateContent?key={key}"
        data = _post(url, {"content-type": "application/json"},
                     {"system_instruction": {"parts": [{"text": he_thong}]},
                      "contents": [{"parts": [{"text": cau_hoi}]}]})
        return "".join(p.get("text", "")
                       for p in data["candidates"][0]["content"]["parts"])

    raise RuntimeError("Kiểu nhà cung cấp chưa hỗ trợ")


def goi_chat(provider: str, he_thong: str, tin_nhan: list[dict],
             model: str = "", max_tokens: int = 1500) -> str:
    """Gọi AI NHIỀU LƯỢT. tin_nhan = [{'vai':'user'|'assistant','noi_dung':...}, ...]."""
    if provider not in NHA_CUNG_CAP:
        raise ValueError("Nhà cung cấp không hợp lệ")
    key = doc_key(provider)
    if not key:
        raise RuntimeError(f"Chưa có API key cho {NHA_CUNG_CAP[provider]['ten']}")
    meta = NHA_CUNG_CAP[provider]
    model = (model or "").strip() or model_cua(provider)
    kieu = meta["kieu"]

    def _vai(v: str) -> str:
        return "assistant" if v == "assistant" else "user"

    if kieu == "anthropic":
        msgs = [{"role": _vai(m["vai"]), "content": m["noi_dung"]} for m in tin_nhan]
        data = _post(meta["url"],
                     {"x-api-key": key, "anthropic-version": "2023-06-01",
                      "content-type": "application/json"},
                     {"model": model, "max_tokens": max_tokens, "system": he_thong, "messages": msgs})
        return "".join(p.get("text", "") for p in data.get("content", []))

    if kieu == "openai":
        msgs = [{"role": "system", "content": he_thong}]
        msgs += [{"role": _vai(m["vai"]), "content": m["noi_dung"]} for m in tin_nhan]
        data = _post(meta["url"],
                     {"Authorization": f"Bearer {key}", "content-type": "application/json"},
                     {"model": model, "max_tokens": max_tokens, "messages": msgs})
        return data["choices"][0]["message"]["content"]

    if kieu == "gemini":
        url = f"{meta['url']}/{model}:generateContent?key={key}"
        contents = [{"role": ("model" if m["vai"] == "assistant" else "user"),
                     "parts": [{"text": m["noi_dung"]}]} for m in tin_nhan]
        data = _post(url, {"content-type": "application/json"},
                     {"system_instruction": {"parts": [{"text": he_thong}]}, "contents": contents})
        return "".join(p.get("text", "")
                       for p in data["candidates"][0]["content"]["parts"])

    raise RuntimeError("Kiểu nhà cung cấp chưa hỗ trợ")


def thu(provider: str, model: str = "") -> dict:
    """Kiểm tra key gọi được không (một câu cực ngắn)."""
    try:
        tl = goi(provider, "Bạn là trợ lý.", "Trả lời đúng 1 từ: OK", model, max_tokens=20)
        return {"ok": True, "tra_loi": (tl or "").strip()[:40]}
    except Exception as loi:
        return {"ok": False, "loi": str(loi)}
