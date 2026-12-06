import numpy as np
import sounddevice as sd

SAMPLE_RATE = 16_000
CHANNELS = 1
DTYPE = "float32"


class AudioRecorder:
    """
    `start()` start the existing microphone stream\n
    `stop()` stop the stream, combine chunks, return recording\n
    `close()` close the stream when DevSnap exits
    """

    def __init__(self) -> None:
        self._chunks = []
        self._stream = sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=CHANNELS,
            dtype=DTYPE,
            callback=self._on_audio,
        )

    def start(self) -> None:
        # reject if stream is already started
        if self._stream.active:
            raise RuntimeError("Recording is already in progress")

        # Clear old chunks
        self._chunks = []

        self._stream.start()

    def stop(self) -> np.ndarray:
        if not self._stream.active:
            raise RuntimeError("No recording is in progress")

        self._stream.stop()

        # Make sure we don't attempt to concatenate an empty array
        if not self._chunks:
            return np.array([], dtype=DTYPE)

        recording = np.concatenate(self._chunks)
        return recording[:, 0]

    def close(self) -> None:
        self._stream.close()

    def _on_audio(self, indata: np.ndarray, _frames, _time, _status) -> None:
        """
        Copies `indata` into `_chunks`
        """
        # indata shape: (samples in this block, channels)
        current = indata.copy()
        self._chunks.append(current)
