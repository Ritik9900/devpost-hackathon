"""Point the Twilio number at this app: `uv run python scripts/setup_twilio.py [--apply]`.

Idempotent. Without --apply it only prints the plan: what it would change on the number and the
Console steps that must be done by hand (AGENTS.md 6). Changing the Console needs the owner's
approval (engineering rule 10), so nothing changes unless --apply is given.
"""

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

# Run as a script from backend/, so make the app package importable.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings
from app.integrations.twilio.calls import rest_client

MANUAL_STEPS = (
    "Upgrade the account: trial accounts do not include Conversation Relay.",
    "Voice settings > Privacy & Security: accept the Predictive and Generative AI/ML "
    "Features Addendum.",
    "Voice Geographic Permissions: allow only the countries in ALLOWED_CALLBACK_COUNTRIES "
    "and the owner's own.",
    "Usage triggers: daily spend alerts, for example at $3 and $8.",
    "Optional (P1): create a Conversation Memory store and set TWILIO_MEMORY_STORE_ID.",
)


@dataclass(frozen=True, slots=True)
class Change:
    field: str
    current: str | None
    desired: str


def desired_config(host: str) -> dict[str, str]:
    return {
        "voice_url": f"https://{host}/twilio/voice/inbound",
        "voice_method": "POST",
        "status_callback": f"https://{host}/twilio/voice/status",
        "status_callback_method": "POST",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="make the changes (owner approval)")
    args = parser.parse_args()

    settings = Settings()
    rest = settings.twilio_rest()
    if rest is None:
        print("Set TWILIO_ACCOUNT_SID, TWILIO_API_KEY, TWILIO_API_SECRET and TWILIO_PHONE_NUMBER.")
        return 2
    client = rest_client(
        account_sid=rest.account_sid, api_key=rest.api_key, api_secret=rest.api_secret
    )
    numbers = client.incoming_phone_numbers.list(phone_number=rest.phone_number, limit=1)
    if not numbers:
        print("TWILIO_PHONE_NUMBER is not a number on this account.")
        return 2
    number = numbers[0]

    changes = [
        Change(name, getattr(number, name, None), value)
        for name, value in desired_config(settings.public_host).items()
        if getattr(number, name, None) != value
    ]
    print("Plan for the Twilio number:")
    if not changes:
        print("  nothing to change")
    for change in changes:
        print(f"  {change.field}: {change.current!r} -> {change.desired!r}")
    print("\nDo these by hand in the Twilio Console (AGENTS.md 6):")
    for step in MANUAL_STEPS:
        print(f"  - {step}")

    if changes and not args.apply:
        print("\nNothing was changed. Run again with --apply to make the changes above.")
        return 0
    if changes:
        number.update(**{c.field: c.desired for c in changes})
        print("\nApplied.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
