from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class Note(BaseModel):
    # Forbid extra fields to ensure that only the specified fields are present in the model
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1)
    type: Literal["bug", "edge_case", "idea", "task", "question"]
    priority: Literal["high", "medium", "low"]


class NotesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notes: list[Note]
