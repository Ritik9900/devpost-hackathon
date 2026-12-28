"""TwiML builders (AGENTS.md 7.3 and 7.5)."""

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


def _relay_twiml(
    *,
    host: str,
    session_id: str,
    token: str,
    greeting: str,
    hints: str,
    interruptible: str,
    voice: str | None,
    speech_setup: SpeechSetup,
) -> str:
    response = VoiceResponse()
    connect = Connect(action=f"https://{host}/twilio/voice/connect-action", method="POST")
    options: dict[str, Any] = {"voice": voice} if voice else {}
    options.update(_SPEECH_SETUPS[speech_setup])
    # No intelligenceService: Conversation Relay transcripts are then not stored by Twilio.
    relay = connect.conversation_relay(
        url=f"wss://{host}/twilio/relay",
        welcome_greeting=greeting,
        welcome_greeting_interruptible="any",
        language="en-US",
        tts_provider="ElevenLabs",
        transcription_provider="Deepgram",
        hints=hints,
        interruptible=interruptible,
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
    """The witnessed call. Only a keypress interrupts our speech, because two people talk."""
    return _relay_twiml(
        host=host,
        session_id=session_id,
        token=token,
        greeting=greeting,
        hints=hints,
        interruptible="dtmf",
        voice=voice,
        speech_setup=speech_setup,
    )


def followup_call_twiml(
    *,
    host: str,
    session_id: str,
    token: str,
    greeting: str,
    hints: str,
    voice: str | None = None,
    speech_setup: SpeechSetup = "A",
) -> str:
    """The follow-up call to one person, who may interrupt by speaking."""
    return _relay_twiml(
        host=host,
        session_id=session_id,
        token=token,
        greeting=greeting,
        hints=hints,
        interruptible="any",
        voice=voice,
        speech_setup=speech_setup,
    )


def voicemail_twiml(message: str) -> str:
    """A short pause for the beep, the detail-free voicemail line, then hang up."""
    response = VoiceResponse()
    response.pause(length=1)
    response.say(message)
    response.hangup()
    return str(response)


def say_and_hangup_twiml(message: str) -> str:
    response = VoiceResponse()
    response.say(message)
    response.hangup()
    return str(response)


def hangup_twiml() -> str:
    response = VoiceResponse()
    response.hangup()
    return str(response)
