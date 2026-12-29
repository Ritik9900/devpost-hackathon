"""The website API: accounts, an account's promises, F13 access codes and the admin dashboard."""

import asyncio
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.models import Account
from app.domain.conversation import SessionKind
from app.domain.limits import ConsentKind
from app.domain.phones import client_identity
from app.domain.scheduling import JobKind
from app.main import create_app
from app.services.events import EventBus
from tests.conftest import CALLER, HOST, new_database, prepare_schema
from tests.fakes import FakeCodeCaller, FakeConferences, FakeVoices
from tests.integration.test_test_calls import (
    ADMIN_EMAIL,
    FETCH,
    World,
    sim_settings,
    start_call,
    wait_for,
)
from tests.unit import test_recap

PASSWORD = "correct horse battery"


@pytest.fixture
def setup(database_url: str) -> Iterator[tuple[World, FakeCodeCaller]]:
    prepare_schema(database_url)
    caller = FakeCodeCaller()
    app = create_app(
        sim_settings(database_url),
        db=new_database(database_url),
        voices=FakeVoices(),
        conferences=FakeConferences(),
        calls=caller,  # type: ignore[arg-type]
    )
    with TestClient(app, base_url=f"https://{HOST}") as client:
        yield World(client, FakeConferences(), FakeVoices()), caller


def run(world: World, work: object) -> object:
    async def call() -> object:
        return await work  # type: ignore[misc]

    return world.client.portal.call(call)  # type: ignore[union-attr]


def db_of(world: World):  # noqa: ANN201
    return world.client.app.state.services.db  # type: ignore[attr-defined]


# ---- accounts --------------------------------------------------------------------------------


def test_sign_up_log_out_and_log_in(setup: tuple[World, FakeCodeCaller]) -> None:
    world, _ = setup
    user = world.sign_up()
    assert user["email"] == "you@example.test" and user["isAdmin"] is False
    assert world.client.get("/api/auth/me").json()["user"]["id"] == user["id"]
    cookie = world.client.cookies.get("witness_session")
    assert cookie and len(cookie) > 30

    assert world.client.post("/api/auth/logout", headers=FETCH).status_code == 204
    assert world.client.get("/api/auth/me").status_code == 401
    response = world.client.post(
        "/api/auth/login", json={"email": "YOU@example.test ", "password": PASSWORD}, headers=FETCH
    )
    assert response.status_code == 200


def test_wrong_details_and_taken_email(setup: tuple[World, FakeCodeCaller]) -> None:
    world, _ = setup
    world.sign_up()
    again = world.client.post(
        "/api/auth/signup", json={"email": "you@example.test", "password": PASSWORD}, headers=FETCH
    )
    assert again.status_code == 409 and again.json()["detail"] == {"error": "email-taken"}
    for email in ("you@example.test", "nobody@example.test"):
        wrong = world.client.post(
            "/api/auth/login", json={"email": email, "password": "wrong password!"}, headers=FETCH
        )
        assert wrong.status_code == 401 and wrong.json()["detail"] == {"error": "wrong-details"}


def test_short_passwords_are_refused(setup: tuple[World, FakeCodeCaller]) -> None:
    world, _ = setup
    response = world.client.post(
        "/api/auth/signup", json={"email": "a@example.test", "password": "short"}, headers=FETCH
    )
    assert response.status_code == 422


def test_repeated_log_in_attempts_are_limited(setup: tuple[World, FakeCodeCaller]) -> None:
    world, _ = setup
    statuses = [
        world.client.post(
            "/api/auth/login",
            json={"email": "x@example.test", "password": "nope nope nope"},
            headers=FETCH,
        ).status_code
        for _ in range(11)
    ]
    assert statuses[:10] == [401] * 10 and statuses[10] == 429


def test_state_changes_need_the_fetch_header(setup: tuple[World, FakeCodeCaller]) -> None:
    world, _ = setup
    response = world.client.post(
        "/api/auth/signup", json={"email": "a@example.test", "password": PASSWORD}
    )
    assert response.status_code == 403


def test_password_is_stored_as_argon2id(setup: tuple[World, FakeCodeCaller]) -> None:
    world, _ = setup
    world.sign_up()

    async def stored() -> str:
        async with db_of(world).session() as session:
            return str(await session.scalar(select(Account.password_hash)))

    hashed = run(world, stored())
    assert isinstance(hashed, str) and hashed.startswith("$argon2id$") and PASSWORD not in hashed


# ---- an account's promises -------------------------------------------------------------------


