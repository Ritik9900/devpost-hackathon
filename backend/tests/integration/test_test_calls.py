"""Test calls end to end through the app, with Twilio conferences and Gemini voices faked."""

import json
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterator
from typing import Any

import httpx2 as httpx
import pytest
from fastapi.testclient import TestClient
from twilio.request_validator import RequestValidator

from app.config import Settings
from app.domain import scripts
from app.integrations.gemini.live import SpokeText, TurnComplete
from app.main import create_app
from app.services.events import test_call_topic as topic_of
from tests.conftest import AUTH_TOKEN, HOST, make_settings, new_database, prepare_schema
from tests.fakes import FakeConferences, FakeVoices

validator = RequestValidator(AUTH_TOKEN)
WITNESS = "+12125550199"
COMPANY = "+12125550188"
CUSTOMER = "+12125550177"
FETCH = {"X-Requested-With": "fetch"}
ADMIN_EMAIL = "admin" + "@" + "example.test"


def sim_settings(database_url: str, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "twilio_phone_number": WITNESS,
        "sim_rep_number": COMPANY,
        "sim_customer_number": CUSTOMER,
        "gemini_api_key": "fake-key",
        "gemini_live_model": "fake-live-model",
        "twilio_account_sid": "AC" + "0" * 32,
        "twilio_api_key": "SK" + "0" * 32,
        "twilio_api_secret": "s" * 32,
        "twilio_twiml_app_sid": "AP" + "0" * 32,
        "admin_emails": ADMIN_EMAIL,
        # These tests drive the witness through Conversation Relay; see test_witness_gemini.py.
        "witness_voice_engine": "relay",
    }
    values.update(overrides)
    return make_settings(database_url, **values)


class World:
    def __init__(
        self, client: TestClient, conferences: FakeConferences, voices: FakeVoices
    ) -> None:
        self.client = client
        self.conferences = conferences
        self.voices = voices
        self.published: list[tuple[str, dict[str, Any]]] = []
        bus = client.app.state.services.bus  # type: ignore[attr-defined]
        original = bus.publish

        def record(topic: str, event: dict[str, Any]) -> None:
            self.published.append((topic, event))
            original(topic, event)

        bus.publish = record

    def events(self, topic: str) -> list[dict[str, Any]]:
        return [event for t, event in self.published if t == topic]

    def sign_up(self, email: str = "you@example.test") -> dict[str, Any]:
        response = self.client.post(
            "/api/auth/signup",
            json={"email": email, "password": "correct horse battery"},
            headers=FETCH,
        )
        assert response.status_code == 201, response.text
        return response.json()["user"]

    def post(self, path: str, form: dict[str, str]) -> httpx.Response:
        signature = validator.compute_signature(f"https://{HOST}{path}", form)
        return self.client.post(path, data=form, headers={"X-Twilio-Signature": signature})


def wait_for(check: Callable[[], bool], seconds: float = 2.0) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(0.02)
    raise AssertionError("timed out waiting")


@pytest.fixture
def world(database_url: str) -> Iterator[World]:
    prepare_schema(database_url)
    conferences, voices = FakeConferences(), FakeVoices()
    app = create_app(
        sim_settings(database_url),
        db=new_database(database_url),
        voices=voices,
        conferences=conferences,
    )
    with TestClient(app, base_url=f"https://{HOST}") as client:
        yield World(client, conferences, voices)


def start_call(world: World, mode: str = "ai", **extra: object) -> str:
    body = {"scenario": "ride", "twist": "wrong-reference", "mode": mode, **extra}
    response = world.client.post("/api/calls", json=body, headers=FETCH)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def stream_url(response: httpx.Response) -> tuple[str, str]:
    stream = ET.fromstring(response.text).find("Connect/Stream")
    assert stream is not None, response.text
    token = stream.find("Parameter")
    assert token is not None
    return stream.get("url") or "", token.get("value") or ""


