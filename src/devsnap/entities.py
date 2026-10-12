from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


@dataclass(frozen=True)
class Project:
    id: int
    name: str


class ExtractionStatus(StrEnum):
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


@dataclass(frozen=True)
class Capture:
    id: int
    project_id: int
    transcript: str
    created_at: datetime
    extraction_status: ExtractionStatus = ExtractionStatus.PENDING


class NoteType(StrEnum):
    BUG = "bug"
    EDGE_CASE = "edge_case"
    IDEA = "idea"
    TASK = "task"
    QUESTION = "question"


class NotePriority(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class NoteStatus(StrEnum):
    ACTIVE = "active"
    COMPLETED = "completed"


@dataclass(frozen=True)
class Note:
    id: int
    capture_id: int
    content: str
    type: NoteType
    priority: NotePriority
    status: NoteStatus
    created_at: datetime
