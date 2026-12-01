import io

import av
import numpy as np

import audio_tools


def _browser_recording(samples: np.ndarray, rate: int = 48000) -> bytes:
    """What Chrome's MediaRecorder sends: Opus audio in a WebM container."""
    buf = io.BytesIO()
    with av.open(buf, mode="w", format="webm") as container:
        stream = container.add_stream("libopus", rate=rate, layout="mono")
        frame = av.AudioFrame.from_ndarray(samples.reshape(1, -1), format="s16", layout="mono")
        frame.rate = rate
        for packet in stream.encode(frame):
            container.mux(packet)
        for packet in stream.encode(None):
            container.mux(packet)
    return buf.getvalue()


def test_long_dictation_is_cut_in_the_pauses():
    rate = 48000
    speech = lambda s: (np.sin(2 * np.pi * 300 * np.arange(int(s * rate)) / rate) * 7000).astype(np.int16)  # noqa: E731
    pause = lambda s: np.zeros(int(s * rate), np.int16)  # noqa: E731
    recording = np.concatenate([speech(25), pause(1.0), speech(20), pause(1.0), speech(20)])
    samples = audio_tools.to_pcm16k(_browser_recording(recording, rate))
    assert abs(len(samples) / audio_tools.RATE - 67) < 0.2

    chunks = audio_tools.split(samples)
    assert len(chunks) == 3
    assert all(len(c) <= 28 * audio_tools.RATE for c in chunks)
    assert sum(len(c) for c in chunks) == len(samples), "nothing is lost or repeated"
    edges = np.cumsum([len(c) for c in chunks])[:-1] / audio_tools.RATE
    assert 25 < edges[0] < 26 and 46 < edges[1] < 47, "each cut falls inside a pause"


def test_silence_and_wav_output():
    assert audio_tools.is_silent(np.zeros(16000, np.int16))
    assert not audio_tools.is_silent((np.ones(16000) * 3000).astype(np.int16))
    wav = audio_tools.wav_bytes(np.zeros(1600, np.int16))
    assert wav[:4] == b"RIFF" and len(audio_tools.to_pcm16k(wav)) == 1600