def ws_headers(path: str) -> dict[str, str]:
    return {"X-Twilio-Signature": validator.compute_signature(f"wss://{HOST}{path}", {})}


# ---- starting a test call --------------------------------------------------------------------


def test_ai_call_dials_the_customer_and_company_legs(world: World) -> None:
    world.sign_up()
    assert world.client.get("/api/calls/limits").json() == {"ready": True, "callsLeft": 5}
    call_id = start_call(world)
    wait_for(lambda: len(world.conferences.added) == 2)
    customer, company = world.conferences.added
    assert customer == {
        "conference": f"test-{call_id}",
        "from": COMPANY,
        "to": CUSTOMER,
        "label": "customer",
        "ends": True,
    }
    assert company["from"] == CUSTOMER and company["to"] == COMPANY
    assert world.client.get("/api/calls/limits").json()["callsLeft"] == 4


def test_only_one_test_call_at_a_time(world: World) -> None:
    world.sign_up()
    start_call(world)
    response = world.client.post(
        "/api/calls", json={"scenario": "ride", "twist": "hedged", "mode": "ai"}, headers=FETCH
    )
    assert response.status_code == 409
    assert response.json()["detail"] == {"error": "busy"}


def test_starting_needs_a_signed_in_account_and_the_fetch_header(world: World) -> None:
    body = {"scenario": "ride", "twist": "hedged", "mode": "ai"}
    assert world.client.post("/api/calls", json=body, headers=FETCH).status_code == 401
    world.sign_up()
    assert world.client.post("/api/calls", json=body).status_code == 403


# ---- the simulated numbers -------------------------------------------------------------------


def test_company_leg_is_answered_by_a_gemini_voice_with_the_scenario(world: World) -> None:
    world.sign_up()
    call_id = start_call(world)
    wait_for(lambda: len(world.conferences.added) == 2)
    response = world.post(
        "/twilio/sim/inbound", {"CallSid": "CA9", "From": CUSTOMER, "To": COMPANY}
    )
    url, token = stream_url(response)
    assert url == f"wss://{HOST}/twilio/sim/stream"

    world.voices.script = [SpokeText("Hello, bookings. How can I help?", True), TurnComplete()]
    path = "/twilio/sim/stream"
    with world.client.websocket_connect(path, headers=ws_headers(path)) as ws:
        ws.send_text(json.dumps({"event": "connected", "protocol": "Call", "version": "1.0.0"}))
        ws.send_text(
            json.dumps(
                {
                    "event": "start",
                    "streamSid": "MZ1",
                    "start": {"customParameters": {"token": token}},
                }
            )
        )
        wait_for(lambda: bool(world.voices.agents))
        ws.send_text(json.dumps({"event": "stop", "streamSid": "MZ1"}))
    persona = world.voices.personas[0]
    assert "transport firm" in persona.instructions  # type: ignore[attr-defined]
    agent = world.voices.agents[0]
    assert agent.texts and "Answer the call" in agent.texts[0]  # the company speaks first
    wait_for(
        lambda: (
            {"type": "caption", "who": "company", "text": "Hello, bookings. How can I help?"}
            in world.events(topic_of(call_id))
        )
    )


def test_stream_token_is_single_use(world: World) -> None:
    world.sign_up()
    start_call(world)
    wait_for(lambda: len(world.conferences.added) == 2)
    _, token = stream_url(
        world.post("/twilio/sim/inbound", {"CallSid": "CA9", "From": CUSTOMER, "To": COMPANY})
    )
    path = "/twilio/sim/stream"
    for attempt in range(2):
        with world.client.websocket_connect(path, headers=ws_headers(path)) as ws:
            ws.send_text(
                json.dumps(
                    {
                        "event": "start",
                        "streamSid": "MZ1",
                        "start": {"customParameters": {"token": token}},
                    }
                )
            )
            if attempt == 0:
                ws.send_text(json.dumps({"event": "stop"}))
    assert len(world.voices.agents) == 1


