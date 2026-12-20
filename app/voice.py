import logging
import time

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app import config
from app.db import get_db
from app.engine import handle_turn
from app.models import CallSession
from app.speech_text import normalize_transcript
from app.stt import transcribe as stt_transcribe

logger = logging.getLogger("emi_agent")
router = APIRouter()
MAX_AUDIO_BYTES = 5 * 1024 * 1024


def transcribe(*args, **kwargs):
    """Wrapper around STT provider for easy substitution in tests."""
    return stt_transcribe(*args, **kwargs)



@router.post("/calls/{session_id}/voice")
def voice_turn(
    session_id: str,
    audio: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """Process one completed browser recording as a single conversational turn."""
    turn_started = time.perf_counter()

    session = db.get(CallSession, session_id)
    if not session:
        raise HTTPException(404, "Unknown session")

    data = audio.file.read(MAX_AUDIO_BYTES + 1)
    if not data:
        raise HTTPException(422, "Audio recording is empty")
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "Audio too large")

    t0 = time.perf_counter()
    try:
        heard = transcribe(
            data,
            audio.filename or "audio.webm",
            language=config.STT_LANGUAGE,
            prompt=f"{session.customer.full_name}. EMI, PAN, overdue, penalty, interest, birth year.",
        )
    except Exception as exc:  # provider or network failure
        logger.warning("speech-to-text failed: %r", exc)
        raise HTTPException(502, "Speech-to-text failed")
    t1 = time.perf_counter()

    customer_text = normalize_transcript(heard)
    if not customer_text.strip():
        raise HTTPException(422, "No speech detected in audio recording")

    result = handle_turn(db, session, customer_text)
    t2 = time.perf_counter()
    return {
        "heard": heard,
        "customer_text": customer_text,
        "reply": result.reply,
        "state": result.state,
        "ended": result.ended,
        "disposition": result.disposition,
        "hold_seconds": result.hold_seconds,
        "timings_ms": {
            "stt": round((t1 - t0) * 1000),
            "agent": round((t2 - t1) * 1000),
            "total_turn": round((t2 - turn_started) * 1000),
        },
    }
