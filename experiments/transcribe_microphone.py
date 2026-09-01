"""
1. Record five seconds.
2. Convert the recording from a two-dimensional mono array to a one-dimensional waveform (faster-whisper expects it)
3. Load base.en for CPU inference.
4. Transcribe the waveform.
5. Print the transcript.
6. Measure model-loading and transcription time separately.
"""

import time

import sounddevice as sd
from faster_whisper import WhisperModel

DURATION_SECONDS = 5
SAMPLE_RATE_HZ = 16_000
CHANNELS = 1

print("recording...")
my_recording = sd.rec(
    int(DURATION_SECONDS * SAMPLE_RATE_HZ),
    samplerate=SAMPLE_RATE_HZ,
    channels=CHANNELS,
    dtype="float32",
)

sd.wait()
print("Recording finished")

# sounddevice returns shape (samples, channels); faster-whisper expects (samples,).
audio = my_recording[:, 0]


model_names = ("base.en", "small.en")

# Load each model independently so model-loading and inference timings stay separate.
for model_name in model_names:
    print(f"\nModel: {model_name}")

    start = time.perf_counter()
    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    model_load_time = time.perf_counter() - start

    start = time.perf_counter()
    segments, info = model.transcribe(audio, language="en")
    transcript = " ".join(segment.text.strip() for segment in segments)
    transcript_time = time.perf_counter() - start

    print(f"Transcript: {transcript}")
    print(f"Model load time: {model_load_time:.2f} seconds")
    print(f"Transcription time: {transcript_time:.2f} seconds")
