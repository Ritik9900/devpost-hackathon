"""Audio for the phone bridge: G.711 mu-law at 8 kHz (Twilio) and 16-bit PCM (Gemini Live).

Twilio Media Streams carry mu-law, 8000 Hz, mono. Gemini Live accepts 16-bit PCM (8 kHz telephony
audio included) and returns 16-bit PCM at 24 kHz. Python 3.13 removed `audioop`, so the codec and
the resampler are written here with numpy.
"""

import numpy as np
import numpy.typing as npt

TWILIO_RATE = 8000
GEMINI_OUTPUT_RATE = 24000

_BIAS = 0x84
_CLIP = 32635


def _decode_table() -> npt.NDArray[np.int16]:
    codes = ~np.arange(256, dtype=np.int32) & 0xFF
    sign = codes & 0x80
    exponent = (codes >> 4) & 0x07
    mantissa = codes & 0x0F
    magnitude = ((mantissa << 3) + _BIAS) << exponent
    linear = np.where(sign != 0, _BIAS - magnitude, magnitude - _BIAS)
    return linear.astype(np.int16)


_DECODE = _decode_table()


def ulaw_to_pcm16(data: bytes) -> bytes:
    """mu-law bytes to little-endian 16-bit PCM at the same rate."""
    codes = np.frombuffer(data, dtype=np.uint8)
    return _DECODE[codes].astype("<i2").tobytes()


def pcm16_to_ulaw(data: bytes) -> bytes:
    """Little-endian 16-bit PCM to mu-law bytes at the same rate."""
    samples = np.frombuffer(data, dtype="<i2").astype(np.int32)
    sign = np.where(samples < 0, 0x80, 0)
    magnitude = np.minimum(np.abs(samples), _CLIP) + _BIAS
    exponent = np.floor(np.log2(magnitude)).astype(np.int32) - 7
    exponent = np.clip(exponent, 0, 7)
    mantissa = (magnitude >> (exponent + 3)) & 0x0F
    codes = ~(sign | (exponent << 4) | mantissa) & 0xFF
    return codes.astype(np.uint8).tobytes()


def _lowpass(taps: int, cutoff: float) -> npt.NDArray[np.float64]:
    """A windowed-sinc low-pass filter. `cutoff` is a fraction of the input sample rate."""
    n = np.arange(taps) - (taps - 1) / 2
    kernel = np.sinc(2 * cutoff * n) * np.hamming(taps)
    return kernel / kernel.sum()


class Downsampler:
    """Resample a PCM16 stream by an integer factor, keeping filter state between chunks.

    Gemini's 24 kHz output becomes Twilio's 8 kHz with a factor of 3. The low-pass filter stops
    high frequencies folding back into the narrow phone band as noise.
    """

    def __init__(self, factor: int, taps: int = 63) -> None:
        if factor < 1:
            raise ValueError("factor must be at least 1")
        self._factor = factor
        self._kernel = _lowpass(taps, 0.45 / factor)
        self._history = np.zeros(taps - 1, dtype=np.float64)
        self._phase = 0  # samples to skip at the start of the next chunk

    def process(self, data: bytes) -> bytes:
        if not data:
            return b""
        samples = np.frombuffer(data, dtype="<i2").astype(np.float64)
        padded = np.concatenate([self._history, samples])
        filtered = np.convolve(padded, self._kernel, mode="valid")
        self._history = padded[-(len(self._kernel) - 1) :]
        picked = filtered[self._phase :: self._factor]
        self._phase = (self._phase - len(filtered)) % self._factor
        return np.clip(np.round(picked), -32768, 32767).astype("<i2").tobytes()


def gemini_to_twilio(downsampler: Downsampler, pcm24k: bytes) -> bytes:
    """Gemini's 24 kHz PCM16 to Twilio's 8 kHz mu-law."""
    return pcm16_to_ulaw(downsampler.process(pcm24k))
