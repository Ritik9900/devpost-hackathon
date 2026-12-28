"""Webhooks and the WebSocket handshake with valid and invalid Twilio signatures."""

import json
import xml.etree.ElementTree as ET
from collections.abc import Iterator

import httpx
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from twilio.request_validator import RequestValidator

from app.config import Settings
from app.domain import scripts
from app.main import create_app
from tests.conftest import AUTH_TOKEN, HOST, WAKE

validator = RequestValidator(AUTH_TOKEN)
WS_URL = f"wss://{HOST}/twilio/relay"


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings), base_url=f"https://{HOST}") as test_client:
        yield test_client


def signed_post(
    client: TestClient, path: str, form: dict[str, str], *, valid: bool = True
) -> httpx.Response:
    signature = validator.compute_signature(f"https://{HOST}{path}", form)
    headers = {"X-Twilio-Signature": signature if valid else "bad"}
    return client.post(path, data=form, headers=headers)


def inbound(client: TestClient) -> dict[str, str]:
    response = signed_post(client, "/twilio/voice/inbound", {"CallSid": "CA1", "From": "+15550100"})
    assert response.status_code == 200
    root = ET.fromstring(response.text)
    relay = root.find("Connect/ConversationRelay")
    assert relay is not None
    params = {p.get("name") or "": p.get("value") or "" for p in relay.findall("Parameter")}
    params["welcomeGreeting"] = relay.get("welcomeGreeting") or ""
    return params


def ws_headers() -> dict[str, str]:
    return {"X-Twilio-Signature": validator.compute_signature(WS_URL, {})}


def test_health(client: TestClient) -> None:
    assert client.get("/healthz").status_code == 200
    assert client.get("/readyz").status_code == 200


@pytest.mark.parametrize(
    "path", ["/twilio/voice/inbound", "/twilio/voice/connect-action", "/twilio/voice/status"]
)
def test_bad_signature_is_refused(client: TestClient, path: str) -> None:
    response = signed_post(client, path, {"CallSid": "CA1"}, valid=False)
    assert response.status_code == 403


def test_inbound_returns_relay_with_token(client: TestClient) -> None:
    params = inbound(client)
    assert params["session_id"]
    assert len(params["token"]) >= 32
    assert params["welcomeGreeting"] == scripts.spike_greeting(WAKE)


def test_signature_includes_query_string(client: TestClient) -> None:
    response = signed_post(client, "/twilio/voice/status?job=1", {"CallSid": "CA1"})
    assert response.status_code == 204


def test_connect_action_hangs_up(client: TestClient) -> None:
    form = {"CallSid": "CA1", "SessionStatus": "ended", "SessionDuration": "12"}
    response = signed_post(client, "/twilio/voice/connect-action", form)
    assert response.status_code == 200
    assert "<Hangup />" in response.text


def test_websocket_rejects_bad_signature(client: TestClient) -> None:
    with (
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect("/twilio/relay", headers={"X-Twilio-Signature": "bad"}) as ws,
    ):
        ws.receive_text()


def setup_message(params: dict[str, str], relay_id: str = "VX1", **extra: object) -> str:
    message = {
        "type": "setup",
        "sessionId": relay_id,
        "callSid": "CA1",
        "from": "+15550100",
        "direction": "inbound",
        "customParameters": {"session_id": params["session_id"], "token": params["token"]},
    }
    message.update(extra)
    return json.dumps(message)


def test_websocket_rejects_bad_token(client: TestClient) -> None:
    params = inbound(client)
    params["token"] = "wrong"
    with client.websocket_connect("/twilio/relay", headers=ws_headers()) as ws:
        ws.send_text(setup_message(params))
        assert json.loads(ws.receive_text()) == {"type": "end"}


def test_websocket_wake_phrase_round_trip(client: TestClient) -> None:
    params = inbound(client)
    with client.websocket_connect("/twilio/relay", headers=ws_headers()) as ws:
        ws.send_text(setup_message(params))
        ws.send_text(json.dumps({"type": "dtmf", "digit": "1"}))
        message = json.loads(ws.receive_text())
        assert message == {"type": "text", "token": scripts.ANNOUNCEMENT, "last": True}


def test_token_is_single_use_but_allows_reconnect(client: TestClient) -> None:
    params = inbound(client)
    with client.websocket_connect("/twilio/relay", headers=ws_headers()) as ws:
        ws.send_text(setup_message(params))
    # A second fresh connection with the same token is refused.
    with client.websocket_connect("/twilio/relay", headers=ws_headers()) as ws:
        ws.send_text(setup_message(params, relay_id="VX2"))
        assert json.loads(ws.receive_text()) == {"type": "end"}
    # A reconnect for the same relay session is accepted and keeps the session.
    with client.websocket_connect("/twilio/relay", headers=ws_headers()) as ws:
        ws.send_text(setup_message(params, connectionType="reconnect", reconnectAttempt=1))
        ws.send_text(json.dumps({"type": "dtmf", "digit": "1"}))
        assert json.loads(ws.receive_text())["token"] == scripts.ANNOUNCEMENT
