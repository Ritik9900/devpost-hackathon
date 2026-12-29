"""TwiML builders (AGENTS.md 7.3 and 7.5)."""

from typing import Any, Literal

from twilio.twiml.voice_response import Connect, Dial, VoiceResponse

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


def witness_stream_twiml(*, host: str, session_id: str, token: str) -> str:
    """The witness on Gemini Live: a bidirectional media stream, then hang up our leg."""
    response = VoiceResponse()
    connect = Connect(action=f"https://{host}/twilio/voice/connect-action", method="POST")
    stream = connect.stream(url=f"wss://{host}/twilio/witness/stream")
    stream.parameter(name="session_id", value=session_id)
    stream.parameter(name="token", value=token)
    response.append(connect)
    return str(response)


def media_stream_twiml(*, host: str, token: str) -> str:
    """A simulated person: a bidirectional media stream to our Gemini bridge."""
    response = VoiceResponse()
    connect = Connect()
    stream = connect.stream(url=f"wss://{host}/twilio/sim/stream")
    stream.parameter(name="token", value=token)
    response.append(connect)
    return str(response)


def conference_twiml(name: str, *, label: str, listen_only: bool = False) -> str:
    """The browser joins a test call's conference.

    A speaking browser ends the call when it leaves. A listening browser is muted and can come
    and go without ending anything.
    """
    response = VoiceResponse()
    dial = Dial()
    dial.conference(
        name,
        beep="false",
        muted=listen_only,
        start_conference_on_enter=not listen_only,
        end_conference_on_exit=not listen_only,
        participant_label=label,
    )
    response.append(dial)
    return str(response)


def voicemail_twiml(message: str) -> str:
    """A short pause for the beep, the detail-free voicemail line, then hang up."""
    response = VoiceResponse()
    response.pause(length=1)
    response.say(message)
    response.hangup()
    return str(response)


def code_call_twiml(code: str) -> str:
    """F13: the one-time code, read twice, with no other detail."""
    spaced = " ".join(code)
    response = VoiceResponse()
    response.pause(length=1)
    response.say(f"Your code for the promises page is {spaced}. Again, {spaced}.")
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
