# DevSnap

DevSnap is a desktop application for capturing programming thoughts without interrupting the coding workflow.

Developers frequently encounter bugs, edge cases, improvement ideas, and questions while writing code. DevSnap allows them to capture these thoughts using a global keyboard shortcut and automatically transform spoken thoughts into structured, project-specific notes.

## Features

- Global hold-to-record keyboard shortcut.
- Local speech-to-text transcription.
- Project creation, selection, renaming, and deletion.
- Display project-specific notes.
- Edit note content, category, and priority.
- Mark notes as completed or incomplete.
- Delete individual notes.
- Persistent transcript history for each project.
- AI-powered structured note extraction.
- Automatic note categorization and prioritization.
- Local SQLite storage.
- Background transcription and extraction for a responsive interface.
- Error handling that preserves saved transcripts when note extraction fails.

## How It Works

1. Select or create a project.
2. Hold **Left Ctrl + Left Alt + Space** to record a thought.
3. Release any of the shortcut keys to stop recording.
4. DevSnap transcribes the audio locally.
5. The transcript is saved as a capture associated with the selected project.
6. Groq processes the transcript and extracts structured notes.
7. The extracted notes are saved to the local database.

Each capture can produce zero, one, or multiple notes.

### Note Categories

| Category  | Description                                    |
| --------- | ---------------------------------------------- |
| Bug       | Incorrect or unexpected behavior               |
| Edge Case | A scenario requiring special handling          |
| Idea      | A potential improvement or feature             |
| Task      | An actionable development item                 |
| Question  | An unresolved question requiring investigation |

Notes are assigned a priority of **Low**, **Medium**, or **High**.

## Technology Stack

| Technology     | Purpose                               |
| -------------- | ------------------------------------- |
| Python         | Application logic                     |
| PySide6        | Desktop GUI and background processing |
| faster-whisper | Local speech-to-text transcription    |
| Groq           | LLM-powered note extraction           |
| Pydantic       | Structured response validation        |
| SQLite         | Local data persistence                |
| sounddevice    | Audio recording                       |
| pynput         | Global keyboard shortcut handling     |
| pytest         | Automated testing                     |
| uv             | Dependency and environment management |

## Architecture

DevSnap separates application logic, background processing, persistence, and the user interface.

- **Controllers:** Coordinate application workflows and state transitions.
- **Workers:** Perform transcription and note extraction in background threads.
- **Repositories:** Manage database operations.
- **Entities:** Represent projects, captures, and notes.
- **UI:** Displays application state, project information, and capture history.
- **Wiring:** Connects components through Qt signals and slots.

### Processing Pipeline

```text
Audio Recording
      |
      v
Local Transcription
      |
      v
Save Capture
      |
      v
Structured Note Extraction
      |
      v
Save Notes
```

Transcription and note extraction run in dedicated background threads, while controllers and database operations remain on the main thread.

### Data Model

```text
Project
  └── Capture (0..N)
        └── Note (0..N)
```

Original transcripts are stored separately from extracted notes, preserving the source material even when extraction fails.

## Getting Started

### Prerequisites

- Python 3.13 or later
- uv
- A Groq API key
- A microphone

### Installation

Clone the repository and install its dependencies:

```bash
git clone https://github.com/Tamar154/devsnap.git
cd devsnap
uv sync
```

### Configuration

Create a `.env` file in the project root:

```env
GROQ_API_KEY=your_api_key_here
```

The `.env` file is excluded from version control.

### Run the Application

```bash
uv run devsnap
```

## Privacy

Audio transcription runs locally. Transcripts are sent to Groq for structured note extraction.

Projects, transcripts, and extracted notes are stored locally in a SQLite database.

## Development Status

DevSnap is currently under active development.

### Planned

- [x] Display extracted notes in the UI
- [x] Note management
- [x] Note completion tracking
- [x] Filtering by category and priority
- [x] Category and priority counts
- [x] Showing and hiding completed notes
- [ ] UI improvements
