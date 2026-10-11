from dataclasses import dataclass
from datetime import datetime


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
