"""Speech-to-text via Groq Whisper. Returns plain text ('' when nothing was said)."""
import logging
import time
from groq import Groq
from app import config
from app.observability import record, span

logger = logging.getLogger("emi_agent")
_client: Groq | None = None

def _get_client() -> Groq:
    global _client
    if _client is None:
        _client = Groq(api_key=config.GROQ_API_KEY)
    return _client

def transcribe(
    audio: bytes,
    filename: str = "audio.webm",
    language: str | None = None,
    prompt: str | None = None,
) -> str:
    kwargs = dict(
        file=(filename, audio),
        model=config.STT_MODEL,
        response_format="verbose_json",
        temperature=0.0,
    )
    if language:
        kwargs["language"] = language
    if prompt:
        kwargs["prompt"] = prompt
    provider_started = time.perf_counter()
    try:
        with span("stt.provider", {"stage": "stt", "provider": "groq", "model": config.STT_MODEL,
                                  "input_bytes": len(audio)}):
            result = _get_client().audio.transcriptions.create(**kwargs)
    except Exception as exc:
        # Caller maps the failure to HTTP 502; do not duplicate-log exception contents here.
        record("stt.failure", {"stage": "stt", "error_type": type(exc).__name__,
                               "duration_ms": round((time.perf_counter() - provider_started) * 1000)})
        raise
    provider_ms = round((time.perf_counter() - provider_started) * 1000)

    parse_started = time.perf_counter()
    data = result.model_dump() if hasattr(result, "model_dump") else dict(result)
    segments = data.get("segments") or []

    if segments:
        kept = [s.get("text", "") for s in segments
                if s.get("no_speech_prob", 0.0) < config.STT_NO_SPEECH_MAX]
        transcript = " ".join(t.strip() for t in kept).strip()
        segment_count = len(segments)
    else:
        transcript = (data.get("text") or "").strip()
        segment_count = 0
    parse_ms = round((time.perf_counter() - parse_started) * 1000)
    record("stt.complete", {"stage": "stt", "provider": "groq", "model": config.STT_MODEL,
                            "input_bytes": len(audio), "duration_ms": provider_ms + parse_ms,
                            "segment_count": segment_count, "transcript_chars": len(transcript)})
    logger.info(
        "LATENCY stt_provider model=%s audio_bytes=%d provider_ms=%d parse_ms=%d total_ms=%d segment_count=%d transcript_chars=%d",
        config.STT_MODEL, len(audio), provider_ms, parse_ms, provider_ms + parse_ms,
        segment_count, len(transcript),
    )
    return transcript
