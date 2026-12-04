import os
import time
from pathlib import Path
from typing import Tuple
import httpx
from groq import Groq
from dotenv import load_dotenv

_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=_ENV_PATH)

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip()
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").strip()
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:latest").strip()
OLLAMA_TIMEOUT_SECONDS = float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "120.0"))

_STATUS_CACHE: dict = {
    "checked_at": 0.0,
    "online": False,
}
_RESPONSE_CACHE: dict[tuple, str] = {}
_VISUAL_CACHE: dict[tuple, dict] = {}


def _is_reasoning_groq_model(model_name: str) -> bool:
    lowered = model_name.lower()
    return any(tag in lowered for tag in ("gpt-oss", "qwen3", "r1"))


def _groq_request_kwargs(
    model_name: str,
    messages: list[dict],
    max_tokens: int,
    temperature: float,
    json_mode: bool,
) -> dict:
    effective_max_tokens = max(max_tokens, 900) if _is_reasoning_groq_model(model_name) else max_tokens
    kwargs: dict = {
        "model": model_name,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": effective_max_tokens,
    }
    if "gpt-oss" in model_name.lower():
        kwargs["reasoning_effort"] = "low"
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    return kwargs


def get_router_status(force_check: bool = False) -> dict:
    now = time.monotonic()
    if not force_check and (now - _STATUS_CACHE["checked_at"]) < 20.0:
        return {
            "online": _STATUS_CACHE["online"],
            "badge": "Online (Groq)" if _STATUS_CACHE["online"] else "Offline (Local AI)",
            "cached": True,
            "groq_model": GROQ_MODEL,
            "ollama_model": OLLAMA_MODEL,
        }

    online = False
    if GROQ_API_KEY:
        try:
            client = Groq(api_key=GROQ_API_KEY, timeout=5.0, max_retries=0)
            kwargs: dict = {
                "model": GROQ_MODEL,
                "messages": [{"role": "user", "content": "ping"}],
                "max_tokens": 32,
            }
            if "gpt-oss" in GROQ_MODEL.lower():
                kwargs["reasoning_effort"] = "low"
            resp = client.chat.completions.create(**kwargs)
            online = bool(resp.choices)
        except Exception:
            online = False

    _STATUS_CACHE["checked_at"] = now
    _STATUS_CACHE["online"] = online
    return {
        "online": online,
        "badge": "Online (Groq)" if online else "Offline (Local AI)",
        "cached": False,
        "groq_model": GROQ_MODEL,
        "ollama_model": OLLAMA_MODEL,
    }


def get_cached_explanation(cache_key: tuple) -> str | None:
    return _RESPONSE_CACHE.get(cache_key)


def set_cached_explanation(cache_key: tuple, text: str) -> None:
    _RESPONSE_CACHE[cache_key] = text


def get_cached_visual(cache_key: tuple) -> dict | None:
    return _VISUAL_CACHE.get(cache_key)


def set_cached_visual(cache_key: tuple, spec: dict | None) -> None:
    if spec is not None:
        _VISUAL_CACHE[cache_key] = spec


def _offline_guidance_fallback(system_prompt: str, language: str = "") -> str:
    lang = language.lower().strip()
    is_kannada = lang == "kn" or ("Kannada" in system_prompt) or ("ಕನ್ನಡ" in system_prompt)
    if is_kannada:
        return (
            "ಸ್ಥಳೀಯ AI ಪ್ರತಿಕ್ರಿಯಿಸಲು ಹೆಚ್ಚು ಸಮಯ ತೆಗೆದುಕೊಂಡಿತು ಅಥವಾ ಲಭ್ಯವಿಲ್ಲ. "
            "ದಯವಿಟ್ಟು ಆಯ್ಕೆ ಮಾಡಿದ ಪಠ್ಯದ ಮುಖ್ಯ ಅಂಶಗಳನ್ನು ಹಂತ ಹಂತವಾಗಿ ಓದಿ ಮತ್ತು ಮತ್ತೊಮ್ಮೆ ಪ್ರಯತ್ನಿಸಿ."
        )
    is_hindi = lang == "hi" or ("Hindi" in system_prompt) or ("हिन्दी" in system_prompt) or ("हिंदी" in system_prompt)
    if is_hindi:
        return (
            "स्थानीय एआई को उत्तर देने में अधिक समय लगा या वह उपलब्ध नहीं है। "
            "पहले बराबर हिस्सों या समान हर (common denominator) को समझें और चरण-दर-चरण हल करें; "
            "अंतिम उत्तर स्वयं जाँचें।"
        )
    return (
        "Local AI took too long to respond or is currently unavailable. "
        "Start by identifying equal parts or a common denominator, work through the steps carefully, "
        "and check your reasoning before writing the final answer."
    )


def generate_with_fallback(
    system_prompt: str,
    user_prompt: str,
    max_tokens: int = 220,
    groq_timeout: float = 12.0,
    json_mode: bool = False,
    language: str = "en",
    temperature: float = 0.2,
) -> Tuple[str, str, int]:
    """
    Returns (response_text, route_label, latency_ms).
    1st priority: Groq cloud model. Falls back to local Ollama on error/timeout/empty response.
    """
    start = time.monotonic()

    if GROQ_API_KEY:
        try:
            client = Groq(api_key=GROQ_API_KEY, timeout=max(groq_timeout, 8.0), max_retries=0)
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ]
            kwargs = _groq_request_kwargs(
                GROQ_MODEL,
                messages,
                max_tokens=max_tokens,
                temperature=temperature,
                json_mode=json_mode,
            )
            completion = client.chat.completions.create(**kwargs)
            content = (completion.choices[0].message.content or "").strip()
            if content:
                _STATUS_CACHE["checked_at"] = time.monotonic()
                _STATUS_CACHE["online"] = True
                latency_ms = int((time.monotonic() - start) * 1000)
                return content, f"groq:{GROQ_MODEL}", latency_ms
        except Exception:
            _STATUS_CACHE["checked_at"] = time.monotonic()
            _STATUS_CACHE["online"] = False

    try:
        ollama_max_tokens = max(max_tokens, 420) if language in ("hi", "kn") else max_tokens
        payload = {
            "model": OLLAMA_MODEL,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "keep_alive": "10m",
            "options": {
                "temperature": temperature,
                "num_predict": ollama_max_tokens,
            },
        }
        if json_mode:
            payload["format"] = "json"
        with httpx.Client(timeout=OLLAMA_TIMEOUT_SECONDS) as http_client:
            resp = http_client.post(f"{OLLAMA_BASE_URL}/api/chat", json=payload)
            resp.raise_for_status()
            content = (resp.json().get("message", {}).get("content") or "").strip()
            latency_ms = int((time.monotonic() - start) * 1000)
            if content:
                return content, f"ollama:{OLLAMA_MODEL}", latency_ms
    except Exception as exc:
        latency_ms = int((time.monotonic() - start) * 1000)
        return (
            _offline_guidance_fallback(system_prompt, language=language),
            f"offline_fallback({type(exc).__name__})",
            latency_ms,
        )

    latency_ms = int((time.monotonic() - start) * 1000)
    return (
        _offline_guidance_fallback(system_prompt, language=language),
        f"offline_fallback(empty_response:{OLLAMA_MODEL})",
        latency_ms,
    )