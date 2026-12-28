"""Every spoken line (AGENTS.md 4.2). Numbers and dates are written as words for speech.

Voicemail and the follow-up opening never include the company, amount or reference number.
"""

from app.domain.limits import Refusal
from app.domain.scheduling import NoPlan

# ---- greeting and consent ------------------------------------------------------------------

GREETING_NEW = (
    "Hi, I'm an AI that notes what companies promise you. "
    "May I call this number back when a promise is due? Yes or no."
)
CONSENT_YES = "Thanks."
CONSENT_NO = "No problem, I won't call you."
CONSENT_REPEAT = "Sorry, may I call this number back when a promise is due? Yes or no."
ASK_TIME_ZONE = "Which time zone are you in? For example, Eastern or Pacific."


def greeting_known(wake: str) -> str:
    return f"I'm ready. Merge me in, then say {wake}, introduce yourself. Or press two to practise."


def ready(wake: str) -> str:
    return f"Merge me in, then say {wake}, introduce yourself. Or press two to practise."


def merge_reminder(wake: str) -> str:
    return f"I'm still here. Once you've merged me in, say {wake}, introduce yourself."


# ---- the witnessed call --------------------------------------------------------------------

ANNOUNCEMENT = (
    "Hello. I'm an AI that turns speech into notes about promises. I don't keep audio. "
    "If you'd like me to leave, just say so."
)
NOTHING_FOUND = "I haven't heard a specific promise yet."
ONE_MOMENT = "One moment."
NOTES_TROUBLE = "I'm having trouble with my notes."
WHAT_TO_CHANGE = "What should I change?"
WHAT_TO_NOTE = "What should I note?"
HEDGED = "They said it should happen, not that it will."
NO_DATE = "No date was given."

ASK_DUE = "When is that due?"
ASK_REFERENCE = "Is there a reference number?"
ASK_REP_NAME = "What's the representative's first name?"
ASK_PARTY = "Who will do that, the company or you?"


def ask_due_date(due_text: str) -> str:
    return f"Which date is {due_text}?"


def recap_line(subject: str, due_phrase: str | None, *, hedged: bool) -> str:
    """ "I heard {what}, by {due}." The subject is already phrased to follow "I heard".

    `due_phrase` includes its preposition: "by noon on Friday the eighth of January", or the
    words as said ("within five business days") when they could not be resolved to a date.
    """
    line = f"I heard {subject}, {due_phrase}." if due_phrase else f"I heard {subject}. {NO_DATE}"
    return f"{line} {HEDGED}" if hedged else line


def reference_line(reference_words: str) -> str:
    return f"Reference {reference_words}."


def more_items(count_words: str, count: int) -> str:
    noun = "promise" if count == 1 else "promises"
    return f"I heard {count_words} more {noun}. Ask for a recap to hear the rest."


def changed(field: str, value: str) -> str:
    return f"Changed. The {field} is {value}."


def noted(field: str, value: str) -> str:
    return f"Noted. The {field} is {value}."


def changed_action(value: str) -> str:
    return f"Changed. I heard {value}."


def added(line: str) -> str:
    return f"Added. {line}"


# ---- leaving -------------------------------------------------------------------------------

OBJECTION = "Of course. I'm leaving now, and my notes are deleted."
LEAVE = "Okay, I'm leaving the call now."
LEAVE_KEPT_NOTES = "Okay, I'm leaving the call now. I've kept my notes."
SESSION_LIMIT = "I've reached my time limit, so I'm leaving the call now."

# ---- refusals from the inbound webhook ------------------------------------------------------

UNAVAILABLE = "Sorry, I can't join right now."
NO_CALLER_ID = "Sorry, I can only join calls from a number that shows caller ID."
INBOUND_LIMIT = "Sorry, this number has reached today's limit. Please try again tomorrow."

# ---- practice mode (AGENTS.md 14) ----------------------------------------------------------

PRACTICE_INTRO = (
    "This is a practice run, not a real call. I'll play a fictional transport company rep. "
    "Listen, then ask me what I heard."
)
PRACTICE_REP_LINES = (
    "Thanks for waiting. We'll email you by noon tomorrow showing that a van with a ramp has "
    "been assigned. To keep the ride, reply yes by four tomorrow afternoon. "
    "Your reference is four seven two nine."
)
PRACTICE_CORRECTION_HINT = (
    "Now pretend the rep corrects the reference. Say: the reference is four seven nine two."
)
PRACTICE_CALLBACK_QUESTION = (
    "For this demo, may I call this number in one minute instead of waiting until tomorrow?"
)
PRACTICE_SCHEDULED = (
    "Great. Hang up now, and I'll call you in about a minute. "
    "When I do, try saying: the email just says ride booked."
)
PRACTICE_DECLINED = "No problem. That's the end of the practice. Goodbye."


def practice_prompt_wake(wake: str) -> str:
    return f"That was the rep. Now say: {wake}, what did you get?"


