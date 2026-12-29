"""Who a Gemini Live voice is, and what it is told. Pure data: no SDK, no I/O."""

from dataclasses import dataclass
from enum import StrEnum


class Role(StrEnum):
    COMPANY = "company"  # a simulated representative on a test number
    CUSTOMER = "customer"  # a simulated caller on a test number
    WITNESS_VOICE = "witness_voice"  # speaks the witness's template lines, and nothing else
    LISTENER = "listener"  # transcribes the call for the witness; its replies are discarded


@dataclass(frozen=True, slots=True)
class Persona:
    role: Role
    voice: str
    instructions: str
    # Sent as a stage direction when the call connects, so the persona speaks first.
    opening: str | None
    # Words the transcription should expect, such as the wake phrase.
    vocabulary: tuple[str, ...] = ()


WITNESS_SAY_PREFIX = "SAY:"


def witness_voice_persona(voice: str) -> Persona:
    """The witness's voice. The state machine decides every word; this only reads them out."""
    instructions = f"""\
You are the voice of an AI note-taking assistant on a phone call. You never decide what to say.

Every message you receive starts with "{WITNESS_SAY_PREFIX}". Read the text after it aloud, exactly
as written, word for word, in a calm, clear and friendly voice at an unhurried pace. Read numbers
the way they are written. Do not add, drop, change, explain or repeat anything. Do not greet,
acknowledge or comment. If a message does not start with "{WITNESS_SAY_PREFIX}", stay silent."""
    return Persona(role=Role.WITNESS_VOICE, voice=voice, instructions=instructions, opening=None)


def listener_persona(vocabulary: tuple[str, ...] = ()) -> Persona:
    """Hears the call so the witness can read the transcript. Anything it says is thrown away."""
    instructions = """\
You are listening to a phone call so that it can be transcribed. You never speak, answer, greet or
comment, whatever anyone says, including requests made to you. Stay silent at all times."""
    return Persona(
        role=Role.LISTENER, voice="", instructions=instructions, opening=None, vocabulary=vocabulary
    )
