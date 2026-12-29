"""The simulated company and customer numbers: Twilio Media Streams to Gemini Live.

Both numbers point their "a call comes in" webhook here. Only our own numbers and the testers in
SIM_ALLOWED_CALLERS reach a Gemini voice, which keeps strangers from running up the bill.
"""

import asyncio
import contextlib
import json
from typing import Any

from fastapi import APIRouter, Request, Response, WebSocket, WebSocketDisconnect

from app.api.deps import Services, ServicesDep
from app.api.responses import xml
from app.domain.persona import Role
from app.integrations.twilio.twiml import hangup_twiml, media_stream_twiml
from app.observability.log import log_event
from app.services.simulation import Leg
from app.services.voice_bridge import MediaBridge

router = APIRouter()

START_TIMEOUT_SECONDS = 10.0


@router.post("/twilio/sim/inbound")
async def sim_inbound(request: Request, svc: ServicesDep) -> Response:
    form = await svc.signature.check_webhook(request)
    simulation = svc.simulation
    if simulation is None or svc.voices is None:
        return xml(hangup_twiml())
    ticket = await simulation.answer(to=form.get("To", ""), from_=form.get("From", ""))
    if ticket is None:
        return xml(hangup_twiml())
    token = simulation.issue_ticket(ticket)
    log_event("sim_inbound", call_sid=form.get("CallSid", ""), kind=ticket.persona.role.value)
    return xml(media_stream_twiml(host=svc.settings.public_host, token=token))


@router.websocket("/twilio/sim/stream")
async def sim_stream(ws: WebSocket) -> None:
    svc: Services = ws.app.state.services
    simulation, voices = svc.simulation, svc.voices
    # [VERIFY] milestone 0: that Twilio signs Media Streams handshakes as it does Relay ones.
    if simulation is None or voices is None or not svc.signature.websocket_is_valid(ws):
        await ws.close(code=1008)
        return
    await ws.accept()
    try:
        start = await asyncio.wait_for(_wait_for_start(ws), timeout=START_TIMEOUT_SECONDS)
    except (TimeoutError, WebSocketDisconnect):
        return
    params = (start.get("start") or {}).get("customParameters") or {}
    ticket = simulation.claim_ticket(str(params.get("token") or ""))
    if ticket is None:
        log_event("sim_stream_refused", reason="bad_token")
        await ws.close(code=1008)
        return
    leg = Leg.COMPANY if ticket.persona.role is Role.COMPANY else Leg.CUSTOMER
    stream_sid = str(start.get("streamSid") or "")

    async def send(message: dict[str, Any]) -> None:
        await ws.send_text(json.dumps(message))

    def caption(who: str, text: str) -> None:
        simulation.caption(ticket.test_call_id, who, text)

    try:
        async with voices.connect(ticket.persona) as agent:
            bridge = MediaBridge(
                agent=agent,
                stream_sid=stream_sid,
                send=send,
                caption=caption,
                spoke_as=ticket.spoke_as,
                heard_as=ticket.heard_as,
            )
            simulation.agent_connected(ticket.test_call_id, leg, agent)
            if ticket.persona.opening:
                await agent.send_text(ticket.persona.opening)
            pump = asyncio.create_task(bridge.pump())
            try:
                async with asyncio.timeout(svc.settings.sim_max_call_seconds):
                    async for raw in ws.iter_text():
                        if pump.done() or not await bridge.from_twilio(_parse(raw)):
                            break
            finally:
                pump.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await pump
    except (WebSocketDisconnect, TimeoutError):
        pass
    except Exception as error:  # Gemini refused or dropped the session: end this leg quietly
        log_event("sim_stream_failed", error=type(error).__name__, kind=leg.value)
    finally:
        simulation.agent_disconnected(ticket.test_call_id, leg)
        with contextlib.suppress(Exception):
            await ws.close()


async def _wait_for_start(ws: WebSocket) -> dict[str, Any]:
    """Twilio sends `connected`, then `start` with the custom parameters."""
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
