import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from groq import APIError, Groq
from pydantic import ValidationError

from devsnap.entities import NotePriority, NoteType
from devsnap.extraction_models import NotesResponse
from devsnap.extraction_prompt import SYSTEM_PROMPT
from devsnap.note_extractor import NoteExtractionError, NoteExtractor


@pytest.fixture
def client() -> Mock:
    return Mock(spec=Groq)


@pytest.fixture
def extractor(client: Mock) -> NoteExtractor:
    return NoteExtractor(client)


def set_response(
    client: Mock,
    content: str | None,
    finish_reason: str = "stop",
) -> None:
    client.chat.completions.create.return_value = SimpleNamespace(
        choices=[
            SimpleNamespace(
                finish_reason=finish_reason,
                message=SimpleNamespace(content=content),
            )
        ]
    )


def test_extract_returns_validated_notes(
    client: Mock,
    extractor: NoteExtractor,
) -> None:
    set_response(
        client,
        json.dumps(
            {
                "notes": [
                    {
                        "content": "  Fix the login crash.  ",
                        "type": "bug",
                        "priority": "high",
                    },
                    {
                        "content": "Add a login test.",
                        "type": "task",
                        "priority": "medium",
                    },
                ]
            }
        ),
    )

    notes = extractor.extract("Login crashes. We should add a test.")

    assert len(notes) == 2
    assert notes[0].content == "Fix the login crash."
    assert notes[0].type is NoteType.BUG
    assert notes[0].priority is NotePriority.HIGH
    assert notes[1].content == "Add a login test."
    assert notes[1].type is NoteType.TASK
    assert notes[1].priority is NotePriority.MEDIUM


def test_extract_sends_transcript_and_response_schema(
    client: Mock,
    extractor: NoteExtractor,
) -> None:
    transcript = "  Check the login handler.\n"
    set_response(client, '{"notes": []}')

    extractor.extract(transcript)

    client.chat.completions.create.assert_called_once_with(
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


def test_empty_notes_list_is_successful(
    client: Mock,
    extractor: NoteExtractor,
) -> None:
    set_response(client, '{"notes": []}')

    assert extractor.extract("Nothing to note.") == []


@pytest.mark.parametrize("transcript", ["", "   ", "\n\t"])
def test_blank_transcript_does_not_call_groq(
    client: Mock,
    extractor: NoteExtractor,
    transcript: str,
) -> None:
    with pytest.raises(ValueError):
        extractor.extract(transcript)

    client.chat.completions.create.assert_not_called()


def test_api_error_is_translated(
    client: Mock,
    extractor: NoteExtractor,
) -> None:
    original_error = APIError(
        "Request failed",
        request=Mock(),
        body=None,
    )
    client.chat.completions.create.side_effect = original_error

    with pytest.raises(NoteExtractionError) as caught:
        extractor.extract("Check the login handler.")

    assert caught.value.__cause__ is original_error


def test_missing_choices_is_rejected(
    client: Mock,
    extractor: NoteExtractor,
) -> None:
    client.chat.completions.create.return_value = SimpleNamespace(choices=[])

    with pytest.raises(NoteExtractionError):
        extractor.extract("Check the login handler.")


@pytest.mark.parametrize("finish_reason", ["length", "tool_calls"])
def test_incomplete_response_is_rejected(
    client: Mock,
    extractor: NoteExtractor,
    finish_reason: str,
) -> None:
    set_response(client, '{"notes": []}', finish_reason=finish_reason)

    with pytest.raises(NoteExtractionError):
        extractor.extract("Check the login handler.")


@pytest.mark.parametrize("content", [None, "", "   "])
def test_empty_response_is_rejected(
    client: Mock,
    extractor: NoteExtractor,
    content: str | None,
) -> None:
    set_response(client, content)

    with pytest.raises(NoteExtractionError):
        extractor.extract("Check the login handler.")


@pytest.mark.parametrize(
    "content",
    [
        "not JSON",
        "{}",
        '{"notes": null}',
        '{"notes": [], "unexpected": true}',
        json.dumps(
            {
                "notes": [
                    {
                        "content": "Task",
                        "type": "unknown",
                        "priority": "medium",
                    }
                ]
            }
        ),
        json.dumps(
            {
                "notes": [
                    {
                        "content": "Task",
                        "type": "task",
                        "priority": "urgent",
                    }
                ]
            }
        ),
        json.dumps(
            {
                "notes": [
                    {
                        "content": "   ",
                        "type": "task",
                        "priority": "medium",
                    }
                ]
            }
        ),
        json.dumps(
            {
                "notes": [
                    {
                        "content": "Task",
                        "type": "task",
                        "priority": "medium",
                        "status": "completed",
                    }
                ]
            }
        ),
    ],
)
def test_invalid_response_is_translated(
    client: Mock,
    extractor: NoteExtractor,
    content: str,
) -> None:
    set_response(client, content)

    with pytest.raises(NoteExtractionError) as caught:
        extractor.extract("Check the login handler.")

    assert isinstance(caught.value.__cause__, ValidationError)
