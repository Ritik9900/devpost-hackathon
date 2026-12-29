"""Conversation Relay WebSocket (AGENTS.md 7.4).

One sending queue per connection, so timers, background extraction and the receive loop never write
to the socket at the same time. Closing the socket does not end the call: Twilio reconnects, and the
session waits for it. Only an `end` message ends our leg.
"""

import asyncio
import contextlib
import json
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.api.deps import Services
from app.integrations.twilio.relay_messages import Setup, parse_inbound
from app.observability.log import log_event
from app.services.channels import RelayChannel

router = APIRouter()

SETUP_TIMEOUT_SECONDS = 10.0


@router.websocket("/twilio/relay")
async def relay(ws: WebSocket) -> None:
    svc: Services = ws.app.state.services
    if not svc.signature.websocket_is_valid(ws):
        await ws.close(code=1008)
        return
    await ws.accept()

    try:
        raw = await asyncio.wait_for(ws.receive_text(), timeout=SETUP_TIMEOUT_SECONDS)
    except (WebSocketDisconnect, TimeoutError):
        return
    setup = parse_inbound(raw)
    opened = await svc.sessions.open(setup) if isinstance(setup, Setup) else None
    if opened is None:
        await ws.send_text(json.dumps({"type": "end"}))
        await ws.close()
        return
    session, is_new = opened

    outbox: asyncio.Queue[dict[str, Any]] = asyncio.Queue()

    async def sender() -> None:
        while True:
            message = await outbox.get()
            try:
                await ws.send_text(json.dumps(message))
            finally:
                outbox.task_done()

    send_task = asyncio.create_task(sender())
    session.attach(RelayChannel(outbox.put, svc.sessions.relay_voice_ids))
    if is_new:
        await session.start()
    try:
        async for raw_message in ws.iter_text():
            await session.handle_raw(raw_message)
            if send_task.done():
                break
    except WebSocketDisconnect:
        pass
    finally:
        svc.sessions.detach(session)
        # Let anything already queued go out before stopping the sender.
        with contextlib.suppress(Exception):
            await asyncio.wait_for(outbox.join(), timeout=1)
        send_task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await send_task
        log_event("relay_disconnected", session_id=session.session_id, call_sid=session.call_sid)
