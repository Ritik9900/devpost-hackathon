"""Webhooks and the WebSocket with valid and invalid Twilio signatures (AGENTS.md 7.1, 7.2)."""

import json
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from datetime import UTC, datetime

import httpx2 as httpx
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from twilio.request_validator import RequestValidator

from app.config import Settings
from app.db.database import Database
from app.db.models import Base
from app.domain import scripts
from app.domain.limits import ConsentKind
from app.domain.promise import Promise
from app.domain.scheduling import JobKind, JobStatus
from app.main import create_app
from tests.conftest import AUTH_TOKEN, CALLER, HOST, WAKE, new_database, prepare_schema
from tests.fakes import ScriptedExtractor, draft

validator = RequestValidator(AUTH_TOKEN)
WS_URL = f"wss://{HOST}/twilio/relay"


@pytest.fixture
def client(settings: Settings, database_url: str) -> Iterator[TestClient]:
    prepare_schema(database_url)
    app = create_app(settings, db=new_database(database_url), extractor=ScriptedExtractor())
    with TestClient(app, base_url=f"https://{HOST}") as test_client:
        yield test_client


def db_of(client: TestClient) -> Database:
    return client.app.state.services.db  # type: ignore[attr-defined]


def signed_post(
    client: TestClient, path: str, form: dict[str, str], *, valid: bool = True
) -> httpx.Response:
    signature = validator.compute_signature(f"https://{HOST}{path}", form)
    headers = {"X-Twilio-Signature": signature if valid else "bad"}
    return client.post(path, data=form, headers=headers)


def relay_params(response: httpx.Response) -> dict[str, str]:
    root = ET.fromstring(response.text)
    relay = root.find("Connect/ConversationRelay")
    assert relay is not None, response.text
    params = {p.get("name") or "": p.get("value") or "" for p in relay.findall("Parameter")}
    params["welcomeGreeting"] = relay.get("welcomeGreeting") or ""
    params["interruptible"] = relay.get("interruptible") or ""
    return params


def inbound(client: TestClient, call_sid: str = "CA1", caller: str = CALLER) -> dict[str, str]:
    response = signed_post(client, "/twilio/voice/inbound", {"CallSid": call_sid, "From": caller})
    assert response.status_code == 200
    return relay_params(response)


def ws_headers() -> dict[str, str]:
    return {"X-Twilio-Signature": validator.compute_signature(WS_URL, {})}


def setup_message(params: dict[str, str], relay_id: str = "VX1", **extra: object) -> str:
    message: dict[str, object] = {
        "type": "setup",
        "sessionId": relay_id,
        "callSid": "CA1",
        "from": CALLER,
        "direction": "inbound",
        "customParameters": {"session_id": params["session_id"], "token": params["token"]},
    }
    message.update(extra)
    return json.dumps(message)


# ---- health --------------------------------------------------------------------------------


def test_health_and_readiness(client: TestClient) -> None:
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/readyz").json() == {"status": "ok"}


# ---- signatures ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        "/twilio/voice/inbound",
        "/twilio/voice/followup?job=1",
        "/twilio/voice/connect-action",
        "/twilio/voice/status",
    ],
)
def test_bad_signature_is_refused(client: TestClient, path: str) -> None:
    response = signed_post(client, path, {"CallSid": "CA1"}, valid=False)
    assert response.status_code == 403


def test_signature_includes_query_string(client: TestClient) -> None:
    assert signed_post(client, "/twilio/voice/status?job=1", {"CallSid": "CA1"}).status_code == 204


def test_websocket_rejects_bad_signature(client: TestClient) -> None:
    with (
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect("/twilio/relay", headers={"X-Twilio-Signature": "bad"}) as ws,
    ):
        ws.receive_text()


# ---- inbound -------------------------------------------------------------------------------


def test_new_caller_is_asked_for_consent(client: TestClient) -> None:
    params = inbound(client)
    assert params["session_id"]
    assert len(params["token"]) >= 32
    assert params["welcomeGreeting"] == scripts.GREETING_NEW
    assert params["interruptible"] == "dtmf"


def test_known_caller_gets_the_short_greeting(client: TestClient) -> None:
    params = inbound(client, "CA1")

    async def consent() -> None:
        async with db_of(client).unit() as repo:
            user = await repo.users.find_by_phone(CALLER)
            assert user is not None
            await repo.consents.record(
                user_id=user.id,
                kind=ConsentKind.CALLBACK,
                granted=True,
                script_version="v1",
                call_sid="CA1",
            )

    client.portal.call(consent)  # type: ignore[union-attr]
    assert params
    assert inbound(client, "CA2")["welcomeGreeting"] == scripts.greeting_known(WAKE)


def test_withheld_caller_id_is_refused_politely(client: TestClient) -> None:
    response = signed_post(client, "/twilio/voice/inbound", {"CallSid": "CA1", "From": "anonymous"})
    assert scripts.NO_CALLER_ID in response.text
    assert "<Hangup />" in response.text


def test_inbound_limit_per_number(client: TestClient) -> None:
    for i in range(5):
        inbound(client, f"CA{i}")
    response = signed_post(client, "/twilio/voice/inbound", {"CallSid": "CA9", "From": CALLER})
    assert scripts.INBOUND_LIMIT in response.text


def test_database_down_gives_a_static_apology(client: TestClient) -> None:
    async def drop() -> None:  # every query now fails
        async with db_of(client).engine.begin() as connection:
            await connection.run_sync(Base.metadata.drop_all)

    client.portal.call(drop)  # type: ignore[union-attr]
    response = signed_post(client, "/twilio/voice/inbound", {"CallSid": "CA1", "From": CALLER})
    assert scripts.UNAVAILABLE in response.text


