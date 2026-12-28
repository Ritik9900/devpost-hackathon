import pytest

from app.domain.objection import is_objection


@pytest.mark.parametrize(
    "text",
    [
        "I don't consent to this",
        "Sorry, we can't have a third party on the line",
        "Please leave the call",
        "I'm not comfortable with an AI listening",
        "Get the AI off the call",
        "do not record this",
    ],
)
def test_objections(text: str) -> None:
    assert is_objection(text)


@pytest.mark.parametrize(
    "text",
    [
        "You'll get forty dollars back by Friday",
        "Please leave a message after the tone",
        "Don't hang up, I'm transferring you",
        "We'll send the paperwork",
        "",
    ],
)
def test_not_objections(text: str) -> None:
    assert not is_objection(text)
