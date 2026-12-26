"""Detect someone on the call objecting to the AI being present (product rule 3).

Keyword rules only. A false positive costs a re-merge; a false negative breaks a product rule,
so lean towards leaving. Phrases are matched as whole-word sequences.
"""

from app.domain.commands import words

_OBJECTIONS = (
    "i object",
    "i don't consent",
    "i do not consent",
    "don't consent",
    "no consent",
    "not comfortable with",
    "don't want an ai",
    "don't want the ai",
    "do not want an ai",
    "no ai",
    "remove the ai",
    "take the ai off",
    "get the ai off",
    "ai to leave",
    "ai should leave",
    "leave the call",
    "leave this call",
    "leave the line",
    "you need to leave",
    "you have to leave",
    "get off the call",
    "get off this call",
    "stop recording",
    "don't record",
    "do not record",
    "not allowed to record",
    "can't have a third party",
    "cannot have a third party",
    "no third parties",
)


def is_objection(text: str) -> bool:
    spoken = words(text)
    for phrase in _OBJECTIONS:
        target = phrase.split()
        size = len(target)
        if any(spoken[i : i + size] == target for i in range(len(spoken) - size + 1)):
            return True
    return False
