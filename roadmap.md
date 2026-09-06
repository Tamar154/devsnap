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

## Step 3: Local transcription experiment

Compared `base.en` and `small.en` with [experiments/transcribe_microphone.py](experiments/transcribe_microphone.py) using six developer-oriented utterances. Both models ran locally on the CPU with `int8` compute. The first five recordings were five seconds each, while the sixth was 15 seconds; within each test, both models transcribed the same 16 kHz mono recording.

Phrases used for testing:

1. “Check the bug in the main folder.”
2. “The refresh token is not invalidated after logout.”
3. “What happens when the user ID is null?”
4. “We should add a timeout to the HTTP request.”
5. “The cache may return stale data after an update.”
6. “There seems to be a bug in the login handler because it crashes when the token is missing. We should add a test for an expired token. I’m also wondering whether refresh tokens should be stored in the database.”

Results:

| Model      | Meaning preserved |  Average model load | 5-second transcription average | 15-second transcription |
| ---------- | ----------------: | ------------------: | -----------------------------: | ----------------------: |
| `base.en`  | 4 of 6 utterances |        1.54 seconds |                   0.60 seconds |            0.94 seconds |
| `small.en` | 5 of 6 utterances | 1.68 seconds cached |                   1.90 seconds |            2.51 seconds |

In the five short-phrase tests, `base.en` misheard "logout" as "a low load" and "stale data" as "still that," while `small.en` preserved the wording of all five phrases.

The longer utterance produced a different tradeoff. `base.en` preserved the meaning but inserted "the" before "refresh tokens." `small.en` changed "add a test" to "edit test," which changes the requested action. The result suggests that model quality should be judged by the significance of errors, not only by the number of exact transcripts.

Decision for the MVP:

- provisionally use `small.en` as the initial default because it performed better overall, but validate the choice with a larger set of longer utterances
- load the model once and keep it in memory instead of reloading it for every recording
- download or verify the model during setup so the first transcription does not unexpectedly incur download time

## Step 4: Local note extraction experiment

Explored local note extraction with Ollama in [experiments/note_extraction.py](experiments/note_extraction.py), testing four Qwen and Gemma models with two prompts and two developer transcripts. The purpose was to learn how a Python application could send prompts to a local model, request structured JSON, validate the response with Pydantic, and observe model-loading and generation time.

All 16 responses passed schema validation, but some changed the meaning or assigned incorrect types and priorities. The experiment demonstrated that structured extraction works, while showing that valid JSON alone does not guarantee useful notes.

Decision for the MVP: do not use a local LLM for note extraction.

- Selecting a model reliably would require a larger labelled dataset and repeatable evaluation, adding work that would not directly advance the MVP.
- Distributing an inference runtime and multi-gigabyte model, alongside hardware requirements, would complicate installation and demonstrations.

The experiment was a useful technical investigation.

#### Architecture shift

DevSnap will use a hybrid approach:

- Audio capture remains local.
- Speech-to-text remains local using faster-whisper.
- The first implementation uses the English small.en model.
- DevSnap informs the user before downloading the speech-recognition model.
- The model is downloaded once and cached locally.
- Temporary audio is deleted after transcription.
- The transcript text is sent to an external API for note extraction.
- Extracted and validated notes are stored locally.