def test_promises_from_my_test_calls(setup: tuple[World, FakeCodeCaller]) -> None:
    world, _ = setup
    user = world.sign_up()
    call_id = start_call(world)

    async def witnessed() -> None:
        async with db_of(world).unit() as repo:
            witness_user, _ = await repo.users.get_or_create(
                client_identity(user["id"]), timezone="America/New_York"
            )
            session_id = await repo.sessions.create(
                user_id=witness_user.id,
                call_sid="CA_T",
                kind=SessionKind.WITNESS,
                state="ENDED",
                token_hash="x",
                test_call_id=call_id,
            )
            promises = [
                replace(test_recap.COMMITMENT, id="00000000-0000-0000-0000-0000000000c1"),
                replace(test_recap.REQUIREMENT, id="00000000-0000-0000-0000-0000000000c2"),
            ]
            await repo.promises.save_all(
                session_id=session_id, user_id=witness_user.id, promises=promises
            )
            await repo.jobs.create(
                promise_id=promises[0].id,
                kind=JobKind.CHECK,
                run_at=datetime(2099, 1, 1, tzinfo=UTC),
            )

    run(world, witnessed())
    (record,) = world.client.get("/api/promises").json()["promises"]
    assert record["id"] == call_id and record["scenarioId"] == "ride"
    assert (
        record["notes"]["reference"] == "4729"
        and record["notes"]["need"] == "Reply yes, to keep the ride"
    )
    assert record["status"] == "waiting" and record["ringAt"] == "2099-01-01T00:00:00+00:00"

    assert (
        world.client.post(f"/api/promises/{call_id}/cancel-followup", headers=FETCH).status_code
        == 204
    )
    assert world.client.get("/api/promises").json()["promises"][0]["ringAt"] is None
    assert world.client.delete(f"/api/promises/{call_id}", headers=FETCH).status_code == 204
    assert world.client.get("/api/promises").json()["promises"] == []


def test_no_follow_up_is_ringing_until_one_calls(setup: tuple[World, FakeCodeCaller]) -> None:
    world, _ = setup
    world.sign_up()
    assert world.client.get("/api/followups/active").json() == {"followUp": None}
    assert world.client.get("/api/followups/nope/events").status_code == 404


# ---- F13: the promises page behind a one-time code -------------------------------------------


def daytime_zone() -> str:
    """A time zone where it is now within calling hours, so the test passes at any hour."""
    for name in (
        "America/New_York",
        "Europe/London",
        "Asia/Kolkata",
        "Asia/Tokyo",
        "Pacific/Auckland",
        "America/Los_Angeles",
    ):
        if 9 <= datetime.now(ZoneInfo(name)).hour < 20:
            return name
    raise AssertionError("no daytime zone found")


def known_caller(world: World, *, consent: bool = True) -> None:
    async def seed() -> None:
        async with db_of(world).unit() as repo:
            user, _ = await repo.users.get_or_create(CALLER, timezone=daytime_zone())
            if consent:
                await repo.consents.record(
                    user_id=user.id,
                    kind=ConsentKind.CALLBACK,
                    granted=True,
                    script_version="v1",
                    call_sid="CA1",
                )
            session_id = await repo.sessions.create(
                user_id=user.id,
                call_sid="CA_R",
                kind=SessionKind.WITNESS,
                state="ENDED",
                token_hash="x",
            )
            await repo.promises.save_all(
                session_id=session_id,
                user_id=user.id,
                promises=[
                    replace(test_recap.COMMITMENT, id="00000000-0000-0000-0000-0000000000d1")
                ],
            )

    run(world, seed())


def test_code_call_then_read_only_promises(setup: tuple[World, FakeCodeCaller]) -> None:
    world, caller = setup
    known_caller(world)
    response = world.client.post(
        "/api/access/request", json={"phone": "(212) 555-0100"}, headers=FETCH
    )
    assert response.status_code == 202
    ((to, code),) = caller.calls
    assert to == CALLER and len(code) == 6 and code.isdigit()

    assert world.client.get("/api/access/promises").status_code == 401
    wrong = "000000" if code != "000000" else "111111"
    assert (
        world.client.post(
            "/api/access/verify", json={"phone": CALLER, "code": wrong}, headers=FETCH
        ).status_code
        == 401
    )
    assert (
        world.client.post(
            "/api/access/verify", json={"phone": CALLER, "code": code}, headers=FETCH
        ).status_code
        == 200
    )
    (promise,) = world.client.get("/api/access/promises").json()["promises"]
    assert promise["reference"] == "4729" and promise["what"].startswith("an email")
    # The code works once.
    assert (
        world.client.post(
            "/api/access/verify", json={"phone": CALLER, "code": code}, headers=FETCH
        ).status_code
        == 401
    )


def test_unknown_or_unconsented_numbers_get_the_same_reply_and_no_call(
    setup: tuple[World, FakeCodeCaller],
) -> None:
    world, caller = setup
    known_caller(world, consent=False)
    for phone in (CALLER, "+12125550142"):
        response = world.client.post("/api/access/request", json={"phone": phone}, headers=FETCH)
        assert response.status_code == 202
    assert caller.calls == []


