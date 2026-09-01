# tests/test_providers.py
"""
ทดสอบ provider resolution — ต้องไม่ hard-code provider ตัวเดียว
รัน: cd mcp-server-python && python -m pytest tests/ -v
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import providers  # noqa: E402


def test_all_three_providers_supported():
    assert set(providers.SUPPORTED_PROVIDERS) == {"ollama", "localai", "claude"}


def test_resolve_ollama():
    cfg = providers.resolve("ollama", None)
    assert cfg["provider"] == "ollama"
    assert cfg["base_url"].endswith("/v1")
    assert cfg["model"]  # มี default model


def test_resolve_localai():
    cfg = providers.resolve("localai", None)
    assert cfg["provider"] == "localai"
    assert cfg["label"] == "LocalAI"
    assert cfg["base_url"].endswith("/v1")


def test_resolve_claude():
    cfg = providers.resolve("claude", None)
    assert cfg["provider"] == "claude"
    assert "anthropic" in cfg["base_url"]


def test_resolve_respects_explicit_model():
    cfg = providers.resolve("ollama", "my-custom-model")
    assert cfg["model"] == "my-custom-model"


def test_unknown_provider_falls_back_to_ollama():
    cfg = providers.resolve("does-not-exist", None)
    assert cfg["provider"] == "ollama"


def test_none_provider_uses_default():
    cfg = providers.resolve(None, None)
    assert cfg["provider"] in providers.SUPPORTED_PROVIDERS


def test_base_url_v1_not_double_appended():
    # ถ้า url มี /v1 อยู่แล้ว (เช่น anthropic) ต้องไม่กลายเป็น /v1/v1
    assert providers._base_url_v1("http://x:8080/v1") == "http://x:8080/v1"
    assert providers._base_url_v1("http://x:8080") == "http://x:8080/v1"


def test_usage_to_dict_handles_none():
    # provider ที่ไม่คืน usage ต้องไม่ทำให้พัง
    assert providers.usage_to_dict(None) == {}


def test_usage_to_dict_extracts_fields():
    class U:
        prompt_tokens = 10
        completion_tokens = 5
        total_tokens = 15
    d = providers.usage_to_dict(U())
    assert d == {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}
