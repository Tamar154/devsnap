from groq import APIError, Groq
from pydantic import ValidationError

from devsnap.extraction_models import ExtractedNote, NotesResponse
from devsnap.extraction_prompt import SYSTEM_PROMPT


class NoteExtractionError(Exception):
    pass


class NoteExtractor:
    def __init__(self, client: Groq) -> None:
        self._client = client

    def extract(self, transcript: str) -> list[ExtractedNote]:
        if not transcript.strip():
            raise ValueError("Transcript must not be blank")

        try:
            completion = self._client.chat.completions.create(
                model="openai/gpt-oss-20b",
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": transcript},
                ],
                response_format={
                    "type": "json_schema",
                    "json_schema": {
                        "name": "notes_response",
                        "strict": True,
                        "schema": NotesResponse.model_json_schema(),
                    },
                },
                temperature=0,
            )
        except APIError as error:
            raise NoteExtractionError("Could not extract notes using Groq.") from error

        if not completion.choices:
            raise NoteExtractionError("Groq returned no result.")

        choice = completion.choices[0]

        if choice.finish_reason != "stop":
            raise NoteExtractionError("Groq did not complete the extraction.")

        content = choice.message.content

        if not content or not content.strip():
            raise NoteExtractionError("Groq returned an empty response.")

        try:
            response = NotesResponse.model_validate_json(content)
        except ValidationError as error:
            raise NoteExtractionError(
                "Groq returned an invalid notes response."
            ) from error

        return response.notes
