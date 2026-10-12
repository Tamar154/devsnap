from pydantic import BaseModel, ConfigDict, Field, field_validator

from devsnap.entities import NotePriority, NoteType


class ExtractedNote(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1)
    type: NoteType
    priority: NotePriority

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        content = value.strip()

        if not content:
            raise ValueError("Note content must not be blank")

        return content


class NotesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notes: list[ExtractedNote]
