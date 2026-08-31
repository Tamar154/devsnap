# DevSnap Roadmap

## Step 1: Define the MVP

Decided the initial product focus: a local-first tool for developers to capture spoken coding thoughts, turn them into notes, and keep the workflow uninterrupted.

See the MVP definition in [docs/devsnap-mvp.md](docs/devsnap-mvp.md).

## Step 2: Audio capture experiment

Tested the core recording behavior in [experiments/audio_capture.py](experiments/audio_capture.py).

What was done:

- captured audio from the default microphone
- kept it in memory
- played it back to confirm the recording worked
- printed sample rate, shape, duration, and dtype
