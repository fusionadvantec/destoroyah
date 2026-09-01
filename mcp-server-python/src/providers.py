# src/providers.py
"""
AI Provider abstraction — Ollama / LocalAI / Claude

ทั้ง 3 provider คุยแบบ OpenAI-compatible (POST /v1/chat/completions) ได้เหมือนกัน:
  - Ollama   : http://ollama:11434/v1        (api_key ไม่จำเป็น)
  - LocalAI  : http://pentestai-localai:8080/v1
  - Claude   : https://api.anthropic.com/v1/ (ใช้ OpenAI-compatible endpoint ของ Anthropic)

จึงใช้ `openai.OpenAI` client ตัวเดียวกันหมด แค่เปลี่ยน base_url / api_key / model
ตาม provider ที่ user เลือกใน Settings — ไม่ hard-code provider ใดตัวเดียว

หมายเหตุ: การ "เลือก target" ยังเป็นหน้าที่ guardrail เสมอ provider ไม่เกี่ยวกับ target
"""
import os
import logging

logger = logging.getLogger("providers")

# ─── ค่า default ต่อ provider (override ได้ผ่าน environment) ──
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://ollama:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:3b")

LOCALAI_URL = os.environ.get("LOCALAI_URL", "http://pentestai-localai:8080")
LOCALAI_MODEL = os.environ.get("LOCALAI_MODEL", "gemma-3-1b")

ANTHROPIC_BASE_URL = os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com/v1/")
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5")

# รายชื่อ Claude models ที่ให้เลือก (static เพราะ Anthropic ไม่มี /v1/models แบบ list ฟรี)
CLAUDE_MODELS = ["claude-opus-4-8", "claude-sonnet-5", "claude-haiku-4-5"]

# provider ที่รองรับ — ห้าม hard-code ตัวเดียว
SUPPORTED_PROVIDERS = ("ollama", "localai", "claude")

DEFAULT_PROVIDER = os.environ.get("AI_PROVIDER", "ollama")


def _base_url_v1(url: str) -> str:
    """เติม /v1 ให้ base_url ถ้ายังไม่มี (Anthropic ใส่ /v1/ มาแล้ว)"""
    url = url.rstrip("/")
    return url if url.endswith("/v1") else f"{url}/v1"


def resolve(provider: str | None, model: str | None) -> dict:
    """
    คืน config ของ provider ที่จะใช้: {provider, label, base_url, api_key, model}
    ถ้า provider ไม่ถูกต้อง → fallback เป็น DEFAULT_PROVIDER
    ถ้าไม่ระบุ model → ใช้ default ของ provider นั้น
    """
    provider = (provider or DEFAULT_PROVIDER or "ollama").lower()
    if provider not in SUPPORTED_PROVIDERS:
        logger.warning(f"unknown provider '{provider}', fallback to ollama")
        provider = "ollama"

    if provider == "ollama":
        return {
            "provider": "ollama",
            "label": "Ollama",
            "base_url": _base_url_v1(OLLAMA_URL),
            "api_key": "ollama",  # Ollama ไม่ตรวจ key แต่ client ต้องมีค่า
            "model": model or OLLAMA_MODEL,
        }
    if provider == "localai":
        return {
            "provider": "localai",
            "label": "LocalAI",
            "base_url": _base_url_v1(LOCALAI_URL),
            "api_key": os.environ.get("LOCALAI_API_KEY", "localai"),
            "model": model or LOCALAI_MODEL,
        }
    # claude
    return {
        "provider": "claude",
        "label": "Claude",
        "base_url": ANTHROPIC_BASE_URL,
        "api_key": ANTHROPIC_API_KEY,
        "model": model or CLAUDE_MODEL,
    }


def build_client(provider: str | None, model: str | None):
    """สร้าง OpenAI client ตาม provider — คืน (client, resolved_config)
    import openai แบบ lazy เพื่อให้ resolve()/providers_info() ใช้ได้โดยไม่ต้องมี openai"""
    from openai import OpenAI  # lazy import
    cfg = resolve(provider, model)
    client = OpenAI(base_url=cfg["base_url"], api_key=cfg["api_key"] or "not-needed")
    return client, cfg


def list_models(provider: str) -> list[str]:
    """
    ดึงรายชื่อ model ที่มีของ provider (best-effort — error แล้วคืน list ว่าง)
    ให้หน้า Settings เอาไปแสดงเป็น dropdown
    """
    import httpx  # lazy import — ให้ resolve()/providers_info() ใช้ได้โดยไม่ต้องมี httpx
    provider = (provider or "").lower()
    try:
        if provider == "ollama":
            r = httpx.get(f"{OLLAMA_URL}/api/tags", timeout=5.0)
            return [m["name"] for m in r.json().get("models", [])]
        if provider == "localai":
            r = httpx.get(f"{_base_url_v1(LOCALAI_URL)}/models", timeout=5.0)
            return [m["id"] for m in r.json().get("data", [])]
        if provider == "claude":
            return list(CLAUDE_MODELS)
    except Exception as e:
        logger.warning(f"list_models({provider}) failed: {e}")
    return []


def providers_info() -> list[dict]:
    """
    สรุปสถานะทุก provider ให้หน้า Settings:
      id, label, models (live), default_model, available (มี model/พร้อมใช้ไหม)
    """
    out = []
    for pid in SUPPORTED_PROVIDERS:
        cfg = resolve(pid, None)
        models = list_models(pid)
        if pid == "claude":
            available = bool(ANTHROPIC_API_KEY)
        else:
            available = len(models) > 0
        out.append({
            "id": pid,
            "label": cfg["label"],
            "models": models,
            "default_model": cfg["model"],
            "available": available,
            "requires_api_key": pid == "claude",
        })
    return out


def usage_to_dict(usage) -> dict:
    """
    แปลง usage object จาก OpenAI-compatible response เป็น dict มาตรฐาน
    provider บางตัวอาจไม่คืน usage → คืน dict ว่าง (ห้ามพัง scan)
    """
    if not usage:
        return {}
    try:
        return {
            "prompt_tokens": getattr(usage, "prompt_tokens", None),
            "completion_tokens": getattr(usage, "completion_tokens", None),
            "total_tokens": getattr(usage, "total_tokens", None),
        }
    except Exception:
        return {}
