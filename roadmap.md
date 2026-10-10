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

The local-LLM experiment showed that local note extraction was technically possible but impractical to distribute for this MVP. DevSnap therefore moved to a hybrid architecture: audio capture and transcription remain local, while transcript text is sent to a cloud API for structured note extraction.

The selected cloud provider, model, privacy boundary, and failure behaviour are documented in Step 5.

## Step 5: Groq note extraction experiment

Implemented cloud-based note extraction with Groq in [experiments/groq_note_extraction.py](experiments/groq_note_extraction.py), using the prompt and transcript in [experiments/note_extraction_inputs.py](experiments/note_extraction_inputs.py) and the Pydantic schema in [experiments/note.py](experiments/note.py).

The experiment:

- loads `GROQ_API_KEY` from the environment, with `.env` support for development
- sends the transcript to Groq's `openai/gpt-oss-20b` model
- requests a strict JSON response derived from `NotesResponse.model_json_schema()`
- validates the returned JSON with Pydantic before printing it
- fails explicitly when the API key is missing, the response is empty, or the response does not match the schema

The model returned three valid notes corresponding to the three thoughts in the transcript: a high-priority bug, a medium-priority task, and a low-priority question.

This completed the initial integration check and demonstrated the intended request-and-validation path. Broader evaluation of extraction quality, latency, rate limits, provider outages, and retry behaviour remains future work.

### Model choice

The experiment used `openai/gpt-oss-20b` as the initial Groq model. This was a practical MVP choice rather than a conclusion that it is the most accurate available model.

The model was selected because:

- Groq classifies it as a production model rather than a preview model that may be removed at short notice.
- It supports strict structured output, allowing DevSnap to require responses that match its JSON Schema.
- It is sufficient for the narrow task of separating short transcripts and classifying notes.
- Groq currently lists it as faster and less expensive than `openai/gpt-oss-120b`.
- The 120B alternative would add unnecessary cost without evidence that DevSnap needs its additional capability.
- `qwen/qwen3.8-27b` also supports strict structured output, but Groq currently classifies it as a preview model and lists it as slower and more expensive.
- Models without strict structured-output support would require additional handling for malformed or schema-incompatible responses.

It was therefore chosen as the smallest practical production option that met DevSnap's strict structured-output requirements. No broad model-quality benchmark was performed because that would require a representative labelled dataset and would not directly advance the MVP.

The model identifier remains an implementation detail rather than a permanent product decision. It can be changed if Groq changes its supported models, pricing, or limits, or if real DevSnap usage reveals quality problems.

### Architecture

DevSnap will use a hybrid approach:

- Audio capture remains local.
- Speech-to-text remains local using `faster-whisper`.
- The first implementation uses the English `small.en` model.
- DevSnap informs the user before downloading the speech-recognition model.
- The model is downloaded once and cached locally.
- Temporary audio is deleted after transcription.
- Only transcript text is sent to Groq for note extraction.
- Extracted and validated notes are stored locally.

Users will create their own Groq account and provide their own API key. This avoids distributing a shared application key and gives each user control over their account and usage allowance.

Groq was selected over the Gemini free tier primarily because of data-handling considerations. Developer transcripts may contain source-code details, bugs, security concerns, filenames, and other confidential information. Groq states that inference data is not retained by default, subject to limited temporary logging, and offers a Zero Data Retention setting. Google states that data submitted through the unpaid Gemini API tier may be used to improve its products and may be reviewed by humans.

### Privacy and failure requirements

The application must clearly tell users:

> Audio is processed locally and is not uploaded. The resulting transcript text is sent to Groq to create structured notes.

A failed cloud request must not cause a spoken thought to be lost. If DevSnap is offline, the API key is invalid, the provider is unavailable, or a rate limit is reached, the transcript will be saved locally as unprocessed and can be retried later.

### Decision

Use `faster-whisper` with `small.en` for local speech-to-text and Groq for cloud-based structured note extraction.

Keep transcription and note extraction behind small internal interfaces so that the speech model or cloud provider can be changed later without rewriting the rest of the application.

The technical feasibility experiments are complete. The next stage is implementing the actual MVP.

## Step 6: Global hold-to-record shortcut experiment

Tested the global shortcut behavior with `pynput` in [experiments/global_hotkey.py](experiments/global_hotkey.py).

