import json
import logging
from datetime import datetime, timezone

logger = logging.getLogger("grading.requests")
logger.setLevel(logging.INFO)
logger.propagate = False

handler = logging.StreamHandler()
handler.setFormatter(logging.Formatter("%(message)s"))
logger.addHandler(handler)

def log_request_completed(
    *,
    request_id: str | None,
    status_code: int,
    latency_ms: int,
    persistence_outcome: str,
    model_version: str | None = None,
    ai_latency_ms: int | None = None,
    error_type: str | None = None,
    failure_stage: str | None = None,
) -> None:
    result = "success" if 200 <= status_code < 300 else "error"

    log_entry = {
        "event": "request_completed",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "request_id": request_id,
        "status_code": status_code,
        "result": result,
        "latency_ms": latency_ms,
        "ai_latency_ms": ai_latency_ms,
        "model_version": model_version,
        "error_type": error_type,
        "failure_stage": failure_stage,
        "persistence_outcome": persistence_outcome,
    }

    logger.info(json.dumps(log_entry, ensure_ascii=False))