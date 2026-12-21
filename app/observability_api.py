"""Read-only, admin-protected endpoints for process-local observability."""
import hmac

from fastapi import APIRouter, Depends, Header, HTTPException

from app import config
from app.observability import snapshot, trace_snapshot, BUFFER_SIZE

router = APIRouter(prefix="/observability", tags=["observability"])


def require_observability_key(x_api_key: str = Header(default="")):
    if not hmac.compare_digest(x_api_key, config.ADMIN_API_KEY):
        raise HTTPException(status_code=401, detail="Invalid API key")


@router.get("/overview", dependencies=[Depends(require_observability_key)])
def overview():
    rows = snapshot(500)
    return {"storage": "process-local", "deployment_scope": "single-process",
            "buffer_size": BUFFER_SIZE, "events_in_buffer": len(rows),
            "trace_count": len({row["trace_id"] for row in rows})}


@router.get("/traces", dependencies=[Depends(require_observability_key)])
def traces(limit: int = 100):
    rows = snapshot(limit)
    grouped = {}
    for row in rows:
        grouped.setdefault(row["trace_id"], []).append(row)
    return [{"trace_id": trace_id, "event_count": len(events),
             "started_at": events[0]["at"], "last_event_at": events[-1]["at"],
             "events": events} for trace_id, events in grouped.items()]


@router.get("/traces/{trace_id}", dependencies=[Depends(require_observability_key)])
def trace_detail(trace_id: str):
    events = trace_snapshot(trace_id)
    if not events:
        raise HTTPException(status_code=404, detail="Trace not found in current process buffer")
    return {"trace_id": trace_id, "events": events}


@router.get("/logs", dependencies=[Depends(require_observability_key)])
def logs(limit: int = 100):
    return {"storage": "process-local", "entries": snapshot(limit)}
