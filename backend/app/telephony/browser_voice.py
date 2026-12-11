
import asyncio
import base64
import binascii
import logging
from datetime import datetime

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import func

from app.database import SessionLocal
from app.models import CallQueue, CallAttempt, CallIntelligence
from app.ai.gemini_live import GeminiLiveSession

router = APIRouter()
logger = logging.getLogger(__name__)


@router.websocket("/api/v1/telephony/browser-voice")
async def browser_voice(websocket: WebSocket):

    await websocket.accept()
    logger.info("[BROWSER VOICE] WebSocket connected")

    db = SessionLocal()

    gemini = None
    attempt = None
    receive_task = None
    incoming_task = None

    transcript_parts = []
    started_at = datetime.utcnow()
    session_failed = False

    async def send_error(message):
        try:
            await websocket.send_json({
                "type": "error",
                "message": str(message)[:300]
            })
        except Exception:
            logger.warning(
                "[BROWSER VOICE] Could not send error to browser"
            )

    try:
        # 1. RECEIVE START MESSAGE

        message = await websocket.receive_json()

        if message.get("type") != "start":
            await send_error("Send a start message first.")
            return

        try:
            queue_id = int(message.get("queue_id", 0))
        except (TypeError, ValueError):
            await send_error("Invalid queue ID.")
            return

        if queue_id <= 0:
            await send_error("Invalid queue ID.")
            return

        queue_item = db.query(CallQueue).filter(
            CallQueue.id == queue_id
        ).first()

        if not queue_item:
            await send_error(
                "Selected call queue item was not found."
            )
            return

        # 2. CREATE CALL ATTEMPT

        previous_attempts = db.query(
            func.count(CallAttempt.id)
        ).filter(
            CallAttempt.queue_id == queue_id
        ).scalar() or 0

        attempt = CallAttempt(
            queue_id=queue_id,
            attempt_number=previous_attempts + 1,
            status="started",
            provider="browser_demo",
            started_at=started_at
        )

        db.add(attempt)
        db.commit()
        db.refresh(attempt)

        logger.info(
            "[BROWSER VOICE] Attempt created: %s",
            attempt.id
        )

        # 3. CONNECT GEMINI LIVE

        gemini = GeminiLiveSession(
            system_instruction=(
                "You are a professional multilingual AI voice "
                "assistant representing Cloud Inn Tech. "
                "This is a browser-based voice demonstration, "
                "not a real phone call. "

                "You can communicate fluently in Hindi and English. "
                "If the user speaks Hindi, respond naturally in Hindi. "
                "If the user speaks English, respond in English. "
                "If the user speaks Hinglish, respond naturally "
                "in Hinglish. "

                "Always understand and follow the language used "
                "by the user. Do not force English when the user "
                "is speaking Hindi. "

                "Use a natural, friendly and professional Indian "
                "speaking style. Speak clearly and naturally. "

                "Greet the user politely. Understand their software, "
                "cloud and IT requirements. Ask one question at a time. "
                "Keep your responses clear, concise and conversational. "

                "Do not invent prices, promises or company information. "
                "If you do not know something, say so. "

                "Respond naturally using audio."
            )
        )

        await gemini.connect()

        logger.info("[BROWSER VOICE] Gemini Live connected")

        await websocket.send_json({
            "type": "started",
            "attempt_id": attempt.id,
            "queue_id": queue_id,
            "provider": "browser_demo"
        })

        # 4. GEMINI RESPONSE LISTENER

        async def forward_gemini_responses():

            logger.info(
                "[BROWSER VOICE] Gemini listener started"
            )

            try:
                while True:

                    # Continue receiving after every model turn.
                    response = await gemini.session._receive()

                    if response is None:
                        continue

                    text_parts = GeminiLiveSession.extract_text(
                        response
                    )

                    for text_part in text_parts:

                        transcript_parts.append(
                            "AI Agent: " + text_part
                        )

                        await websocket.send_json({
                            "type": "transcript",
                            "speaker": "AI Agent",
                            "text": text_part
                        })

                    audio_chunks = GeminiLiveSession.extract_audio(
                        response
                    )

                    for audio_chunk in audio_chunks:

                        if not audio_chunk:
                            continue

                        encoded_audio = base64.b64encode(
                            audio_chunk
                        ).decode("ascii")

                        await websocket.send_json({
                            "type": "audio",
                            "data": encoded_audio
                        })

            except asyncio.CancelledError:
                logger.info(
                    "[BROWSER VOICE] Gemini listener cancelled"
                )
                raise

            except Exception:
                logger.exception(
                    "[BROWSER VOICE] Gemini listener failed"
                )
                raise

        receive_task = asyncio.create_task(
            forward_gemini_responses()
        )

        # 5. SEND INITIAL GREETING

        await gemini.send_text(
            "Greet the user and introduce yourself as the "
            "Cloud Inn Tech AI assistant. "
            "Ask how you can help with their IT or cloud needs. "
            "Use Hindi, English or Hinglish naturally."
        )

        logger.info(
            "[BROWSER VOICE] Initial greeting sent"
        )

        # 6. HANDLE BROWSER MESSAGES

        while True:

            incoming_task = asyncio.create_task(
                websocket.receive_json()
            )

            done, _ = await asyncio.wait(
                {incoming_task, receive_task},
                return_when=asyncio.FIRST_COMPLETED
            )

            if receive_task in done:

                incoming_task.cancel()

                try:
                    await incoming_task
                except (asyncio.CancelledError, WebSocketDisconnect):
                    pass

                if receive_task.cancelled():
                    raise RuntimeError(
                        "Gemini listener was cancelled unexpectedly."
                    )

                listener_error = receive_task.exception()

                if listener_error is not None:
                    raise RuntimeError(
                        "Gemini listener failed: "
                        f"{type(listener_error).__name__}: "
                        f"{listener_error}"
                    ) from listener_error

                raise RuntimeError(
                    "Gemini listener exited unexpectedly."
                )

            incoming = await incoming_task
            incoming_task = None

            message_type = incoming.get("type")

            logger.info(
                "[BROWSER VOICE] Incoming message: %s",
                message_type
            )

            # MICROPHONE AUDIO

            if message_type == "audio":

                encoded_audio = incoming.get("data")

                if not isinstance(encoded_audio, str):
                    logger.warning(
                        "[BROWSER VOICE] Invalid audio payload type"
                    )
                    continue

                if not encoded_audio:
                    continue

                try:
                    pcm_audio = base64.b64decode(
                        encoded_audio,
                        validate=True
                    )

                except (binascii.Error, ValueError):
                    logger.warning(
                        "[BROWSER VOICE] Invalid Base64 audio"
                    )
                    await send_error(
                        "Invalid microphone audio encoding."
                    )
                    continue

                if not pcm_audio:
                    continue

                if len(pcm_audio) % 2 != 0:
                    logger.warning(
                        "[BROWSER VOICE] Odd-length PCM audio received"
                    )
                    continue

                await gemini.send_audio(pcm_audio)

            # TEXT MESSAGE

            elif message_type == "text":

                user_text = str(
                    incoming.get("text", "")
                ).strip()

                if user_text:

                    transcript_parts.append(
                        "User: " + user_text
                    )

                    await websocket.send_json({
                        "type": "transcript",
                        "speaker": "User",
                        "text": user_text
                    })

                    await gemini.send_text(user_text)

                    logger.info(
                        "[BROWSER VOICE] Text sent to Gemini"
                    )

            # END SESSION

            elif message_type == "end":

                logger.info(
                    "[BROWSER VOICE] Demo ended by user"
                )
                break

            else:

                logger.warning(
                    "[BROWSER VOICE] Unknown message type: %s",
                    message_type
                )

    except WebSocketDisconnect:

        logger.info(
            "[BROWSER VOICE] Browser disconnected"
        )

        if attempt is not None and attempt.status == "started":
            session_failed = True

    except asyncio.CancelledError:
        raise

    except Exception as exc:

        session_failed = True

        logger.exception(
            "[BROWSER VOICE] Session failed"
        )

        if attempt is not None:

            try:
                attempt.status = "failed"
                attempt.failure_reason = (
                    f"{type(exc).__name__}: {str(exc)}"
                )[:500]

                attempt.ended_at = datetime.utcnow()

                attempt.duration_seconds = max(
                    0,
                    int(
                        (
                            attempt.ended_at - started_at
                        ).total_seconds()
                    )
                )

                db.commit()

            except Exception:
                db.rollback()
                logger.exception(
                    "[BROWSER VOICE] Failed to update attempt"
                )

        await send_error(
            f"{type(exc).__name__}: {str(exc)}"
        )

    finally:

        # 7. CANCEL PENDING BROWSER RECEIVE

        if incoming_task is not None and not incoming_task.done():

            incoming_task.cancel()

            try:
                await incoming_task
            except (
                asyncio.CancelledError,
                WebSocketDisconnect
            ):
                pass
            except Exception:
                pass

        # 8. STOP GEMINI LISTENER

        if receive_task is not None:

            if not receive_task.done():
                receive_task.cancel()

            try:
                await receive_task

            except asyncio.CancelledError:
                pass

            except Exception:
                logger.exception(
                    "[BROWSER VOICE] Listener shutdown error"
                )

        # 9. CLOSE GEMINI SESSION

        if gemini is not None:

            try:
                await gemini.close()

                logger.info(
                    "[BROWSER VOICE] Gemini session closed"
                )

            except Exception:
                logger.exception(
                    "[BROWSER VOICE] Gemini close error"
                )

        # 10. SAVE CALL INTELLIGENCE

        if attempt is not None and attempt.status == "started":

            try:

                ended_at = datetime.utcnow()

                attempt.status = (
                    "failed" if session_failed else "completed"
                )

                attempt.result = (
                    "browser_demo_failed"
                    if session_failed
                    else "browser_demo_completed"
                )

                attempt.ended_at = ended_at

                attempt.duration_seconds = max(
                    0,
                    int(
                        (ended_at - started_at).total_seconds()
                    )
                )

                intelligence = CallIntelligence(
                    queue_id=attempt.queue_id,
                    attempt_id=attempt.id,
                    transcript="\n".join(
                        transcript_parts
                    )[:10000],
                    summary="Browser-based AI voice demonstration.",
                    sentiment="neutral",
                    outcome=attempt.result
                )

                db.add(intelligence)
                db.commit()

                logger.info(
                    "[BROWSER VOICE] Call intelligence saved. "
                    "Attempt ID: %s",
                    attempt.id
                )

            except Exception:

                db.rollback()

                logger.exception(
                    "[BROWSER VOICE] Database save failed"
                )

        # 11. CLEANUP

        db.close()

        try:
            await websocket.close()
        except Exception:
            pass

        logger.info(
            "[BROWSER VOICE] Session cleanup completed"
        )
