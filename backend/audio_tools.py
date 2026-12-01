"""Turn any browser or phone recording into 16 kHz mono WAV pieces that speech models accept."""
import io
import wave

import av
import numpy as np

RATE = 16000


def to_pcm16k(data: bytes) -> np.ndarray:
    """Decode WebM/Opus, Ogg, MP4/AAC, MP3 or WAV into mono int16 samples at 16 kHz."""
    pieces = []
    with av.open(io.BytesIO(data)) as container:
        stream = next((s for s in container.streams if s.type == "audio"), None)
        if stream is None:
            raise ValueError("there is no audio track")
        resampler = av.AudioResampler(format="s16", layout="mono", rate=RATE)
        for frame in container.decode(stream):
            for out in resampler.resample(frame):
                pieces.append(out.to_ndarray().reshape(-1))
        for out in resampler.resample(None):
            pieces.append(out.to_ndarray().reshape(-1))
    return np.concatenate(pieces).astype(np.int16) if pieces else np.zeros(0, np.int16)


def split(samples: np.ndarray, max_seconds: float = 28.0, search_seconds: float = 14.0) -> list[np.ndarray]:
    """Cut long audio at the quietest 0.2 s in the second half of each piece, so no word is cut in half."""
    limit, window, search = int(max_seconds * RATE), int(0.2 * RATE), int(search_seconds * RATE)
    chunks, start = [], 0
    while len(samples) - start > limit:
        lo, hi = start + limit - search, start + limit
        energy = np.cumsum(np.concatenate([[0.0], samples[lo:hi].astype(np.float64) ** 2]))
        moving = energy[window:] - energy[:-window]
        cut = lo + int(np.argmin(moving)) + window // 2
        chunks.append(samples[start:cut])
        start = cut
    chunks.append(samples[start:])
    return [c for c in chunks if len(c) >= RATE // 10]


def is_silent(samples: np.ndarray, threshold: float = 120.0) -> bool:
    """Whisper-style models invent text on silence, so silent pieces are never sent."""
    if not len(samples):
        return True
    return float(np.sqrt(np.mean(samples.astype(np.float64) ** 2))) < threshold


def wav_bytes(samples: np.ndarray) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(samples.astype("<i2").tobytes())
    return buf.getvalue()