def test_connect_action_hangs_up(client: TestClient) -> None:
    form = {"CallSid": "CA1", "SessionStatus": "ended", "SessionDuration": "12"}
    response = signed_post(client, "/twilio/voice/connect-action", form)
    assert response.status_code == 200
    assert "<Hangup />" in response.text


# ---- the WebSocket -------------------------------------------------------------------------


def test_websocket_rejects_bad_token(client: TestClient) -> None:
    params = inbound(client)
    params["token"] = "wrong"
    with client.websocket_connect("/twilio/relay", headers=ws_headers()) as ws:
        ws.send_text(setup_message(params))
        assert json.loads(ws.receive_text()) == {"type": "end"}


def test_keypress_one_plays_the_announcement(client: TestClient) -> None:
    params = inbound(client)
    with client.websocket_connect("/twilio/relay", headers=ws_headers()) as ws:
        ws.send_text(setup_message(params))
        ws.send_text(json.dumps({"type": "dtmf", "digit": "1"}))
        assert json.loads(ws.receive_text()) == {
            "type": "text",
            "token": scripts.ANNOUNCEMENT,
            "last": True,
        }


def test_token_is_single_use_but_allows_reconnect(client: TestClient) -> None:
    params = inbound(client)
    with client.websocket_connect("/twilio/relay", headers=ws_headers()) as ws:
        ws.send_text(setup_message(params))
        # Wait for a reply before closing: the TestClient cancels the server task on exit.
        ws.send_text(json.dumps({"type": "dtmf", "digit": "1"}))
        assert json.loads(ws.receive_text())["token"] == scripts.ANNOUNCEMENT
    # A second fresh connection with the same token is refused.
    with client.websocket_connect("/twilio/relay", headers=ws_headers()) as ws:
        ws.send_text(setup_message(params, relay_id="VX2"))
        assert json.loads(ws.receive_text()) == {"type": "end"}
    # A reconnect for the same relay session is accepted and keeps the session's state:
    # the announcement already played, so pressing 1 again says nothing; 9 leaves.
    with client.websocket_connect("/twilio/relay", headers=ws_headers()) as ws:
        ws.send_text(setup_message(params, connectionType="reconnect", reconnectAttempt=1))
        ws.send_text(json.dumps({"type": "dtmf", "digit": "1"}))
        ws.send_text(json.dumps({"type": "dtmf", "digit": "9"}))
        assert json.loads(ws.receive_text())["token"] == scripts.LEAVE


# ---- follow-up webhooks --------------------------------------------------------------------


def make_job(client: TestClient) -> str:
    """A witnessed call with one promise, and a follow-up job in `dialing`."""
    params = inbound(client)

    async def create() -> str:
        async with db_of(client).unit() as repo:
            record = await repo.sessions.get(params["session_id"])
            assert record is not None
            d = draft()
            promise = Promise(
                id="00000000-0000-0000-0000-000000000001",
                party=d.party,
                kind=d.kind,
                action=d.action,
                what=d.what,
                success_test=d.success_test,
                reference="4792",
            )
            await repo.promises.save_all(
                session_id=record.id, user_id=record.user_id, promises=[promise]
            )
            job_id = await repo.jobs.create(
                promise_id=promise.id, kind=JobKind.CHECK, run_at=datetime.now(UTC)
            )
            await repo.jobs.transition(job_id, to=JobStatus.DIALING, from_=[JobStatus.SCHEDULED])
            await repo.users.set_timezone(record.user_id, "America/New_York")
            return job_id

    return client.portal.call(create)  # type: ignore[union-attr, no-any-return]


@pytest.mark.parametrize(
    ("answered_by", "expect"),
    [
        ("human", "ConversationRelay"),
        ("unknown", "ConversationRelay"),
        ("machine_start", scripts.VOICEMAIL),
        ("fax", "<Hangup />"),
    ],
)
def test_followup_answer_handling(client: TestClient, answered_by: str, expect: str) -> None:
    job_id = make_job(client)
    form = {"CallSid": "CA99", "AnsweredBy": answered_by}
    response = signed_post(client, f"/twilio/voice/followup?job={job_id}", form)
    assert expect in response.text
    if answered_by == "human":
        params = relay_params(response)
        assert params["welcomeGreeting"] == scripts.FOLLOWUP_OPENING
        assert params["interruptible"] == "any"
    if answered_by.startswith("machine"):
        assert "4792" not in response.text and "van" not in response.text


def test_unknown_job_hangs_up(client: TestClient) -> None:
    response = signed_post(
        client, "/twilio/voice/followup?job=nope", {"CallSid": "CA9", "AnsweredBy": "human"}
    )
    assert "<Hangup />" in response.text


def test_duplicate_status_callbacks_change_nothing(client: TestClient) -> None:
    job_id = make_job(client)
    path = f"/twilio/voice/status?job={job_id}"
    for _ in range(2):
        assert (
            signed_post(client, path, {"CallSid": "CA99", "CallStatus": "completed"}).status_code
            == 204
        )
    # A late "in-progress" after completion must not move the job backwards.
    signed_post(client, path, {"CallSid": "CA99", "CallStatus": "in-progress"})

    async def status() -> JobStatus:
        async with db_of(client).unit() as repo:
            job = await repo.jobs.get(job_id)
            assert job is not None
            return job.status

    assert client.portal.call(status) is JobStatus.DONE  # type: ignore[union-attr]
