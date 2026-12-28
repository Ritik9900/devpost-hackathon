import xml.etree.ElementTree as ET

import pytest

from app.integrations.twilio.twiml import SpeechSetup, hangup_twiml, merged_call_twiml


def _relay(setup: SpeechSetup = "A", voice: str | None = None) -> ET.Element:
    xml = merged_call_twiml(
        host="example.test",
        session_id="sid",
        token="tok",
        greeting="Hi",
        hints="hey marigold",
        voice=voice,
        speech_setup=setup,
    )
    root = ET.fromstring(xml)
    connect = root.find("Connect")
    assert connect is not None
    assert connect.get("action") == "https://example.test/twilio/voice/connect-action"
    relay = connect.find("ConversationRelay")
    assert relay is not None
    return relay


def test_core_attributes() -> None:
    relay = _relay()
    assert relay.get("url") == "wss://example.test/twilio/relay"
    expected = {
        "interruptible": "dtmf",
        "reportInputDuringAgentSpeech": "any",
        "partialPrompts": "true",
        "echoPromptFiltering": "true",
        "applicationReconnect": "true",
        "dtmfDetection": "true",
        "events": "speaker-events tokens-played",
        "hints": "hey marigold",
        "ttsProvider": "ElevenLabs",
        "transcriptionProvider": "Deepgram",
    }
    for key, value in expected.items():
        assert relay.get(key) == value, key
    assert relay.get("intelligenceService") is None
    assert relay.get("voice") is None
    params = {p.get("name"): p.get("value") for p in relay.findall("Parameter")}
    assert params == {"session_id": "sid", "token": "tok"}


@pytest.mark.parametrize(
    ("setup", "key", "value"),
    [("B", "turnDetection", "true"), ("C", "speechModel", "flux")],
)
def test_speech_setups(setup: SpeechSetup, key: str, value: str) -> None:
    assert _relay(setup).get(key) == value


def test_voice_is_optional() -> None:
    assert _relay(voice="v1").get("voice") == "v1"


def test_hangup() -> None:
    assert "<Hangup />" in hangup_twiml()
