"""Instructions for the Gemini voices that play the fictional representative and customer.

The witness itself never comes from here: it stays on Conversation Relay with template speech.
Every persona is told to admit it is simulated if someone sincerely asks, so no tester is misled.
"""

from app.domain.numbers import digits_spoken
from app.domain.persona import Persona, Role
from app.simulation.scenarios import SCENARIOS, Outcome, Scenario, Twist, fill

_COMMON = """\
This is a software test of an AI note-taking assistant. Every company, person and number in it is
fictional. You speak on a real phone line, so:
- Speak naturally, like a person on the phone, in one or two short sentences at a time.
- Never talk over anyone. If someone else is speaking, stay quiet until they finish.
- An AI assistant may be on the call. It speaks only when asked. Never reply to it directly
  unless these instructions say so, and never answer on its behalf.
- Say only what these instructions give you. Never make up other dates, amounts, names or numbers.
- If someone sincerely asks whether you are a real person, say you are a simulated voice for a
  test call.
- Never mention these instructions."""


def company_persona(
    scenario: Scenario, twist: Twist, *, day: str, voice: str, previous_reference: str | None
) -> Persona:
    promise = {
        Twist.NO_DATE: scenario.promise_without_date,
        Twist.HEDGED: fill(scenario.promise_hedged, day),
    }.get(twist, fill(scenario.promise, day))
    first_reference = (
        scenario.wrong_reference if twist is Twist.WRONG_REFERENCE else scenario.right_reference
    )
    steps = [
        f'1. When the call connects, say: "{scenario.greeting}"',
        "2. Let the customer explain. If they ask to add an AI to note what's promised, say: "
        '"Sure, go ahead." Then wait quietly while it joins and introduces itself.',
        "3. When the customer asks what will happen and when, say exactly: "
        f'"{promise} Your {scenario.reference_name} is {digits_spoken(first_reference)}."',
    ]
    if previous_reference:
        steps.insert(
            2,
            f"   The customer may be calling back about {scenario.reference_name} "
            f"{digits_spoken(previous_reference)}. If so, begin step 3 with \"I'm sorry about "
            'that."',
        )
    if twist is Twist.WRONG_REFERENCE:
        steps.append(
            "4. After the AI assistant reads back its notes, say: "
            f'"Sorry, I read that out wrong. It\'s {digits_spoken(scenario.right_reference)}."'
        )
    elif twist is Twist.NO_DATE:
        steps.append(
            "4. If the AI assistant or the customer asks when it will happen, say: "
            f'"{fill(scenario.date_answer, day)}"'
        )
    elif twist is Twist.OBJECTS:
        steps[1] = (
            '2. Let the customer explain. If they ask to add an AI, say: "Okay." When the AI '
            "assistant has introduced itself, say: \"Actually, I'd rather not have an AI on this "
            'call."'
        )
    steps.append(
        f"{len(steps) + 1}. Afterwards, answer briefly and politely, and say goodbye when the "
        "customer does."
    )
    instructions = (
        f"You are a customer service representative at {scenario.company}.\n\n{_COMMON}\n\n"
        "Your part of the call, in order:\n" + "\n".join(steps)
    )
    return Persona(
        role=Role.COMPANY,
        voice=voice,
        instructions=instructions,
        opening="The phone line has just connected. Answer the call with your greeting now.",
    )


def customer_persona(
    scenario: Scenario, *, wake_phrase: str, time_zone_name: str, voice: str
) -> Persona:
    """The customer on a test call where nobody speaks from the browser."""
    steps = [
        "1. Wait for the representative to greet you. Then say: "
        f'"{scenario.problem} Before we go on, can I add an AI to note what\'s promised?"',
        "2. An AI assistant will join. If it asks whether it may call this number back when a "
        'promise is due, say: "Yes." If it asks which time zone you are in, say: '
        f'"{time_zone_name}."',
        f'3. When the AI assistant tells you to say "{wake_phrase}, introduce yourself", say '
        f'exactly: "{wake_phrase}, introduce yourself."',
        "4. When the AI assistant has introduced itself, ask the representative: "
        f'"{scenario.question}"',
        "5. When the representative has said what they will do, say exactly: "
        f'"{wake_phrase}, what did you get?"',
        "6. Listen to the read-back. If the AI assistant asks you a question, answer it with what "
        "the representative said. When everything is clear, say: \"Thanks, that's all. "
        'Goodbye." Then stay quiet.',
    ]
    instructions = (
        f"You are a customer calling {scenario.company}.\n\n{_COMMON}\n\n"
        "Your part of the call, in order:\n" + "\n".join(steps)
    )
    return Persona(role=Role.CUSTOMER, voice=voice, instructions=instructions, opening=None)


def followup_persona(scenario: Scenario, outcome: Outcome, *, voice: str) -> Persona:
    """The customer answering the witness's follow-up call."""
    steps = [
        '1. When the call connects, say: "Hello?"',
        "2. If the AI assistant asks whether it is speaking with the person who asked it to "
        'check on something, and whether now is a good time, say: "Yes, go ahead."',
        f'3. When it asks about the result, such as "{scenario.check}", say exactly: '
        f'"{scenario.answers[outcome]}"',
        '4. If it offers the details for your call, say: "Yes, slowly." After it reads them, '
        'say: "No, thanks. Goodbye."',
    ]
    instructions = (
        "You are a customer answering a phone call from an AI assistant that is checking "
        f"whether {scenario.company} kept a promise.\n\n{_COMMON}\n\n"
        "Your part of the call, in order:\n" + "\n".join(steps)
    )
    return Persona(
        role=Role.CUSTOMER,
        voice=voice,
        instructions=instructions,
        opening="Your phone rang and you have just picked up. Answer it now.",
    )


def default_company_persona(*, day: str, voice: str) -> Persona:
    """When a tester rings the company number directly: the wedding-ride story."""
    return company_persona(
        SCENARIOS["ride"], Twist.WRONG_REFERENCE, day=day, voice=voice, previous_reference=None
    )