_REFUSAL_REASONS: dict[str, str] = {
    Refusal.CALLBACKS_DISABLED: "callbacks are switched off right now",
    Refusal.NO_CONSENT: "I don't have your permission to call",
    Refusal.COUNTRY_NOT_ALLOWED: "I can't call numbers in your country",
    Refusal.NO_TIME_ZONE: "I don't know your time zone",
    Refusal.TOO_MANY_ATTEMPTS: "I've already tried to call too many times",
    Refusal.DAILY_CAP: "today's calling limit has been reached",
    Refusal.NUMBER_DAILY_CAP: "I've already called this number today",
    # Also covers NoPlan.OUTSIDE_HOURS, which has the same value.
    Refusal.OUTSIDE_HOURS: (
        "I only call between nine in the morning and eight in the evening, your time"
    ),
    NoPlan.NO_DATE: "I don't have a date to check",
    NoPlan.NO_WINDOW_BEFORE_CUTOFF: "there's no time I'm allowed to call before your deadline",
}


def refusal_reason(reason: str) -> str:
    return _REFUSAL_REASONS.get(reason, "I'm not able to call right now")


def practice_cant_call(reason: str) -> str:
    return (
        f"I can't call you back for this demo, because {refusal_reason(reason)}. "
        "That's the end of the practice. Goodbye."
    )


# ---- follow-up call (AGENTS.md 7.5) --------------------------------------------------------

FOLLOWUP_OPENING = (
    "Hi, it's your AI call witness. Am I speaking with the person who asked me to check on "
    "something? Is now a good time?"
)
FOLLOWUP_OPENING_RETRY = (
    "Sorry, I didn't catch that. Are you the person who asked me to check on something, "
    "and is now a good time?"
)
KEPT = "Good. I've marked that as done."
BROKEN = "So it hasn't happened yet."
OFFER_FACTS = "Would you like the details for your call?"
OFFER_REPEAT = "Would you like me to repeat that?"
ASK_WHEN = "Okay. When should I call back?"
WRONG_PERSON = "Sorry to bother you. I won't call this number again. Goodbye."
STOP_CALLING = "Okay. I won't call you again. Goodbye."
GOODBYE = "Good luck with your call. Goodbye."
GIVE_UP = "I'll leave it there for now. Goodbye."
NO_RESCHEDULE = "Okay. I won't call again about this. Goodbye."
FOLLOWUP_OBJECTION = "Of course. I'm leaving now."
VOICEMAIL = "Hi, your call witness has a reminder for you. Call this number when you're free."

_FALLBACK_QUESTIONS = {
    "refund": "Did the money arrive?",
    "payment": "Did the money arrive?",
    "callback": "Did they call you back?",
    "visit": "Did the visit happen?",
    "delivery": "Did it arrive?",
    "document": "Did the document arrive?",
    "fix": "Is it fixed?",
}


def _opening(call_day: str) -> str:
    """ "on Thursday" becomes "On Thursday", to start a sentence."""
    return call_day[:1].upper() + call_day[1:]


def followup_question(success_test: str | None, action: str, call_day: str, what: str) -> str:
    """ "Does {what you received} say {expected detail}?", or a question about the result.

    `call_day` is a phrase such as "on Thursday" or "earlier today".
    """
    if success_test:
        return success_test
    question = _FALLBACK_QUESTIONS.get(action, "Did that happen?")
    return f"{_opening(call_day)}, I heard {what}. {question}"


def question_retry(question: str) -> str:
    return f"Sorry, I didn't catch that. {question} You can say yes, no, or only partly."


def cutoff_line(what: str, due_phrase: str) -> str:
    return f"I heard you need to {what}, {due_phrase}."


def partial(missing: str | None, cutoff: str | None) -> str:
    gap = f"So {missing} is still missing." if missing else "So part of it is still missing."
    return " ".join(p for p in (gap, cutoff, OFFER_FACTS) if p)


def broken(cutoff: str | None) -> str:
    return " ".join(p for p in (BROKEN, cutoff, OFFER_FACTS) if p)


def not_yet(due: str, cutoff: str | None) -> str:
    """For a progress check: an unexpired promise is never called broken."""
    opening = f"Okay, not yet. It isn't due until {due}."
    return " ".join(p for p in (opening, cutoff, OFFER_FACTS) if p)


def kept(cutoff: str | None) -> str:
    reminder = f"Remember, {cutoff[0].lower()}{cutoff[1:]}" if cutoff else None
    return " ".join(p for p in (KEPT, reminder, "Goodbye.") if p)


def chase_facts(call_day: str, what: str, due_phrase: str | None, reference: str | None) -> str:
    """ "On {call_day}, I heard {what} by {due}. The reference is {reference}."

    The caller passes the reference already spelled out with pauses, to be read slowly.
    """
    heard = f"{_opening(call_day)}, I heard {what}"
    line = f"{heard}, {due_phrase}." if due_phrase else f"{heard}."
    if reference:
        line += f" The reference is {reference}."
    return line


def other_date(due: str) -> str:
    return f"You told me it's now expected {due}. Shall I check with you after that?"


def rescheduled(when: str) -> str:
    return f"Okay. I'll call you back {when}. Goodbye."


def cant_reschedule(reason: str) -> str:
    return f"Sorry, I can't call then, because {refusal_reason(reason)}. {NO_RESCHEDULE}"


def recall_offer(wake: str) -> str:
    return (
        f"If you'd like me on your next call, say {wake}, wait. Then add the company. "
        "Otherwise, goodbye."
    )


def waiting_ack(wake: str) -> str:
    return f"Okay, I'll stay quiet. When you've added them, say {wake}, introduce yourself."
