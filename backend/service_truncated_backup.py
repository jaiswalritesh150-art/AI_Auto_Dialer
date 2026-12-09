
def _initiate_attempt(queue_item, attempt, db):
    """Initiate provider call and persist its result."""

    try:
        call = initiate_call(
            phone=queue_item.phone,
            queue_id=queue_item.id,
            attempt_id=attempt.id
        )
    except Exception as exc:
        now = _utcnow()

        attempt.status = "failed"
        attempt.failure_reason = (
            f"Telephony initiation outcome uncertain: {str(exc)}"
        )
        attempt.ended_at = now
        attempt.duration_seconds = 0

        queue_item.status = "failed"
        queue_item.completed_at = now
        queue_item.failure_reason = attempt.failure_reason

        db.commit()

        return {
            "success": False,
            "queue_id": queue_item.id,
            "phone": queue_item.phone,
            "queue_status": queue_item.status,
            "attempt_id": attempt.id,
            "attempt_number": attempt.attempt_number,
            "attempt_status": attempt.status,
            "duration_seconds": 0,
            "retry": False,
            "failure_reason": attempt.failure_reason
        }

    if not isinstance(call, dict):
        call = {
            "success": False,
            "message": "Invalid telephony provider response",
            "retryable": False
        }

    if not call.get("success"):
        now = _utcnow()

        attempt.status = "failed"
        attempt.failure_reason = call.get("message")
        attempt.ended_at = now
        attempt.duration_seconds = 0

        retry = (
            bool(call.get("retryable", False))
            and attempt.attempt_number < MAX_ATTEMPTS
        )

        if retry:
            queue_item.status = "queued"
            queue_item.completed_at = None
            queue_item.failure_reason = call.get("message")
        else:
            queue_item.status = "failed"
            queue_item.completed_at = now
            queue_item.failure_reason = call.get("message")

        db.commit()

        return {
            "success": False,
            "queue_id": queue_item.id,
            "phone": queue_item.phone,
            "queue_status": queue_item.status,
            "attempt_id": attempt.id,
            "attempt_number": attempt.attempt_number,
            "attempt_status": attempt.status,
            "duration_seconds": 0,
            "retry": retry,
            "failure_reason": attempt.failure_reason
        }

    attempt.provider = call.get("provider")
    attempt.provider_call_id = call.get("call_id")
    attempt.status = "initiated"

    db.commit()
    db.refresh(attempt)

    # Mock calls are simulations, not actual customer conversations.
    if call.get("mode") == "mock":
        finalized = handle_call_result(
            queue_id=queue_item.id,
            attempt_id=attempt.id,
            status="completed",
            result="simulated_success",
            failure_reason=None,
            db=db,
            duration_seconds=0
        )

        return {
            "success": True,
            **finalized,
            "phone": queue_item.phone,
            "provider": attempt.provider,
            "provider_call_id": attempt.provider_call_id,
            "simulated": True
        }

    return {
        "success": True,
        "queue_id": queue_item.id,
        "phone": queue_item.phone,
        "queue_status": queue_item.status,
        "attempt_id": attempt.id,
        "attempt_number": attempt.attempt_number,
        "attempt_status": attempt.status,
        "provider": attempt.provider,
        "provider_call_id": attempt.provider_call_id,
        "started_at": attempt.started_at
    }
