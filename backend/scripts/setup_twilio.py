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

from twilio.rest import Client
from twilio.rest.api.v2010.account.incoming_phone_number import IncomingPhoneNumberInstance

from app.config import load_settings
from app.integrations.twilio.calls import rest_client

MANUAL_STEPS = (
    "Upgrade the account: trial accounts do not include Conversation Relay.",
    "Voice settings > Privacy & Security: accept the Predictive and Generative AI/ML "
    "Features Addendum.",
    "Voice Geographic Permissions: allow only the countries in ALLOWED_CALLBACK_COUNTRIES "
    "and the owner's own.",
    "Usage triggers: daily spend alerts, for example at $3 and $8.",
    "Optional (P1): create a Conversation Memory store and set TWILIO_MEMORY_STORE_ID.",
    "For the browser phone: create a TwiML App with voice URL "
    "https://<PUBLIC_HOST>/twilio/voice/browser and set TWILIO_TWIML_APP_SID.",
)


@dataclass(frozen=True, slots=True)
class Change:
    field: str
    current: str | None
    desired: str


def desired_config(host: str, path: str = "/twilio/voice/inbound") -> dict[str, str]:
    return {
        "voice_url": f"https://{host}{path}",
        "voice_method": "POST",
        "status_callback": f"https://{host}/twilio/voice/status",
        "status_callback_method": "POST",
    }


def plan_number(
    client: Client, number: str, desired: dict[str, str]
) -> tuple[IncomingPhoneNumberInstance, list[Change]] | None:
    found = client.incoming_phone_numbers.list(phone_number=number, limit=1)
    if not found:
        return None
    record = found[0]
    changes = [
        Change(name, getattr(record, name, None), value)
        for name, value in desired.items()
        if getattr(record, name, None) != value
    ]
    return record, changes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="make the changes (owner approval)")
    args = parser.parse_args()

    settings = load_settings()
    rest = settings.twilio_rest()
    if rest is None:
        print("Set TWILIO_ACCOUNT_SID, TWILIO_API_KEY, TWILIO_API_SECRET and TWILIO_PHONE_NUMBER.")
        return 2
    client = rest_client(
        account_sid=rest.account_sid, api_key=rest.api_key, api_secret=rest.api_secret
    )
    host = settings.public_host
    wanted = [("Witness", rest.phone_number, desired_config(host))]
    for label, number in (
        ("Simulated company", settings.sim_rep_number),
        ("Simulated customer", settings.sim_customer_number),
    ):
        if number:
            wanted.append((label, number, desired_config(host, "/twilio/sim/inbound")))

    plans: list[tuple[IncomingPhoneNumberInstance, list[Change]]] = []
    for label, number, desired in wanted:
        plan = plan_number(client, number, desired)
        print(f"\n{label} number:")
        if plan is None:
            print("  not a number on this account")
            return 2
        plans.append(plan)
        for change in plan[1] or []:
            print(f"  {change.field}: {change.current!r} -> {change.desired!r}")
        if not plan[1]:
            print("  nothing to change")
    changes = [change for _, changed in plans for change in changed]
    print("\nDo these by hand in the Twilio Console (AGENTS.md 6):")
    for step in MANUAL_STEPS:
        print(f"  - {step}")

    if changes and not args.apply:
        print("\nNothing was changed. Run again with --apply to make the changes above.")
        return 0
    for record, changed in plans:
        if changed:
            record.update(**{c.field: c.desired for c in changed})
    if changes:
        print("\nApplied.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
