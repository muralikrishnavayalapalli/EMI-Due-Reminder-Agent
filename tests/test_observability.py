import pytest
from fastapi.testclient import TestClient

from app import config
from app.observability import record, safe_fields, safe_text, snapshot, trace_snapshot, span
from app.main import app


def test_safe_fields_default_redacts_transcript_pii_and_secrets():
    clean = safe_fields({
        "stage": "stt", "duration_ms": 18, "transcript": "customer said hello",
        "account_id": "1234567890", "api_key": "secret-value", "error_type": "RuntimeError",
    })
    assert clean == {"stage": "stt", "duration_ms": 18, "error_type": "RuntimeError"}


def test_safe_text_masks_long_numbers_pan_and_credentials():
    result = safe_text("PAN ABCDE1234F account 1234567890 token=abc")
    assert "ABCDE1234F" not in result
    assert "1234567890" not in result
    assert "token=abc" not in result


def test_record_and_trace_snapshot_keep_only_safe_metadata():
    item = record("test.event", {"stage": "unit", "duration_ms": 4, "customer_name": "Example"})
    rows = trace_snapshot(item["trace_id"])
    assert rows and rows[-1]["event"] == "test.event"
    assert "customer_name" not in rows[-1]


def test_span_records_start_and_end():
    with span("unit-test", {"stage": "unit-test"}):
        pass
    assert any(row.get("stage") == "unit-test" and row["event"] == "span.end" for row in snapshot())


def test_observability_api_requires_admin_key():
    client = TestClient(app)
    assert client.get("/observability/overview").status_code == 401
    response = client.get("/observability/overview", headers={"X-API-Key": config.ADMIN_API_KEY})
    assert response.status_code == 200
    assert response.json()["storage"] == "process-local"
    assert response.json()["deployment_scope"] == "single-process"
