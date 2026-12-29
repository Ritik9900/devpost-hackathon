"""The witness on Gemini Live: one Twilio media stream, two Gemini sessions.

- The listener hears the call and returns a transcript. Its own replies are discarded, so nothing
  said on the call can make the witness speak.
- The voice hears nothing from the call. It only reads out the lines the state machine sends.

Media Streams cannot reconnect, so when the stream ends the session is finished at once.
"""

import asyncio
import base64
import contextlib
import json
from contextlib import AsyncExitStack
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.api.deps import Services
from app.domain.conversation import Voice
from app.domain.persona import listener_persona
from app.integrations.audio import TWILIO_RATE, ulaw_to_pcm16
from app.integrations.gemini.live import HeardText, TurnComplete, VoiceAgent
from app.integrations.twilio.relay_messages import Setup
from app.observability.log import log_event
from app.services.gemini_channel import GeminiChannel
from app.services.live_session import LiveSession

router = APIRouter()

START_TIMEOUT_SECONDS = 10.0
BATCH_BYTES = TWILIO_RATE // 10  # 100 ms of mu-law


@router.websocket("/twilio/witness/stream")
async def witness_stream(ws: WebSocket) -> None:
    svc: Services = ws.app.state.services
    voices = svc.voices
    # [VERIFY] milestone 0: that Twilio signs Media Streams handshakes as it does Relay ones.
    if voices is None or not svc.signature.websocket_is_valid(ws):
        await ws.close(code=1008)
        return
    await ws.accept()
    try:
        start = await asyncio.wait_for(_wait_for_start(ws), timeout=START_TIMEOUT_SECONDS)
    except (TimeoutError, WebSocketDisconnect):
        return
    details = start.get("start") or {}
    params = details.get("customParameters") or {}
    stream_sid = str(start.get("streamSid") or "")
    setup = Setup(
        session_id=stream_sid,
        call_sid=str(details.get("callSid") or ""),
        caller="",
        direction="inbound",
        custom_parameters={str(k): str(v) for k, v in params.items()},
    )
    opened = await svc.sessions.open(setup)
    if opened is None:
        await ws.close(code=1008)
        return
    session, is_new = opened

    sending = asyncio.Lock()  # the voice pumps and this loop may send at the same time

    async def send(message: dict[str, Any]) -> None:
        async with sending:
            await ws.send_text(json.dumps(message))

    async def close() -> None:
        with contextlib.suppress(Exception):
            await ws.close()

    settings = svc.settings
    try:
        async with AsyncExitStack() as stack:
            listener = await stack.enter_async_context(
                voices.connect(listener_persona(settings.wake_phrases))
            )
            channel = GeminiChannel(
                voices=voices,
                voice_names={
                    Voice.WITNESS: settings.gemini_witness_voice,
                    Voice.PRACTICE_REP: settings.sim_rep_voice,
                },
                stack=stack,
                send=send,
                stream_sid=stream_sid,
                played=session.speech_played,
                close=close,
            )
            await channel.open()
            session.attach(channel)
            if is_new:
                await session.start()
                if session.greeting:
                    await channel.say(session.greeting, 0)  # the greeting is not a machine line
            hearing = asyncio.create_task(_listen(listener, session))
            try:
                await _receive(ws, listener, channel, session)
            finally:
                hearing.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await hearing
                await channel.shutdown()
    except WebSocketDisconnect:
        pass
    except Exception as error:  # Gemini refused or dropped a session
        log_event(
            "witness_stream_failed", session_id=session.session_id, error=type(error).__name__
        )
    finally:
        session.detach()
        await svc.sessions.stream_ended(session)


async def _receive(
    ws: WebSocket, listener: VoiceAgent, channel: GeminiChannel, session: LiveSession
) -> None:
    inbound = bytearray()
    async for raw in ws.iter_text():
        message = _parse(raw)
        event = message.get("event")
        if event == "media":
            media = message.get("media") or {}
            if media.get("track", "inbound") != "inbound":
                continue
            with contextlib.suppress(ValueError):
                inbound += base64.b64decode(media.get("payload") or "")
            if len(inbound) >= BATCH_BYTES:
                chunk, inbound = bytes(inbound), bytearray()
                await listener.send_audio(ulaw_to_pcm16(chunk), TWILIO_RATE)
        elif event == "dtmf":
            digit = str((message.get("dtmf") or {}).get("digit") or "")
            if channel.speaking:  # only a keypress stops the witness mid-line
                await channel.clear()
                await session.interrupted()
            await session.pressed(digit)
        elif event == "mark":
            await channel.on_mark(str((message.get("mark") or {}).get("name") or ""))
        elif event == "stop":
            return


async def _listen(listener: VoiceAgent, session: LiveSession) -> None:
    """Turn the listener's transcript into what the witness heard: partial, then final."""
    pieces: list[str] = []
    async for event in listener.events():
        match event:
            case HeardText(text=text, finished=finished):
                pieces.append(text)
                so_far = "".join(pieces).strip()
                if so_far:
                    await session.heard(so_far, final=finished)
                if finished:
                    pieces.clear()
            case TurnComplete():
                so_far = "".join(pieces).strip()
                pieces.clear()
                if so_far:
                    await session.heard(so_far, final=True)
            case _:
                pass  # the listener's own speech never reaches the call


async def _wait_for_start(ws: WebSocket) -> dict[str, Any]:
    while True:
        message = _parse(await ws.receive_text())
        if message.get("event") == "start":
            return message


def _parse(raw: str) -> dict[str, Any]:
    try:
        message = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return message if isinstance(message, dict) else {}
