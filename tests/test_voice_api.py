import pytest
from fastapi.testclient import TestClient

from app import config
from app.db import get_db
from app.models import CallEvent, CallSession
from app.main import app


@pytest.fixture
def client(db, customer):
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def start(client):
    return client.post("/calls", json={"account_id": "ACC-88392"}).json()["session_id"]


def send(client, sid, audio=b"x" * 10):
    return client.post(
        f"/calls/{sid}/voice",
        files={"audio": ("a.webm", audio, "audio/webm")},
    )


def test_silent_transcript_is_rejected_without_mutating_session(client, db, monkeypatch):
    sid = start(client)
    session = db.get(CallSession, sid)
    before = (
        session.state, session.verified, session.verify_attempts, session.warnings_given,
        session.silence_count, list(session.history), session.disposition, session.ended_at,
        db.query(CallEvent).filter(CallEvent.session_id == sid).count(),
    )
    monkeypatch.setattr("app.voice.transcribe", lambda data, filename="audio.webm", *args, **kwargs: "  ")
    response = send(client, sid)
    assert response.status_code == 422
    assert response.json()["detail"] == "No speech detected in audio recording"

    db.expire(session)
    session = db.get(CallSession, sid)
    after = (
        session.state, session.verified, session.verify_attempts, session.warnings_given,
        session.silence_count, list(session.history), session.disposition, session.ended_at,
        db.query(CallEvent).filter(CallEvent.session_id == sid).count(),
    )
    assert after == before


def test_empty_audio_is_rejected_before_stt_without_mutating_session(client, db, monkeypatch):
    called = False
    sid = start(client)
    session = db.get(CallSession, sid)
    before = (
        session.state, session.verified, session.verify_attempts, session.warnings_given,
        session.silence_count, list(session.history), session.disposition, session.ended_at,
        db.query(CallEvent).filter(CallEvent.session_id == sid).count(),
    )

    def should_not_transcribe(*args, **kwargs):
        nonlocal called
        called = True
        return ""

    monkeypatch.setattr("app.voice.transcribe", should_not_transcribe)
    response = send(client, sid, audio=b"")
    assert response.status_code == 422
    assert response.json()["detail"] == "Audio recording is empty"
    assert called is False

    db.expire(session)
    session = db.get(CallSession, sid)
    after = (
        session.state, session.verified, session.verify_attempts, session.warnings_given,
        session.silence_count, list(session.history), session.disposition, session.ended_at,
        db.query(CallEvent).filter(CallEvent.session_id == sid).count(),
    )
    assert after == before


def test_short_nonempty_audio_is_sent_to_stt(client, monkeypatch):
    received = {}

    def transcribe(data, filename="audio.webm", **kwargs):
        received["data"] = data
        received["filename"] = filename
        return "yes"

    monkeypatch.setattr("app.voice.transcribe", transcribe)
    response = send(client, start(client), audio=b"tiny")
    assert response.status_code == 200
    assert response.json()["heard"] == "yes"
    assert response.json()["customer_text"] == "yes"
    timings = response.json()["timings_ms"]
    assert {"stt", "agent", "total_turn"} <= timings.keys()
    assert timings["total_turn"] >= timings["stt"]
    assert received == {"data": b"tiny", "filename": "a.webm"}


def test_spoken_stop_calling_ends_the_call(client, monkeypatch):
    monkeypatch.setattr("app.voice.transcribe", lambda data, filename="audio.webm", *args, **kwargs: "please stop calling me")
    r = send(client, start(client)).json()
    assert r["ended"] is True and r["disposition"] == "DO_NOT_CALL"


def test_speech_to_text_failure_returns_502(client, monkeypatch):
    def boom(data, filename="audio.webm", *args, **kwargs):
        raise RuntimeError("provider down")
    monkeypatch.setattr("app.voice.transcribe", boom)
    assert send(client, start(client)).status_code == 502


def test_text_turn_returns_hold_duration(client):
    sid = start(client)
    response = client.post(f"/calls/{sid}/turn", json={"text": "hold on a moment"})
    assert response.status_code == 200
    assert response.json()["hold_seconds"] > 0


def test_voice_turn_returns_hold_duration(client, monkeypatch):
    monkeypatch.setattr(
        "app.voice.transcribe",
        lambda data, filename="audio.webm", **kwargs: "could you give me two minutes",
    )
    response = send(client, start(client))
    assert response.status_code == 200
    assert response.json()["hold_seconds"] > 0




def test_voice_provider_error_does_not_log_exception_text(client, monkeypatch, caplog):
    def boom(data, filename="audio.webm", *args, **kwargs):
        raise RuntimeError("customer PAN ABCDE1234F provider-token=supersecret")
    monkeypatch.setattr("app.voice.transcribe", boom)
    response = send(client, start(client))
    assert response.status_code == 502
    assert "ABCDE1234F" not in caplog.text
    assert "supersecret" not in caplog.text


def test_call_creation_exception_logs_type_only_not_account_or_traceback(client, db, monkeypatch, caplog):
    account = "ACC-88392"
    monkeypatch.setattr("app.main.start_call", lambda *args, **kwargs: (_ for _ in ()).throw(
        RuntimeError("sensitive customer data must not appear in logs")
    ))
    response = client.post("/calls", json={"account_id": account})
    assert response.status_code == 500
    assert account not in caplog.text
    assert "sensitive customer data" not in caplog.text
    assert "Traceback" not in caplog.text


def test_observability_endpoints_are_admin_protected_and_process_local(client):
    assert client.get("/observability/overview").status_code == 401
    headers = {"X-API-Key": config.ADMIN_API_KEY}
    overview = client.get("/observability/overview", headers=headers)
    assert overview.status_code == 200
    body = overview.json()
    assert body["storage"] == "process-local"
    assert body["deployment_scope"] == "single-process"
    assert body["buffer_size"] > 0
    assert client.get("/observability/logs", headers=headers).status_code == 200


def test_request_trace_id_is_returned_and_recorded(client):
    response = client.get("/health", headers={"X-Trace-ID": "testtrace123"})
    assert response.status_code == 200
    assert response.headers["X-Trace-ID"] == "testtrace123"
