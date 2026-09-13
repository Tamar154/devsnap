"""
1. Record five seconds from the default microphone.
2. Keep the audio in memory.
3. Play it back.
4. Print basic information such as sample rate, shape, and duration.
"""

import sounddevice as sd

duration = 5
sample_rate = 16_000
channels = 1

print("recording...")
my_recording = sd.rec(
    int(duration * sample_rate),
    samplerate=sample_rate,
    channels=channels,
    dtype="float32",
)

sd.wait()
print("Recording finished")

print(f"Shape: {my_recording.shape}")
print(f"Data type: {my_recording.dtype}")
print(f"Duration: {my_recording.shape[0] / sample_rate:.2f} seconds")

print("Playing recording...")
sd.play(my_recording, samplerate=sample_rate)
sd.wait()
print("Playback finished.")
