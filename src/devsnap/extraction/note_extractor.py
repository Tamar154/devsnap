import json
from pydantic import BaseModel, Field, field_validator

from devsnap.entities import NoteCategory, NotePriority


class ExtractedNote(BaseModel):
    content: str
    category: NoteCategory
    priority: NotePriority

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Content should not be empty")

        return value


class ExtractionResponse(BaseModel):
    notes: list[ExtractedNote]


class NoteExtractor:
    def extract(self, transcript: str) -> list[ExtractedNote]:
        # TODO: Send transcript to the LLM
        # TODO: Receive its JSON response
        raise NotImplementedError

    def _parse_response(self, response: str) -> list[ExtractedNote]:
        data = json.loads(response)

        validated_response = ExtractionResponse.model_validate(data)

        return validated_response.notes
