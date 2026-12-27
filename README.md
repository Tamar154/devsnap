# DevSnap

**Capture the thought. Stay in the flow.**

DevSnap is an AI-powered desktop application that transforms
spoken development thoughts into structured, project-specific notes
without interrupting the coding workflow.

![DevSnap application](docs/images/devsnap-dashboard.png)

## Motivation

While writing code, developers constantly encounter bugs, edge cases,
questions, and potential improvements.

Stopping to document each thought can interrupt concentration, while
postponing documentation often means forgetting important details.

I built DevSnap to solve this problem by making note-taking as simple
as holding a keyboard shortcut and speaking.

## Features

- Global hold-to-record keyboard shortcut.
- Local speech-to-text transcription using faster-whisper.
- AI-powered extraction of atomic, categorized notes.
- Automatic priority assignment.
- Project-based note organization.
- Note editing, deletion, and completion tracking.
- Category and priority filtering with dynamic counts.
- Persistent SQLite storage.
- Background processing to keep the interface responsive.
- Preservation of original transcripts independently of extracted notes.

## How It Works

1. Select or create a project.
2. Hold **Left Ctrl + Left Alt + Space** and speak.
3. Release the shortcut to stop recording.
4. DevSnap transcribes the recording locally.
5. The transcript is saved to the database.
6. Groq converts the transcript into structured notes.
7. The notes appear in the selected project.

### Example

**Spoken input:**

> The login endpoint accepts expired tokens.  
> We need to add tests for token validation.  
> Maybe we could introduce rate limiting in the future.

**Extracted notes (illustrative):**

| Note                                 | Category | Priority |
| ------------------------------------ | -------- | -------- |
| Reject expired authentication tokens | Bug      | High     |
| Add tests for token validation       | Task     | Medium   |
| Consider introducing rate limiting   | Idea     | Low      |

A single recording can produce zero, one, or multiple notes.

## Architecture

DevSnap follows a layered, event-driven architecture that separates
presentation, application workflows, background processing,
domain entities, and persistence.

```mermaid
flowchart TD
    Input[Global Hotkey] --> PC[Processing Controller]
    PC --> Audio[Audio Recorder]
    PC --> TW[Transcription Worker]
    TW --> PC
    PC --> CR[Capture Repository]
    PC --> EW[Extraction Worker]
    EW --> PC
    PC --> NR[Note Repository]
    PC --> NC[Note Controller]
    NC --> NR
    NC --> UI[User Interface]
    CR --> DB[(SQLite)]
    NR --> DB
```

### Project Structure

```text
src/devsnap/
├── audio/           # Microphone recording
├── controllers/     # Application workflows and state management
├── extraction/      # Structured AI note extraction
├── input/           # Global keyboard shortcut handling
├── repositories/    # Database access
├── storage/         # Database initialization and schema
├── transcription/   # Local speech-to-text processing
├── ui/              # PySide6 interface and presentation components
├── app.py           # Application initialization
├── entities.py      # Domain models
├── session_state.py # Active project state
└── wiring.py        # Signal and slot connections

tests/               # Automated tests
```

## Engineering Decisions

### Responsive Background Processing

Transcription and AI extraction execute in dedicated background
threads using Qt's worker-object pattern.

Qt signals and slots coordinate communication between workers,
controllers, and the user interface, while database operations
remain on the main thread.

### Structured AI Output

Note extraction uses Groq with JSON Schema structured outputs.
Pydantic validates the returned data before it is converted into
domain objects and persisted.

### Data Integrity

Notes extracted from a single recording are saved within one
database transaction. If an insertion fails, the transaction
is rolled back to prevent partially saved note collections.

Original transcripts are stored separately from extracted notes,
allowing the source material to survive extraction failures.

### Separation of Responsibilities

Controllers coordinate workflows, repositories encapsulate database
access, and UI components emit requests rather than directly
modifying application data.

Dependencies are supplied explicitly during application
initialization, making components independently testable.

## Data Model

```mermaid
erDiagram
    PROJECT ||--o{ CAPTURE : contains
    CAPTURE ||--o{ NOTE : produces

    PROJECT {
        int id PK
        string name
    }

    CAPTURE {
        int id PK
        int project_id FK
        string transcript
        datetime created_at
    }

    NOTE {
        int id PK
        int capture_id FK
        string content
        string category
        string priority
        bool is_done
        datetime created_at
    }
```

## Technology Stack

| Technology     | Purpose                       |
| -------------- | ----------------------------- |
| Python 3.13    | Application development       |
| PySide6        | Desktop UI and multithreading |
| faster-whisper | Local speech-to-text          |
| Groq           | Structured AI note extraction |
| Pydantic       | Data validation               |
| SQLite         | Relational persistence        |
| sounddevice    | Audio recording               |
| pynput         | Global keyboard input         |
| pytest         | Automated testing             |
| uv             | Dependency management         |

## Testing

The automated test suite covers:

- Repository operations and database integrity.
- Transaction rollback.
- Controller behavior and application state transitions.
- Project management.
- Note management and filtering.
- Structured extraction response validation.
- Background worker behavior.
- Integration between application components.

Run the tests with:

```bash
uv run pytest
```

## Getting Started

### Prerequisites

- Python 3.13 or later
- uv
- Groq API key
- Microphone

The application is developed and tested on Windows.  
Speech transcription currently supports English.

### Installation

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

### Run

```bash
uv run devsnap
```

The Whisper model is loaded on the first transcription and may
require an initial model download.

## Privacy

Audio transcription takes place locally. Only the resulting
transcript is sent to Groq for structured note extraction.

Projects, transcripts, and extracted notes are stored locally
in a SQLite database.

## Roadmap

- [x] Voice capture and local transcription
- [x] AI-powered note extraction
- [x] Project and note management
- [x] Note filtering and completion tracking
- [x] Desktop UI redesign
- [ ] Improved processing failure recovery
- [ ] Windows application packaging and distribution
