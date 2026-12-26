"""Conversation Relay WebSocket (AGENTS.md 7.4).

One sending queue per connection, so timers and the receive loop never write at the same time.
"""

import asyncio
import contextlib
import json
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.api.deps import Services
from app.observability.log import log_event

router = APIRouter()


@router.websocket("/twilio/relay")
async def relay(ws: WebSocket) -> None:
    svc: Services = ws.app.state.services
    if not svc.signature.websocket_is_valid(ws):
        await ws.close(code=1008)
        return
    await ws.accept()

    try:
        setup = json.loads(await ws.receive_text())
    except (WebSocketDisconnect, json.JSONDecodeError):
        return
    session = svc.sessions.open_or_resume(setup if isinstance(setup, dict) else {})
    if session is None:
        await ws.send_text(json.dumps({"type": "end"}))
        await ws.close()
        return

    outbox: asyncio.Queue[dict[str, Any]] = asyncio.Queue()

    async def sender() -> None:
        while True:
            message = await outbox.get()
            try:
                await ws.send_text(json.dumps(message))
            finally:
                outbox.task_done()

    send_task = asyncio.create_task(sender())
    session.attach(outbox.put)
    try:
        async for raw in ws.iter_text():
            try:
                message = json.loads(raw)
            except json.JSONDecodeError:
                log_event("bad_message", session_id=session.session_id)
                continue
            if isinstance(message, dict):
                await session.handle(message)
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
