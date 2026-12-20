"""Speech-to-text via Groq Whisper. 
Returns plain text ('' when nothing was said)."""
import logging
import time
from groq import Groq
from app import config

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
        response_format="verbose_json",   # includes per-segment no_speech_prob
        temperature=0.0,
    )
    if language:                          # None = let the model detect the language
        kwargs["language"] = language
    if prompt:
        kwargs["prompt"] = prompt
    provider_started = time.perf_counter()
    try:
        result = _get_client().audio.transcriptions.create(**kwargs)
    except Exception as exc:
        logger.warning(
            "LATENCY stt_provider_error model=%s filename=%s audio_bytes=%d provider_ms=%d error_type=%s",
            config.STT_MODEL, filename, len(audio), round((time.perf_counter() - provider_started) * 1000),
            type(exc).__name__,
        )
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
    logger.info(
        "LATENCY stt_provider model=%s filename=%s audio_bytes=%d language=%s prompt_chars=%d provider_ms=%d parse_ms=%d total_ms=%d segment_count=%d transcript_chars=%d",
        config.STT_MODEL, filename, len(audio), language, len(prompt or ""), provider_ms,
        parse_ms, provider_ms + parse_ms, segment_count, len(transcript),
    )
    return transcript
