import asyncio
import importlib.util
import io
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import time
import wave
from pathlib import Path
from typing import Optional

import httpx
from dotenv import load_dotenv
from groq import Groq

_BACKEND_DIR = Path(__file__).resolve().parent.parent
_ENV_PATH = _BACKEND_DIR / ".env"
load_dotenv(dotenv_path=_ENV_PATH)

WHISPER_MODEL_SIZE = os.getenv("WHISPER_MODEL_SIZE", "base").strip()
GROQ_WHISPER_MODEL = os.getenv("GROQ_WHISPER_MODEL", "whisper-large-v3-turbo").strip()
EDGE_TTS_KN_VOICE = os.getenv("EDGE_TTS_KN_VOICE", "kn-IN-SapnaNeural").strip()
EDGE_TTS_HI_VOICE = os.getenv("EDGE_TTS_HI_VOICE", "hi-IN-SwaraNeural").strip()
EDGE_TTS_EN_VOICE = os.getenv("EDGE_TTS_EN_VOICE", "en-IN-NeerjaNeural").strip()

_FASTER_WHISPER_MODEL = None
_OPENAI_WHISPER_MODEL = None
_PIPER_VOICE_CACHE: dict[str, object] = {}
_TTS_AUDIO_CACHE: dict[tuple[str, str], tuple[bytes, str, str]] = {}

_SMALL_EN_NUMBERS: dict[int, str] = {
    0: "zero",
    1: "one",
    2: "two",
    3: "three",
    4: "four",
    5: "five",
    6: "six",
    7: "seven",
    8: "eight",
    9: "nine",
    10: "ten",
    11: "eleven",
    12: "twelve",
}

_COMMON_FRACTIONS: dict[str, dict[str, str]] = {
    "en": {
        "1/2": "one half",
        "1/3": "one third",
        "2/3": "two thirds",
        "1/4": "one quarter",
        "3/4": "three quarters",
        "1/5": "one fifth",
        "2/5": "two fifths",
        "3/5": "three fifths",
        "4/5": "four fifths",
        "1/6": "one sixth",
        "5/6": "five sixths",
        "1/8": "one eighth",
        "3/8": "three eighths",
        "5/8": "five eighths",
        "7/8": "seven eighths",
    },
    "hi": {
        "1/2": "आधा",
        "1/3": "एक तिहाई",
        "2/3": "दो तिहाई",
        "1/4": "एक चौथाई",
        "3/4": "तीन चौथाई",
    },
    "kn": {
        "1/2": "ಅರ್ಧ",
        "1/3": "ಮೂರನೇ ಒಂದು",
        "2/3": "ಮೂರನೇ ಎರಡು",
        "1/4": "ಕಾಲು",
        "3/4": "ಮುಕ್ಕಾಲು",
    },
}


def _num_word_en(n: int) -> str:
    return _SMALL_EN_NUMBERS.get(n, str(n))


def _format_fraction(num: int, den: int, lang: str) -> str:
    key = f"{num}/{den}"
    exact = _COMMON_FRACTIONS.get(lang, {}).get(key)
    if exact:
        return exact
    if lang == "hi":
        return f"{num} बटा {den}"
    if lang == "kn":
        return f"{num} ಭಾಗಿಸು {den}"
    return f"{_num_word_en(num)} over {_num_word_en(den)}"


def _format_mixed_number(whole: int, num: int, den: int, lang: str) -> str:
    if lang == "hi":
        if whole == 1 and num == 1 and den == 2:
            return "डेढ़"
        if whole == 2 and num == 1 and den == 2:
            return "ढाई"
        return f"{whole} और {_format_fraction(num, den, lang)}"
    if lang == "kn":
        if whole == 1 and num == 1 and den == 2:
            return "ಒಂದೂವರೆ"
        if whole == 2 and num == 1 and den == 2:
            return "ಎರಡೂವರೆ"
        return f"{whole} ಮತ್ತು {_format_fraction(num, den, lang)}"
    return f"{_num_word_en(whole)} and {_format_fraction(num, den, lang)}"


