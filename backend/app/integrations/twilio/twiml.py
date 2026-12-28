"""TwiML builders (AGENTS.md 7.3)."""

from typing import Any, Literal

from twilio.twiml.voice_response import Connect, VoiceResponse

SpeechSetup = Literal["A", "B", "C"]

# Milestone 0 compares these. A: Deepgram default model with partial prompts.
# B: A plus turn detection. C: Deepgram Flux with partial prompts.
_SPEECH_SETUPS: dict[str, dict[str, Any]] = {
    "A": {},
    "B": {"turn_detection": True},
    "C": {"speech_model": "flux"},
}


def merged_call_twiml(
    *,
    host: str,
    session_id: str,
    token: str,
    greeting: str,
    hints: str,
    voice: str | None = None,
    speech_setup: SpeechSetup = "A",
) -> str:
    response = VoiceResponse()
    connect = Connect(action=f"https://{host}/twilio/voice/connect-action", method="POST")
    options: dict[str, Any] = {"voice": voice} if voice else {}
    options.update(_SPEECH_SETUPS[speech_setup])
    relay = connect.conversation_relay(
        url=f"wss://{host}/twilio/relay",
        welcome_greeting=greeting,
        welcome_greeting_interruptible="any",
        language="en-US",
        tts_provider="ElevenLabs",
        transcription_provider="Deepgram",
        hints=hints,
        interruptible="dtmf",
        report_input_during_agent_speech="any",
        dtmf_detection=True,
        partial_prompts=True,
        echo_prompt_filtering=True,
        application_reconnect=True,
        events="speaker-events tokens-played",
        **options,
    )
    relay.parameter(name="session_id", value=session_id)
    relay.parameter(name="token", value=token)
    response.append(connect)
    return str(response)


def hangup_twiml() -> str:
    response = VoiceResponse()
    response.hangup()
    return str(response)
