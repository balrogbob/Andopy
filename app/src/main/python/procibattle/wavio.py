"""Read and write mono/stereo 16-bit WAV files with the standard library (+ numpy arrays)."""

import wave


def write_wav(path, samples, rate=22050):
    """samples: float array in [-1, 1], shape (n,) for mono or (n, 2) for stereo."""
    import numpy as np

    data = np.asarray(samples, dtype=float)
    channels = 1 if data.ndim == 1 else data.shape[1]
    pcm = (np.clip(data, -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())


def read_wav(path):
    """Returns (float samples in [-1, 1], rate). 16-bit PCM only."""
    import numpy as np

    with wave.open(str(path), "rb") as w:
        if w.getsampwidth() != 2:
            raise ValueError("only 16-bit WAV files are supported")
        channels, rate = w.getnchannels(), w.getframerate()
        data = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(float) / 32767
    return (data.reshape(-1, channels) if channels > 1 else data), rate