def test_code_guessing_is_limited(setup: tuple[World, FakeCodeCaller]) -> None:
    world, caller = setup
    known_caller(world)
    world.client.post("/api/access/request", json={"phone": CALLER}, headers=FETCH)
    ((_, code),) = caller.calls
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        world.client.post(
            "/api/access/verify", json={"phone": CALLER, "code": wrong}, headers=FETCH
        )
    right = world.client.post(
        "/api/access/verify", json={"phone": CALLER, "code": code}, headers=FETCH
    )
    assert right.status_code == 401  # five wrong tries spend the code


def test_bad_numbers_are_refused(setup: tuple[World, FakeCodeCaller]) -> None:
    world, _ = setup
    response = world.client.post("/api/access/request", json={"phone": "12345"}, headers=FETCH)
    assert response.status_code == 422


# ---- admin dashboard -------------------------------------------------------------------------


def test_dashboard_is_for_admins_and_carries_no_content(
    setup: tuple[World, FakeCodeCaller],
) -> None:
    world, _ = setup
    world.sign_up("you@example.test")
    assert world.client.get("/api/admin/overview").status_code == 403
    world.client.post("/api/auth/logout", headers=FETCH)
    world.sign_up(ADMIN_EMAIL)
    call_id = start_call(world)
    overview = world.client.get("/api/admin/overview").json()
    assert overview["simulationReady"] is True and overview["overview"]["testCallLive"] is True
    (test_call,) = world.client.get("/api/admin/test-calls").json()["testCalls"]
    assert test_call["id"] == call_id and test_call["status"] in ("starting", "live")
    assert world.client.get("/api/admin/calls").json() == {"calls": []}
    assert world.client.get("/api/admin/jobs").json() == {"jobs": []}
    assert (
        world.client.post(f"/api/admin/test-calls/{call_id}/end", headers=FETCH).status_code == 204
    )
    wait_for(
        lambda: world.client.get("/api/admin/overview").json()["overview"]["testCallLive"] is False
    )


def test_event_stream_delivers_published_events(setup: tuple[World, FakeCodeCaller]) -> None:
    """Published events reach subscribers of their topic."""
    bus = EventBus()

    async def collect() -> list[dict[str, object]]:
        async with bus.subscribe("t") as queue:
            bus.publish("t", {"type": "caption", "who": "company", "text": "Hi"})
            return [await asyncio.wait_for(queue.get(), 1)]

    assert run(setup[0], collect()) == [{"type": "caption", "who": "company", "text": "Hi"}]


def test_call_me_now_and_the_admin_follow_up_view(setup: tuple[World, FakeCodeCaller]) -> None:
    world, _ = setup
    user = world.sign_up(ADMIN_EMAIL)  # an admin, who also makes test calls
    call_id = start_call(world)

    async def witnessed() -> None:
        async with db_of(world).unit() as repo:
            witness_user, _ = await repo.users.get_or_create(
                client_identity(user["id"]), timezone=daytime_zone()
            )
            session_id = await repo.sessions.create(
                user_id=witness_user.id,
                call_sid="CA_N",
                kind=SessionKind.WITNESS,
                state="ENDED",
                token_hash="x",
                test_call_id=call_id,
            )
            await repo.promises.save_all(
                session_id=session_id,
                user_id=witness_user.id,
                promises=[
                    replace(test_recap.COMMITMENT, id="00000000-0000-0000-0000-0000000000e1")
                ],
            )

    run(world, witnessed())
    response = world.client.post(f"/api/promises/{call_id}/follow-up-now", headers=FETCH)
    assert response.status_code == 200, response.text
    assert response.json()["jobId"]

    (person,) = world.client.get("/api/admin/followups").json()["people"]
    assert person["user"]["kind"] == "browser" and person["user"]["label"] == user["email"]
    (promise,) = person["promises"]
    assert promise["nextCheck"]["status"] == "scheduled"
    assert promise["test"] is True and promise["reference"] == "4729"  # test calls are fictional

    cancel = world.client.post(
        f"/api/admin/promises/{promise['id']}/cancel-followup", headers=FETCH
    )
    assert cancel.status_code == 204
    assert (
        world.client.get("/api/admin/followups").json()["people"][0]["promises"][0]["nextCheck"]
        is None
    )
    again = world.client.post(f"/api/admin/promises/{promise['id']}/follow-up-now", headers=FETCH)
    assert again.status_code == 200


def test_call_me_now_for_someone_elses_call_is_not_found(
    setup: tuple[World, FakeCodeCaller],
) -> None:
    world, _ = setup
    world.sign_up()
    assert world.client.post("/api/promises/nope/follow-up-now", headers=FETCH).status_code == 404
    assert world.client.get("/api/admin/followups").status_code == 403