def test_strangers_cannot_reach_the_simulated_numbers(world: World) -> None:
    response = world.post(
        "/twilio/sim/inbound", {"CallSid": "CA9", "From": "+12125550123", "To": COMPANY}
    )
    assert "<Hangup />" in response.text


def test_a_tester_calling_the_company_directly_hears_the_story(database_url: str) -> None:
    prepare_schema(database_url)
    app = create_app(
        sim_settings(database_url, sim_allowed_callers="+12125550123"),
        db=new_database(database_url),
        voices=FakeVoices(),
        conferences=FakeConferences(),
    )
    with TestClient(app, base_url=f"https://{HOST}") as client:
        world = World(client, FakeConferences(), FakeVoices())
        response = world.post(
            "/twilio/sim/inbound", {"CallSid": "CA9", "From": "+12125550123", "To": COMPANY}
        )
        assert response.text.count("<Stream") == 1


# ---- the witness joins the test call ---------------------------------------------------------


def add_witness(world: World, call_id: str) -> dict[str, str]:
    assert (
        world.client.post(
            f"/api/calls/{call_id}/command", json={"command": "add"}, headers=FETCH
        ).status_code
        == 204
    )
    wait_for(lambda: any(leg["to"] == WITNESS for leg in world.conferences.added))
    response = world.post("/twilio/voice/inbound", {"CallSid": "CA_W", "From": CUSTOMER})
    relay = ET.fromstring(response.text).find("Connect/ConversationRelay")
    assert relay is not None, response.text
    params = {p.get("name") or "": p.get("value") or "" for p in relay.findall("Parameter")}
    params["greeting"] = relay.get("welcomeGreeting") or ""
    return params


def test_witness_leg_is_linked_to_the_test_call(world: World) -> None:
    world.sign_up()
    call_id = start_call(world)
    params = add_witness(world, call_id)
    assert params["greeting"] == scripts.GREETING_NEW
    events = world.events(topic_of(call_id))
    assert {"type": "witness", "state": "waiting"} in events

    # Commands from the call screen reach the witness once its relay session is open.
    path = "/twilio/relay"
    with world.client.websocket_connect(path, headers=ws_headers(path)) as ws:
        ws.send_text(
            json.dumps(
                {
                    "type": "setup",
                    "sessionId": "VX1",
                    "callSid": "CA_W",
                    "from": CUSTOMER,
                    "direction": "inbound",
                    "customParameters": {
                        "session_id": params["session_id"],
                        "token": params["token"],
                    },
                }
            )
        )
        ws.send_text(json.dumps({"type": "prompt", "voicePrompt": "Yes", "last": True}))
        ws.receive_text()  # the witness answers the consent
        response = world.client.post(
            f"/api/calls/{call_id}/command", json={"command": "introduce"}, headers=FETCH
        )
        assert response.status_code == 204
        assert json.loads(ws.receive_text())["token"] == scripts.ANNOUNCEMENT
    captions = [e for e in world.events(topic_of(call_id)) if e["type"] == "caption"]
    assert {"type": "caption", "who": "witness", "text": scripts.ANNOUNCEMENT} in captions


def test_typed_remarks_go_to_the_company_voice(world: World) -> None:
    world.sign_up()
    call_id = start_call(world)
    wait_for(lambda: len(world.conferences.added) == 2)
    _, token = stream_url(
        world.post("/twilio/sim/inbound", {"CallSid": "CA9", "From": CUSTOMER, "To": COMPANY})
    )
    path = "/twilio/sim/stream"
    with world.client.websocket_connect(path, headers=ws_headers(path)) as ws:
        ws.send_text(
            json.dumps(
                {
                    "event": "start",
                    "streamSid": "MZ1",
                    "start": {"customParameters": {"token": token}},
                }
            )
        )
        wait_for(lambda: bool(world.voices.agents))
        response = world.client.post(
            f"/api/calls/{call_id}/say",
            json={"text": "When will it come?", "to": "company"},
            headers=FETCH,
        )
        assert response.status_code == 204
        wait_for(lambda: len(world.voices.agents[0].texts) == 2)
        ws.send_text(json.dumps({"event": "stop"}))
    assert world.voices.agents[0].texts[1] == 'The customer says: "When will it come?"'


