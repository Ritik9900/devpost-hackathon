"""Every spoken line. Numbers and dates are written as words for speech (AGENTS.md 4.2)."""

# Milestone 0 greeting: the known-caller line from AGENTS.md 4.2 without "Or press two to
# practise", because practice mode (F8) is not built yet.
SPIKE_GREETING = "I'm ready. Merge me in, then say {wake}, introduce yourself."

ANNOUNCEMENT = (
    "Hello. I'm an AI assistant, added to this call to note what's agreed. "
    "I'm not recording audio. If you'd rather I left, just say so."
)
NOTHING_FOUND = "I haven't heard a specific promise yet."
OBJECTION = "Of course. I'm leaving now, and my notes are deleted."
SESSION_LIMIT = "I've reached my time limit, so I'm leaving the call now."


def spike_greeting(wake_phrase: str) -> str:
    return SPIKE_GREETING.format(wake=wake_phrase)
