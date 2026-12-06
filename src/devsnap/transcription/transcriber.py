import numpy as np

from faster_whisper import WhisperModel


class Transcriber:
    def __init__(self) -> None:
        self._model: WhisperModel | None = None

    def transcribe(self, audio: np.ndarray) -> str:
        if audio.size == 0:
            raise ValueError("Cannot transcribe empty audio")

        if self._model is None:
            # Model is loaded only on the first transcription
            self._model = WhisperModel("small.en", device="cpu", compute_type="int8")

        segments, _ = self._model.transcribe(audio, language="en", vad_filter=True)
        transcript = " ".join(segment.text.strip() for segment in segments)

        if not transcript:
            raise ValueError("No speech was detected")

        return transcript
