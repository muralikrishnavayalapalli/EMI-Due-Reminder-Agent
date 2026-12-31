import pytest
from fastapi.testclient import TestClient

from app.db import get_db
from app.main import app


@pytest.fixture
def client(db, customer):
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def start(client):
    return client.post("/calls", json={"account_id": "ACC-88392"}).json()["session_id"]


def send(client, sid):
    return client.post(f"/calls/{sid}/voice", files={"audio": ("a.webm", b"x" * 10, "audio/webm")})


def test_silence_is_handled_like_typed_silence(client, monkeypatch):
    monkeypatch.setattr("app.voice.transcribe", lambda data, filename="audio.webm", *args, **kwargs: "")
    r = send(client, start(client)).json()
    assert "still there" in r["reply"] and r["ended"] is False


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


def test_interrupted_assistant_reply_is_marked_in_history(client, db, monkeypatch):
    from app.models import CallSession

    monkeypatch.setattr(
        "app.voice.transcribe",
        lambda data, filename="audio.webm", **kwargs: "please stop calling me",
    )
    sid = start(client)
    response = client.post(
        f"/calls/{sid}/voice",
        files={"audio": ("a.webm", b"x" * 10, "audio/webm")},
        data={"interrupt_at": "20"},
    )
    assert response.status_code == 200
    history = db.get(CallSession, sid).history
    assert history[0]["content"].endswith("[interrupted by customer]")
    assert len(history[0]["content"]) < 80


def test_speech_to_text_knows_the_words_of_a_payment_call(client, monkeypatch):
    prompts = []

    def fake(data, filename="audio.webm", *args, prompt="", **kwargs):
        prompts.append(prompt)
        return "please stop calling me"

    monkeypatch.setattr("app.voice.transcribe", fake)
    send(client, start(client))
    for word in ("Rahul Sharma", "salary credited", "EMI", "PAN", "due date", "extra charges"):
        assert word in prompts[0]
