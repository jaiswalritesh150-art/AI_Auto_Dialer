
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

    transcript_parts = []
    started_at = datetime.utcnow()

    try:
        # -----------------------------------------
        # 1. RECEIVE START MESSAGE
        # -----------------------------------------

        message = await websocket.receive_json()

        if message.get("type") != "start":
            await websocket.send_json({
                "type": "error",
                "message": "Send a start message first."
            })
            return

        try:
            queue_id = int(message.get("queue_id", 0))
        except (TypeError, ValueError):
            await websocket.send_json({
                "type": "error",
                "message": "Invalid queue ID."
            })
            return

        if queue_id <= 0:
            await websocket.send_json({
                "type": "error",
                "message": "Invalid queue ID."
            })
            return

        queue_item = db.query(CallQueue).filter(
            CallQueue.id == queue_id
        ).first()

        if not queue_item:
            await websocket.send_json({
                "type": "error",
                "message": "Selected call queue item was not found."
            })
            return

        # -----------------------------------------
        # 2. CREATE CALL ATTEMPT
        # -----------------------------------------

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

        # -----------------------------------------
        # 3. CONNECT GEMINI LIVE
        # -----------------------------------------

        gemini = GeminiLiveSession(
            system_instruction=(
                "You are a professional AI assistant representing Cloud Inn Tech. "
                "This is a browser-based voice demonstration, not a real phone call. "
                "Greet the user politely. "
                "Understand their software, cloud and IT requirements. "
                "Ask one question at a time. "
                "Keep your responses natural, clear and concise. "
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

        # -----------------------------------------
        # 4. FORWARD GEMINI RESPONSES TO BROWSER
        # -----------------------------------------

        async def forward_gemini_responses():

            logger.info(
                "[BROWSER VOICE] Gemini response listener started"
            )

            async for response in gemini.receive():

                # Extract generated text
                text_parts = GeminiLiveSession.extract_text(response)

                for text_part in text_parts:

                    transcript_parts.append(
                        "AI Agent: " + text_part
                    )

                    await websocket.send_json({
                        "type": "transcript",
                        "speaker": "AI Agent",
                        "text": text_part
                    })

                # Extract generated audio
                audio_chunks = GeminiLiveSession.extract_audio(
                    response
                )

                for audio_chunk in audio_chunks:

                    encoded_audio = base64.b64encode(
                        audio_chunk
                    ).decode("ascii")

                    await websocket.send_json({
                        "type": "audio",
                        "data": encoded_audio
                    })

            logger.info(
                "[BROWSER VOICE] Gemini response stream ended"
            )

        receive_task = asyncio.create_task(
            forward_gemini_responses()
        )

        # -----------------------------------------
        # 5. INITIAL AI GREETING
        # -----------------------------------------

        await gemini.send_text(
            "Greet the user and introduce yourself as the "
            "Cloud Inn Tech AI assistant. "
            "Ask how you can help with their IT or cloud needs."
        )

        logger.info(
            "[BROWSER VOICE] Initial greeting sent"
        )

        # -----------------------------------------
        # 6. RECEIVE BROWSER MESSAGES
        # -----------------------------------------

        while True:

            incoming = await websocket.receive_json()

            message_type = incoming.get("type")

            logger.info(
                "[BROWSER VOICE] Incoming message: %s",
                message_type
            )

            # -------------------------------------
            # MICROPHONE AUDIO
            # -------------------------------------

            if message_type == "audio":

                encoded_audio = incoming.get("data")

                if not isinstance(encoded_audio, str):
                    logger.warning(
                        "[BROWSER VOICE] Invalid audio payload"
                    )
                    continue

                if not encoded_audio:
                    continue

                try:
                    # Decode Base64 audio
                    pcm_audio = base64.b64decode(
                        encoded_audio,
                        validate=True
                    )

                    if not pcm_audio:
                        continue

                    # Gemini expects mono PCM16 at 16 kHz.
                    # Browser must perform conversion before sending.
                    await gemini.send_audio(pcm_audio)

                except (binascii.Error, ValueError, TypeError):
                    logger.exception(
                        "[BROWSER VOICE] Invalid audio data"
                    )

                    await websocket.send_json({
                        "type": "error",
                        "message": "Invalid microphone audio data."
                    })

                except Exception:
                    logger.exception(
                        "[BROWSER VOICE] Audio forwarding failed"
                    )

                    await websocket.send_json({
                        "type": "error",
                        "message": "Unable to forward audio to AI."
                    })

            # -------------------------------------
            # TEXT MESSAGE
            # -------------------------------------

            elif message_type == "text":

                text = str(
                    incoming.get("text", "")
                ).strip()

                if text:

                    logger.info(
                        "[BROWSER VOICE] User text received"
                    )

                    transcript_parts.append(
                        "User: " + text
                    )

                    await websocket.send_json({
                        "type": "transcript",
                        "speaker": "User",
                        "text": text
                    })

                    await gemini.send_text(text)

                    logger.info(
                        "[BROWSER VOICE] Text sent to Gemini"
                    )

            # -------------------------------------
            # END SESSION
            # -------------------------------------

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
            "[BROWSER VOICE] Client disconnected"
        )

    except Exception as exc:

        logger.exception(
            "[BROWSER VOICE] Session error"
        )

        if attempt is not None:

            try:
                attempt.status = "failed"
                attempt.failure_reason = str(exc)[:500]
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

        try:
            await websocket.send_json({
                "type": "error",
                "message": str(exc)[:300]
            })

        except Exception:
            pass

    finally:

        # -----------------------------------------
        # 7. STOP GEMINI RESPONSE LISTENER
        # -----------------------------------------

        if receive_task is not None:

            receive_task.cancel()

            try:
                await receive_task

            except asyncio.CancelledError:
                pass

            except Exception:
                logger.exception(
                    "[BROWSER VOICE] Listener shutdown error"
                )

        # -----------------------------------------
        # 8. CLOSE GEMINI SESSION
        # -----------------------------------------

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

        # -----------------------------------------
        # 9. SAVE CALL INTELLIGENCE
        # -----------------------------------------

        if attempt is not None and attempt.status == "started":

            try:

                ended_at = datetime.utcnow()

                duration = max(
                    0,
                    int(
                        (ended_at - started_at).total_seconds()
                    )
                )

                attempt.status = "completed"
                attempt.result = "browser_demo_completed"
                attempt.ended_at = ended_at
                attempt.duration_seconds = duration

                intelligence = CallIntelligence(
                    queue_id=attempt.queue_id,
                    attempt_id=attempt.id,
                    transcript="\n".join(
                        transcript_parts
                    )[:10000],
                    summary="Browser-based AI voice demonstration.",
                    sentiment="neutral",
                    outcome="browser_demo_completed"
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

        # -----------------------------------------
        # 10. CLOSE DATABASE AND WEBSOCKET
        # -----------------------------------------

        db.close()

        try:
            await websocket.close()

        except Exception:
            pass

        logger.info(
            "[BROWSER VOICE] Session cleanup completed"
        )
