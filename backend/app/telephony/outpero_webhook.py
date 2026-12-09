import hashlib
import hmac
import json
import os
import re
import time

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import CallAttempt, CallIntelligence
from app.dialer.service import handle_call_result


router = APIRouter()


def _verify_signature(body: bytes, timestamp: str, signature: str):
    secret = os.getenv("OUTPERO_WEBHOOK_SECRET")

    if not secret:
        raise HTTPException(
            status_code=503,
            detail="Outpero webhook secret is not configured"
        )

    try:
        timestamp_value = int(timestamp)
    except (TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid timestamp")

    if abs(time.time() - timestamp_value) > 300:
        raise HTTPException(status_code=401, detail="Expired webhook")

    if not signature or not signature.startswith("sha256="):
        raise HTTPException(status_code=401, detail="Invalid signature format")

    received_signature = signature.split("=", 1)[1]

    signed_content = (
        timestamp.encode("utf-8")
        + b"."
        + body
    )

    expected_signature = hmac.new(
        secret.encode("utf-8"),
        signed_content,
        hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(
        expected_signature,
        received_signature
    ):
        raise HTTPException(status_code=401, detail="Signature verification failed")


def _parse_datetime(value):
    if not value:
        return None

    try:
        parsed = datetime.fromisoformat(
            str(value).replace("Z", "+00:00")
        )

        if parsed.tzinfo:
            parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)

        return parsed

    except (ValueError, TypeError):
        return None


def _to_text(value):
    if value is None:
        return None

    if isinstance(value, str):
        return value

    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)

    return str(value)


def _format_transcript(value):
    if isinstance(value, str):
        return value

    if isinstance(value, list):
        lines = []

        for item in value:
            if isinstance(item, dict):
                speaker = (
                    item.get("speaker")
                    or item.get("role")
                    or "Speaker"
                )
                message = (
                    item.get("text")
                    or item.get("content")
                    or ""
                )

                if message:
                    lines.append(f"{speaker}: {message}")

            else:
                lines.append(str(item))

        return "\n".join(lines)

    return _to_text(value)


def _find_attempt(db, call_data):
    call_id = call_data.get("call_id")

    if call_id:
        attempt = (
            db.query(CallAttempt)
            .filter(
                CallAttempt.provider == "outpero",
                CallAttempt.provider_call_id == str(call_id)
            )
            .first()
        )

        if attempt:
            return attempt

    pre_call = call_data.get("pre_call") or {}
    external_id = (
        call_data.get("external_id")
        or (
            pre_call.get("external_id")
            if isinstance(pre_call, dict)
            else None
        )
    )

    if external_id:
        match = re.fullmatch(
            r"queue-(\d+)-attempt-(\d+)",
            str(external_id)
        )

        if match:
            queue_id, attempt_id = map(int, match.groups())

            return (
                db.query(CallAttempt)
                .filter(
                    CallAttempt.id == attempt_id,
                    CallAttempt.queue_id == queue_id,
                    CallAttempt.provider == "outpero"
                )
                .first()
            )

    return None


@router.post("/api/v1/webhooks/outpero/post-call")
async def outpero_post_call_webhook(
    request: Request,
    db: Session = Depends(get_db)
):
    body = await request.body()

    _verify_signature(
        body=body,
        timestamp=request.headers.get("X-Outpero-Timestamp"),
        signature=request.headers.get("X-Outpero-Signature")
    )

    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Invalid payload format")

    call_data = payload.get("data")

    if isinstance(call_data, dict):
        call_data = {**payload, **call_data}
    else:
        call_data = payload

    if call_data.get("event") != "call.ended":
        raise HTTPException(status_code=400, detail="Unsupported event")

    attempt = _find_attempt(db, call_data)

    if not attempt:
        return {
            "success": False,
            "matched": False,
            "message": "No matching Outpero call attempt found"
        }

    queue_id = attempt.queue_id

    status = str(call_data.get("status") or "completed").lower()

    if status not in {"completed", "voicemail"}:
        raise HTTPException(status_code=400, detail="Unsupported call status")

    outcome = _to_text(call_data.get("outcome")) or status
    summary = _to_text(call_data.get("summary"))
    transcript = _format_transcript(call_data.get("transcript"))
    captured = call_data.get("captured")

    duration = call_data.get("duration_s")

    try:
        duration = max(0, int(duration)) if duration is not None else None
    except (ValueError, TypeError):
        duration = None

    ended_at = _parse_datetime(call_data.get("ended_at"))

    # Finalize the dialer attempt. Existing duplicate protection is retained.
    result = handle_call_result(
        queue_id=queue_id,
        attempt_id=attempt.id,
        status="completed",
        result=outcome,
        failure_reason=None,
        db=db,
        ended_at=ended_at,
        duration_seconds=duration
    )

    # Save recording and customer information.
    if call_data.get("recording_url"):
        attempt.recording_url = str(call_data["recording_url"])

    attempt.customer_notes = summary or attempt.customer_notes

    # Store captured answers in the existing notes field.
    captured_text = _to_text(captured)

    intelligence_notes = captured_text

    intelligence = (
        db.query(CallIntelligence)
        .filter(CallIntelligence.attempt_id == attempt.id)
        .first()
    )

    if not intelligence:
        intelligence = CallIntelligence(
            queue_id=queue_id,
            attempt_id=attempt.id
        )
        db.add(intelligence)

    intelligence.transcript = transcript
    intelligence.summary = summary
    intelligence.outcome = outcome
    intelligence.customer_notes = intelligence_notes

    db.commit()

    return {
        "success": True,
        "matched": True,
        "queue_id": queue_id,
        "attempt_id": attempt.id,
        "provider_call_id": attempt.provider_call_id,
        "outcome": outcome,
        "duration_seconds": attempt.duration_seconds,
        "duplicate": result.get("duplicate", False)
    }