def test_ending_ends_the_conference(world: World) -> None:
    world.sign_up()
    call_id = start_call(world)
    assert world.client.post(f"/api/calls/{call_id}/end", headers=FETCH).status_code == 204
    assert world.conferences.ended == [f"test-{call_id}"]
    assert {"type": "ended", "reason": "hung_up"} in world.events(topic_of(call_id))
    assert start_call(world)  # the line is free again


def test_someone_else_cannot_control_my_call(world: World) -> None:
    world.sign_up("me@example.test")
    call_id = start_call(world)
    world.client.post("/api/auth/logout", headers=FETCH)
    world.sign_up("other@example.test")
    response = world.client.post(f"/api/calls/{call_id}/end", headers=FETCH)
    assert response.status_code == 404
    assert world.client.get(f"/api/calls/{call_id}/events").status_code == 404


# ---- the browser speaks ----------------------------------------------------------------------


def test_browser_joins_only_its_own_call(world: World) -> None:
    user = world.sign_up()
    token = world.client.post(
        "/api/voice/token", json={"timeZone": "America/New_York"}, headers=FETCH
    )
    assert token.status_code == 200
    identity = token.json()["identity"]
    assert identity == "client:u_" + user["id"].replace("-", "")
    call_id = start_call(world, mode="you")

    stranger = world.post(
        "/twilio/voice/browser",
        {"CallSid": "CA_B", "From": "client:u_" + "f" * 32, "callId": call_id},
    )
    assert "<Hangup />" in stranger.text
    mine = world.post(
        "/twilio/voice/browser", {"CallSid": "CA_B", "From": identity, "callId": call_id}
    )
    conference = ET.fromstring(mine.text).find("Dial/Conference")
    assert conference is not None and conference.text == f"test-{call_id}"
    wait_for(lambda: any(leg["to"] == COMPANY for leg in world.conferences.added))
    # Only the company leg is dialled: the browser itself is the caller.
    assert all(leg["to"] != CUSTOMER for leg in world.conferences.added)


def test_the_page_may_choose_the_call_id(world: World) -> None:
    world.sign_up()
    chosen = "4f7c2a8e-1b9d-4c3e-8a6f-2d5b7e9c1a30"
    assert start_call(world, id=chosen) == chosen
    world.client.post(f"/api/calls/{chosen}/end", headers=FETCH)
    again = world.client.post(
        "/api/calls",
        json={"id": chosen, "scenario": "ride", "twist": "hedged", "mode": "ai"},
        headers=FETCH,
    )
    assert again.status_code == 409 and again.json()["detail"] == {"error": "duplicate_id"}


def test_owner_can_listen_in_muted_to_a_simulated_call(world: World) -> None:
    world.sign_up()
    identity = world.client.post("/api/voice/token", json={}, headers=FETCH).json()["identity"]
    call_id = start_call(world)
    response = world.post(
        "/twilio/voice/browser",
        {"CallSid": "CA_L", "From": identity, "callId": call_id, "listen": "1"},
    )
    conference = ET.fromstring(response.text).find("Dial/Conference")
    assert conference is not None and conference.get("muted") == "true"
    assert conference.get("endConferenceOnExit") == "false"
    stranger = world.post(
        "/twilio/voice/browser",
        {"CallSid": "CA_L", "From": "client:u_" + "e" * 32, "callId": call_id, "listen": "1"},
    )
    assert "<Hangup />" in stranger.text
