import pytest

from app.domain.commands import Command, find_wake, parse_command

PHRASES = ("hey marigold",)


@pytest.mark.parametrize(
    ("text", "after"),
    [
        ("Hey marigold, what did you get?", "what did you get"),
        ("hey marigold", ""),
        ("so the refund is, hey marigold introduce yourself", "introduce yourself"),
        ("Hey Mari gold read that back", "read that back"),
    ],
)
def test_wake_found(text: str, after: str) -> None:
    assert find_wake(text, PHRASES) == after


@pytest.mark.parametrize(
    "text",
    ["Hey man, gold card", "hello there", "", "marigold flowers are nice", "hey"],
)
def test_wake_not_found(text: str) -> None:
    assert find_wake(text, PHRASES) is None


def test_alias_matches() -> None:
    assert find_wake("hey mary gold recap", ("hey marigold", "hey mary gold")) == "recap"


@pytest.mark.parametrize(
    ("after", "command"),
    [
        ("introduce yourself", Command.START),
        ("say hello", Command.START),
        ("recap", Command.RECAP),
        ("what did you get", Command.RECAP),
        ("read that back", Command.RECAP),
        ("add a callback on monday", Command.ADD),
        ("note that they waived the fee", Command.ADD),
        ("that's wrong", Command.CORRECT),
        ("no fifty", Command.CORRECT),
        ("change the amount", Command.CORRECT),
        ("leave", Command.LEAVE),
        ("goodbye", Command.LEAVE),
        ("hang up", Command.LEAVE),
    ],
)
def test_parse_command(after: str, command: Command) -> None:
    assert parse_command(after) is command


@pytest.mark.parametrize("after", ["", "what did", "um"])
def test_unmatched_returns_none(after: str) -> None:
    assert parse_command(after) is None