The experiment:

- listens for keyboard events while another application has focus
- tracks currently pressed keys using a set
- starts the logical recording state when Left Ctrl, Left Alt, and Space are held together
- stops the logical recording state when any required key is released
- prevents Windows keyboard auto-repeat from producing repeated start events
- stops the listener when Escape is released

The initial test showed that Windows produces repeated press events while Space remains held. Tracking the pressed keys and maintaining a separate `combination_is_held` state reduced these events to one logical start and one logical stop.

The shortcut worked while other applications had focus and across the tested keyboard layouts. The experiment intentionally uses the left Ctrl and left Alt keys. Right-side modifier support is not required for the initial implementation.

A second experiment in [experiments/hotkey_ui.py](experiments/hotkey_ui.py) verified that the global listener can operate alongside a PySide6 application.

The PySide6 experiment:

- displays a small status window
- changes the status from `Ready` to `Recording` when the shortcut is held
- returns the status to `Ready` when the shortcut is released
- uses a Qt signal to pass status changes from the keyboard-listener thread to the PySide6 UI
- stops the keyboard listener when the application exits

### Shortcut conflicts

`pynput` listens for global keyboard events but does not reserve the shortcut through Windows. It therefore cannot detect every conflict with another application. No conflict was observed in the applications used during the experiment, but this does not guarantee that the shortcut is unused everywhere.

DevSnap will use Left Ctrl + Left Alt + Space as the default and allow the user to select another shortcut if a conflict occurs.

### Decision for the MVP

Use `pynput` for global hold-to-record shortcut detection and PySide6 signals to notify the UI of press and release transitions.

The feasibility experiments are now complete. The next stage is defining the application architecture, data model, state transitions, and implementation order.

## Step 7: Recording and transcription application flow

Implemented the first end-to-end DevSnap application flow.

The application now:

- listens for the global Left Ctrl + Left Alt + Space shortcut
- records microphone audio while the shortcut is held
- rejects empty recordings and recordings shorter than 0.5 seconds
- transcribes valid audio locally using `faster-whisper` with `small.en`
- performs transcription on a worker thread so the UI remains responsive
- displays ready, recording, and transcribing states
- displays the completed transcript or a transcription error
- releases the hotkey, microphone, and worker-thread resources during shutdown

The application uses an `ApplicationController` to own workflow state and coordinate the recorder, transcription worker, and UI. The Whisper model is loaded on the first valid transcription and then kept in memory for reuse.

## Step 8: Project management and UI separation

Implemented local project management with SQLite and a persistent project sidebar.

The application now:

- loads saved projects at startup in alphabetical order
- creates projects and makes the newly created project active
- selects existing projects and displays the active project's name
- provides a per-project actions menu for rename and delete
- requires the exact project name to be typed before deletion
- rejects empty names and case-insensitive duplicate names
- preserves project changes across application restarts

The application starts without an active project. Renaming the active project updates its displayed name, while deleting it returns the application to no active project. Renaming or deleting another project preserves the current active project.

### Architecture

Renamed `ApplicationController` to `CaptureController` to make its recording and transcription responsibility explicit. Project management is coordinated separately by `ProjectController`.

Responsibilities are divided as follows:

- `ProjectSidebar` owns the project list, action menus, input dialogs, and deletion confirmation.
- `MainWindow` arranges the sidebar and capture content, displays the active-project heading, and presents errors.
- `ProjectController` coordinates project operations and owns the active-project state.
- `ProjectRepository` handles project queries and persistence.
- `Database` opens the SQLite connection and initializes the schema.
- `app.py` creates the components and connects their signals.

The UI emits user requests, the controller calls the repository, and controller signals update the UI. After a successful project mutation, the project list is refreshed before the active-project display is restored.

Project data is stored in an application-specific local data directory rather than the repository or launch directory.

### Error handling and tests

The repository translates duplicate-name database errors into `ProjectNameAlreadyExistsError`. The controller reports expected input errors through its error signal, and the UI displays a warning.

Added controller tests using an isolated in-memory SQLite database. The tests cover loading, creation, selection, rename, deletion, expected errors, active-project state transitions, and the order of list and active-project updates.

### Next stage

Connect the active project to the capture workflow and introduce local note persistence. Project management currently operates independently of recording and transcription.