def clean_text_for_speech(text: str, language: str = "en") -> str:
    """
    Normalizes tutor text for natural spoken output across English, Hindi, and Kannada:
    strips Markdown symbols and converts fractions, mixed numbers, and math operators to spoken words.
    """
    if not text or not text.strip():
        return ""

    lang = language if language in ("en", "hi", "kn") else "en"
    s = text.replace("\r\n", "\n")

    # 1. Strip Markdown formatting while keeping readable content
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    s = s.replace("**", "").replace("__", "").replace("~~", "").replace("`", "")
    s = re.sub(r"^\s*[>#]+\s*", "", s, flags=re.MULTILINE)
    s = re.sub(r"^\s*[-*•]+\s+", "", s, flags=re.MULTILINE)

    # 2. Arrows -> spoken word
    arrow_word = " बनता है " if lang == "hi" else (" ಆಗುತ್ತದೆ " if lang == "kn" else " becomes ")
    s = re.sub(r"\s*(?:->|=>|→)\s*", arrow_word, s)

    # 3. Mixed numbers before simple fractions
    s = re.sub(
        r"\b(\d+)\s+(\d+)\s*/\s*(\d+)\b",
        lambda m: _format_mixed_number(int(m.group(1)), int(m.group(2)), int(m.group(3)), lang),
        s,
    )

    # 4. Simple fractions
    s = re.sub(
        r"\b(\d+)\s*/\s*(\d+)\b",
        lambda m: _format_fraction(int(m.group(1)), int(m.group(2)), lang),
        s,
    )

    # 5. Math operators
    eq_word = " बराबर " if lang == "hi" else (" ಸಮ " if lang == "kn" else " equals ")
    plus_word = " जमा " if lang == "hi" else (" ಕೂಡಿಸು " if lang == "kn" else " plus ")
    minus_word = " घटा " if lang == "hi" else (" ಕಳೆಯಿರಿ " if lang == "kn" else " minus ")
    times_word = " गुणा " if lang == "hi" else (" ಗುಣಿಸು " if lang == "kn" else " times ")
    div_word = " भाग " if lang == "hi" else (" ಭಾಗಿಸು " if lang == "kn" else " divided by ")

    s = re.sub(r"(\d)\s*\*\s*(\d)", rf"\1{times_word}\2", s)
    s = re.sub(r"\s*×\s*", times_word, s)
    s = re.sub(r"\s*÷\s*", div_word, s)
    s = re.sub(r"\s*=\s*", eq_word, s)
    s = re.sub(r"\s*\+\s*", plus_word, s)
    s = re.sub(r"(\d)\s*-\s*(\d)", rf"\1{minus_word}\2", s)

    # 6. Strip leftover markdown/bracket symbols
    s = re.sub(r"[*_#>~\[\]]+", " ", s)

    # 7. Collapse line breaks into clean pauses and normalize spacing
    lines = [ln.strip() for ln in s.split("\n") if ln.strip()]
    if len(lines) > 1:
        paused = [ln if ln[-1] in ".!?।" else f"{ln}." for ln in lines]
        s = " ".join(paused)
    else:
        s = " ".join(lines)

    s = re.sub(r"\.{2,}", ".", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _get_faster_whisper_model():
    global _FASTER_WHISPER_MODEL
    if _FASTER_WHISPER_MODEL is None:
        from faster_whisper import WhisperModel

        _FASTER_WHISPER_MODEL = WhisperModel(
            WHISPER_MODEL_SIZE,
            device="cpu",
            compute_type="int8",
        )
    return _FASTER_WHISPER_MODEL


def _get_openai_whisper_model():
    global _OPENAI_WHISPER_MODEL
    if _OPENAI_WHISPER_MODEL is None:
        import whisper

        _OPENAI_WHISPER_MODEL = whisper.load_model(WHISPER_MODEL_SIZE)
    return _OPENAI_WHISPER_MODEL


def transcribe_audio_bytes(
    audio_bytes: bytes,
    filename: str = "recording.webm",
    language: str = "en",
) -> dict:
    """
    Transcribes uploaded audio bytes using local Whisper (faster-whisper or whisper) first,
    with optional Groq Whisper cloud fallback for valid audio when local Whisper is absent.
    Never raises 500 if dependencies or audio tools are missing.
    """
    start = time.monotonic()
    lang = language if language in ("en", "hi", "kn") else "en"
    if not audio_bytes:
        return {
            "available": False,
            "text": "",
            "language": lang,
            "route": "empty_audio",
            "latency_ms": 0,
            "message": "Uploaded audio file is empty.",
        }

    suffix = Path(filename).suffix or ".webm"
    tmp_path: Optional[Path] = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(audio_bytes)
            tmp_path = Path(tmp.name)

        if importlib.util.find_spec("faster_whisper") is not None:
            try:
                model = _get_faster_whisper_model()
                script_prompt = (
                    "नमस्ते, यह हिन्दी वाक्य है।"
                    if lang == "hi"
                    else ("ನಮಸ್ಕಾರ, ಇದು ಕನ್ನಡ ವಾಕ್ಯವಾಗಿದೆ." if lang == "kn" else None)
                )
                try:
                    segments, _ = model.transcribe(
                        str(tmp_path),
                        language=lang,
                        beam_size=1,
                        vad_filter=True,
                        initial_prompt=script_prompt,
                    )
                except Exception:
                    segments, _ = model.transcribe(
                        str(tmp_path),
                        language=lang,
                        beam_size=1,
                        initial_prompt=script_prompt,
                    )
                text = " ".join(seg.text.strip() for seg in segments if seg.text).strip()
                latency_ms = int((time.monotonic() - start) * 1000)
                return {
                    "available": True,
                    "text": text,
                    "language": lang,
                    "route": f"faster-whisper:{WHISPER_MODEL_SIZE}",
                    "latency_ms": latency_ms,
                    "message": "" if text else "No speech detected in audio.",
                }
            except Exception as exc:
                return {
                    "available": False,
                    "text": "",
                    "language": lang,
                    "route": f"faster_whisper_error({type(exc).__name__})",
                    "latency_ms": int((time.monotonic() - start) * 1000),
                    "message": f"Local faster-whisper transcription failed: {exc}",
                }

        if importlib.util.find_spec("whisper") is not None:
            try:
                model = _get_openai_whisper_model()
                result = model.transcribe(str(tmp_path), language=lang)
                text = str(result.get("text") or "").strip()
                latency_ms = int((time.monotonic() - start) * 1000)
                return {
                    "available": True,
                    "text": text,
                    "language": lang,
                    "route": f"whisper:{WHISPER_MODEL_SIZE}",
                    "latency_ms": latency_ms,
                    "message": "" if text else "No speech detected in audio.",
                }
            except Exception as exc:
                return {
                    "available": False,
                    "text": "",
                    "language": lang,
                    "route": f"whisper_error({type(exc).__name__})",
                    "latency_ms": int((time.monotonic() - start) * 1000),
                    "message": f"Local whisper transcription failed: {exc}",
                }

        groq_key = os.getenv("GROQ_API_KEY", "").strip()
        if groq_key and len(audio_bytes) >= 256:
            try:
                client = Groq(api_key=groq_key, timeout=8.0, max_retries=0)
                with open(tmp_path, "rb") as audio_fp:
                    resp = client.audio.transcriptions.create(
                        file=(filename or f"recording{suffix}", audio_fp.read()),
                        model=GROQ_WHISPER_MODEL,
                        language=lang,
                    )
                text = str(getattr(resp, "text", "") or "").strip()
                if text:
                    return {
                        "available": True,
                        "text": text,
                        "language": lang,
                        "route": f"groq:{GROQ_WHISPER_MODEL}",
                        "latency_ms": int((time.monotonic() - start) * 1000),
                        "message": "",
                    }
            except Exception:
                pass

        return {
            "available": False,
            "text": "",
            "language": lang,
            "route": "whisper_unavailable",
            "latency_ms": int((time.monotonic() - start) * 1000),
            "message": (
                "Local Whisper is not installed. Run `pip install faster-whisper` "
                "(or `pip install openai-whisper`) in vidyasetu-backend for offline speech-to-text."
            ),
        }
    finally:
        if tmp_path and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def _resolve_piper_binary() -> Optional[str]:
    configured = os.getenv("PIPER_BIN", "").strip()
    if configured:
        if Path(configured).exists():
            return configured
        return shutil.which(configured)
    venv_piper = _BACKEND_DIR / ".venv" / "Scripts" / "piper.exe"
    if venv_piper.exists():
        return str(venv_piper)
    return shutil.which("piper")


def _resolve_piper_model(language: str) -> Optional[Path]:
    env_candidates = {
        "en": ("PIPER_EN_MODEL", "PIPER_MODEL_EN"),
        "hi": ("PIPER_HI_MODEL", "PIPER_MODEL_HI"),
        "kn": ("PIPER_KN_MODEL", "PIPER_MODEL_KN"),
    }.get(language, ("PIPER_EN_MODEL", "PIPER_MODEL_EN"))

    default_paths = {
        "en": _BACKEND_DIR / "models" / "piper" / "en_US-lessac-medium.onnx",
        "hi": _BACKEND_DIR / "models" / "piper" / "hi_IN-rohan-medium.onnx",
    }

    for env_var in env_candidates:
        raw_path = os.getenv(env_var, "").strip()
        if raw_path:
            p = Path(raw_path)
            if not p.is_absolute():
                p = _BACKEND_DIR / p
            if p.exists() and p.stat().st_size > 0:
                return p

    fallback = default_paths.get(language)
    if fallback and fallback.exists() and fallback.stat().st_size > 0:
        return fallback
    return None


def _synthesize_with_piper_python(clean_text: str, model_path: Path) -> Optional[bytes]:
    if importlib.util.find_spec("piper_tts") is None and importlib.util.find_spec("piper") is None:
        return None
    try:
        from piper_tts.config import SynthesisConfig
        from piper_tts.voice import PiperVoice
    except ImportError:
        SynthesisConfig = None  # type: ignore
        from piper.voice import PiperVoice  # type: ignore

    key = str(model_path.resolve())
    voice = _PIPER_VOICE_CACHE.get(key)
    if voice is None:
        voice = PiperVoice.load(key)
        _PIPER_VOICE_CACHE[key] = voice

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav_file:
        if SynthesisConfig is not None:
            syn_cfg = SynthesisConfig(length_scale=1.05, sentence_silence=0.15)
            voice.synthesize_wav(clean_text, wav_file, syn_config=syn_cfg)
        else:
            voice.synthesize_wav(clean_text, wav_file)
    wav_bytes = buf.getvalue()
    return wav_bytes if len(wav_bytes) > 44 else None


def _synthesize_with_edge_tts(clean_text: str, language: str) -> Optional[tuple[bytes, str]]:
    if importlib.util.find_spec("edge_tts") is None:
        return None
    import edge_tts

    voice_name = {
        "kn": EDGE_TTS_KN_VOICE,
        "hi": EDGE_TTS_HI_VOICE,
        "en": EDGE_TTS_EN_VOICE,
    }.get(language, EDGE_TTS_EN_VOICE)

    async def _run() -> bytes:
        communicate = edge_tts.Communicate(clean_text, voice_name, rate="-5%")
        chunks: list[bytes] = []
        async for chunk in communicate.stream():
            if chunk.get("type") == "audio" and chunk.get("data"):
                chunks.append(chunk["data"])
        return b"".join(chunks)

    try:
        audio_bytes = asyncio.run(_run())
    except RuntimeError:
        loop = asyncio.new_event_loop()
        try:
            audio_bytes = loop.run_until_complete(_run())
        finally:
            loop.close()
    except Exception:
        return None

    if not audio_bytes:
        return None
    return audio_bytes, voice_name


def synthesize_speech_bytes(text: str, language: str = "en") -> dict:
    """
    Sanitizes text for natural speech and synthesizes audio:
    - 'en' / 'hi': offline Piper TTS (`piper_tts` Python library or `piper` CLI) first, then edge-tts fallback.
    - 'kn': configurable local Kannada TTS (`KANNADA_TTS_URL` / `KANNADA_TTS_CMD` / `PIPER_KN_MODEL`),
      then online `edge-tts` (`kn-IN-SapnaNeural`), then graceful browser fallback.
    Never raises 500.
    """
    lang = language if language in ("en", "hi", "kn") else "en"
    clean_text = clean_text_for_speech(text, lang)
    if not clean_text:
        return {
            "available": False,
            "language": lang,
            "route": "empty_text",
            "cleaned_text": "",
            "fallback": "browser",
            "reason": "No text provided for speech synthesis.",
        }

    cache_key = (lang, clean_text)
    if cache_key in _TTS_AUDIO_CACHE:
        cached_bytes, cached_mime, cached_route = _TTS_AUDIO_CACHE[cache_key]
        return {
            "available": True,
            "audio_bytes": cached_bytes,
            "media_type": cached_mime,
            "route": f"cache({cached_route})",
            "cleaned_text": clean_text,
        }

    def _cache_and_return(audio_bytes: bytes, media_type: str, route: str) -> dict:
        if len(_TTS_AUDIO_CACHE) >= 48:
            _TTS_AUDIO_CACHE.pop(next(iter(_TTS_AUDIO_CACHE)))
        _TTS_AUDIO_CACHE[cache_key] = (audio_bytes, media_type, route)
        return {
            "available": True,
            "audio_bytes": audio_bytes,
            "media_type": media_type,
            "route": route,
            "cleaned_text": clean_text,
        }

    # 1. Configurable local/external Kannada TTS
    if lang == "kn":
        kn_url = os.getenv("KANNADA_TTS_URL", "").strip()
        if kn_url:
            try:
                with httpx.Client(timeout=12.0) as client:
                    resp = client.post(kn_url, json={"text": clean_text, "language": "kn"})
                    resp.raise_for_status()
                    if resp.content:
                        return {
                            "available": True,
                            "audio_bytes": resp.content,
                            "media_type": resp.headers.get("content-type", "audio/wav"),
                            "route": "indic-tts-url:kn",
                            "cleaned_text": clean_text,
                        }
            except Exception:
                pass

        kn_cmd = os.getenv("KANNADA_TTS_CMD", "").strip()
        if kn_cmd:
            tmp_out: Optional[Path] = None
            try:
                with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
                    tmp_out = Path(tmp.name)
                if "{out}" in kn_cmd:
                    formatted = kn_cmd.format(text=clean_text, out=str(tmp_out))
                    args = shlex.split(formatted, posix=(os.name != "nt"))
                    subprocess.run(args, check=True, timeout=25)
                else:
                    args = shlex.split(kn_cmd, posix=(os.name != "nt"))
                    subprocess.run(args, input=clean_text.encode("utf-8"), check=True, timeout=25)
                if tmp_out.exists() and tmp_out.stat().st_size > 0:
                    return {
                        "available": True,
                        "audio_bytes": tmp_out.read_bytes(),
                        "media_type": "audio/wav",
                        "route": "indic-tts-cmd:kn",
                        "cleaned_text": clean_text,
                    }
            except Exception:
                pass
            finally:
                if tmp_out and tmp_out.exists():
                    try:
                        tmp_out.unlink()
                    except OSError:
                        pass

    # 2. Offline Piper TTS (Python piper_tts first, then CLI binary)
    piper_model = _resolve_piper_model(lang)
    if piper_model:
        try:
            wav_bytes = _synthesize_with_piper_python(clean_text, piper_model)
            if wav_bytes:
                return _cache_and_return(wav_bytes, "audio/wav", f"piper:{piper_model.name}")
        except Exception:
            pass

        piper_bin = _resolve_piper_binary()
        if piper_bin:
            tmp_wav: Optional[Path] = None
            try:
                with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
                    tmp_wav = Path(tmp.name)
                subprocess.run(
                    [piper_bin, "-m", str(piper_model), "-f", str(tmp_wav)],
                    input=clean_text.encode("utf-8"),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    check=True,
                    timeout=25,
                )
                if tmp_wav.exists() and tmp_wav.stat().st_size > 0:
                    return {
                        "available": True,
                        "audio_bytes": tmp_wav.read_bytes(),
                        "media_type": "audio/wav",
                        "route": f"piper-cli:{piper_model.name}",
                        "cleaned_text": clean_text,
                    }
            except Exception:
                pass
            finally:
                if tmp_wav and tmp_wav.exists():
                    try:
                        tmp_wav.unlink()
                    except OSError:
                        pass

    # 3. Online fallback via edge-tts (great for Kannada kn-IN-SapnaNeural and when Piper model is absent)
    edge_res = _synthesize_with_edge_tts(clean_text, lang)
    if edge_res is not None:
        audio_bytes, voice_name = edge_res
        return _cache_and_return(audio_bytes, "audio/mpeg", f"edge-tts:{voice_name}")

    env_hint = {
        "en": "PIPER_EN_MODEL",
        "hi": "PIPER_HI_MODEL",
        "kn": "KANNADA_TTS_CMD / edge-tts",
    }[lang]
    return {
        "available": False,
        "language": lang,
        "route": "browser_fallback",
        "cleaned_text": clean_text,
        "fallback": "browser",
        "reason": f"No offline or online TTS backend available ({env_hint}); using browser speechSynthesis.",
    }


def warmup_voice_models() -> dict:
    """Preloads Piper en/hi models and local faster-whisper into memory on startup."""
    status = {"piper_en": False, "piper_hi": False, "whisper": False}
    for lang, key in (("en", "piper_en"), ("hi", "piper_hi")):
        model_path = _resolve_piper_model(lang)
        if model_path:
            try:
                from piper_tts.voice import PiperVoice

                resolved = str(model_path.resolve())
                if resolved not in _PIPER_VOICE_CACHE:
                    _PIPER_VOICE_CACHE[resolved] = PiperVoice.load(resolved)
                status[key] = True
            except Exception:
                pass
    if importlib.util.find_spec("faster_whisper") is not None:
        try:
            _get_faster_whisper_model()
            status["whisper"] = True
        except Exception:
            pass
    return status
