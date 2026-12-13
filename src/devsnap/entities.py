from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


@dataclass(frozen=True)
class Project:
    id: int
    name: str


@dataclass(frozen=True)
class Capture:
    id: int
    project_id: int
    transcript: str
    created_at: datetime


class NoteCategory(StrEnum):
    BUG = "bug"
    EDGE_CASE = "edge_case"
    IDEA = "idea"
    TASK = "task"
    QUESTION = "question"


class NotePriority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass(frozen=True)
class Note:
    """
    Represents a persisted note, including its ID, timestamp and completion status.
    """

    id: int
    capture_id: int
    content: str
    category: NoteCategory
    priority: NotePriority
    is_done: bool
    created_at: datetime


@dataclass(frozen=True)
class NoteDraft:
    """
    Represents the data required to create a note
    """

    content: str
    category: NoteCategory
    priority: NotePriority
