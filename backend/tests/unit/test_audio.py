import numpy as np

from app.integrations.audio import (
    Downsampler,
    gemini_to_twilio,
    pcm16_to_ulaw,
    ulaw_to_pcm16,
)


def tone(freq: float, rate: int, seconds: float, amplitude: float = 8000) -> bytes:
    t = np.arange(int(rate * seconds)) / rate
    return (amplitude * np.sin(2 * np.pi * freq * t)).astype("<i2").tobytes()


def test_ulaw_round_trip_is_close() -> None:
    pcm = tone(440, 8000, 0.1)
    back = np.frombuffer(ulaw_to_pcm16(pcm16_to_ulaw(pcm)), dtype="<i2").astype(int)
    original = np.frombuffer(pcm, dtype="<i2").astype(int)
    # mu-law keeps about 2% relative error at this level.
    assert np.max(np.abs(back - original)) < 400


def test_ulaw_known_codes() -> None:
    assert pcm16_to_ulaw(np.array([0], dtype="<i2").tobytes()) == b"\xff"
    assert ulaw_to_pcm16(b"\xff") == np.array([0], dtype="<i2").tobytes()
    loud = np.frombuffer(ulaw_to_pcm16(b"\x00\x80"), dtype="<i2")
    assert loud[0] < -30000 and loud[1] > 30000


def test_ulaw_sizes() -> None:
    assert len(pcm16_to_ulaw(b"\x00\x00" * 160)) == 160
    assert len(ulaw_to_pcm16(b"\xff" * 160)) == 320


def test_downsampler_keeps_low_tones_and_rate() -> None:
    down = Downsampler(3)
    out = b"".join(down.process(chunk) for chunk in _chunks(tone(440, 24000, 0.3), 960))
    samples = np.frombuffer(out, dtype="<i2")
    assert abs(len(samples) - 2400) <= 1  # 0.3 s at 8 kHz
    assert np.max(np.abs(samples[200:])) > 6000  # the 440 Hz tone survives


def test_downsampler_removes_tones_above_the_phone_band() -> None:
    down = Downsampler(3)
    samples = np.frombuffer(down.process(tone(7000, 24000, 0.3)), dtype="<i2")
    assert np.max(np.abs(samples[100:])) < 800  # would alias to 1 kHz without the filter


def test_chunking_does_not_change_the_result() -> None:
    audio = tone(300, 24000, 0.2)
    whole = Downsampler(3).process(audio)
    down = Downsampler(3)
    parts = b"".join(down.process(chunk) for chunk in _chunks(audio, 1234))
    assert parts == whole


def test_gemini_to_twilio_gives_ulaw_at_8k() -> None:
    assert len(gemini_to_twilio(Downsampler(3), tone(300, 24000, 0.06))) == 480


def _chunks(data: bytes, size: int) -> list[bytes]:
    size -= size % 2
    return [data[i : i + size] for i in range(0, len(data), size)]
