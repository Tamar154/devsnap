import json
from unittest.mock import Mock

import httpx
import pytest
from groq import Groq, APIConnectionError
from pydantic import ValidationError

from devsnap.entities import NoteCategory, NotePriority
from devsnap.extraction.note_extractor import (
    EXTRACTION_PROMPT,
    ExtractedNote,
    ExtractionResponse,
    NoteExtractor,
    NoteExtractionError,
)
from devsnap.entities import NoteDraft


@pytest.fixture
def client() -> Mock:
    return Mock(spec=Groq)


@pytest.fixture
def extractor(client: Mock) -> NoteExtractor:
    return NoteExtractor(client)


def mock_response(client: Mock, content: str | None) -> None:
    response = Mock()
    choice = Mock()
    choice.message.content = content
    response.choices = [choice]

    client.chat.completions.create.return_value = response


def test_extract_returns_structured_notes(
    client: Mock,
    extractor: NoteExtractor,
) -> None:
    mock_response(
        client,
        json.dumps(
            {
                "notes": [
                    {
                        "content": "  Fix login  ",
                        "category": "bug",
                        "priority": "high",
                    },
                    {
                        "content": "Add dark mode",
                        "category": "idea",
                        "priority": "low",
                    },
                ]
            }
        ),
    )

    notes = extractor.extract("Fix login and consider dark mode.")

    assert len(notes) == 2

    assert isinstance(notes[0], NoteDraft)
    assert notes[0].content == "Fix login"
    assert notes[0].category is NoteCategory.BUG
    assert notes[0].priority is NotePriority.HIGH

    assert isinstance(notes[1], NoteDraft)
    assert notes[1].content == "Add dark mode"
    assert notes[1].category is NoteCategory.IDEA
    assert notes[1].priority is NotePriority.LOW


def test_extract_sends_correct_request(
    client: Mock,
    extractor: NoteExtractor,
) -> None:
    mock_response(client, '{"notes": []}')

    transcript = "Fix the login handler."

    extractor.extract(transcript)

    client.chat.completions.create.assert_called_once_with(
        model="openai/gpt-oss-20b",
        messages=[
            {"role": "system", "content": EXTRACTION_PROMPT},
            {"role": "user", "content": transcript},
        ],
        response_format={
            "type": "json_schema",
            "json_schema": {
                "name": "extraction_response",
                "strict": True,
                "schema": ExtractionResponse.model_json_schema(),
            },
        },
    )


def test_extract_returns_empty_list(
    client: Mock,
    extractor: NoteExtractor,
) -> None:
    mock_response(client, '{"notes": []}')

    assert extractor.extract("Good morning.") == []


@pytest.mark.parametrize("transcript", ["", "   ", "\n\t"])
def test_extract_rejects_blank_transcript(
    client: Mock,
    extractor: NoteExtractor,
    transcript: str,
) -> None:
    with pytest.raises(ValueError):
        extractor.extract(transcript)

    client.chat.completions.create.assert_not_called()


def test_extract_handles_api_error(
    client: Mock,
    extractor: NoteExtractor,
) -> None:
    api_error = APIConnectionError(
        request=httpx.Request(
            "POST",
            "https://api.groq.com/openai/v1/chat/completions",
        )
    )

    client.chat.completions.create.side_effect = api_error

    with pytest.raises(NoteExtractionError) as caught:
        extractor.extract("Fix login")

    assert caught.value.__cause__ is api_error


def test_extract_rejects_missing_choices(
    client: Mock,
    extractor: NoteExtractor,
) -> None:
    response = Mock()
    response.choices = []

    client.chat.completions.create.return_value = response

    with pytest.raises(NoteExtractionError):
        extractor.extract("Fix login")


@pytest.mark.parametrize("content", [None, "", "   "])
def test_extract_rejects_empty_response(
    client: Mock,
    extractor: NoteExtractor,
    content: str | None,
) -> None:
    mock_response(client, content)

    with pytest.raises(NoteExtractionError):
        extractor.extract("Fix login")


def test_extract_rejects_invalid_json(
    client: Mock,
    extractor: NoteExtractor,
) -> None:
    mock_response(client, "This is not valid JSON")

    with pytest.raises(NoteExtractionError) as caught:
        extractor.extract("Fix login")

    assert isinstance(caught.value.__cause__, json.JSONDecodeError)


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"notes": None},
        {"notes": "Fix login"},
        {
            "notes": [
                {
                    "content": "",
                    "category": "bug",
                    "priority": "high",
                }
            ]
        },
        {
            "notes": [
                {
                    "content": "   ",
                    "category": "bug",
                    "priority": "high",
                }
            ]
        },
        {
            "notes": [
                {
                    "content": 123,
                    "category": "bug",
                    "priority": "high",
                }
            ]
        },
        {
            "notes": [
                {
                    "content": "Fix login",
                    "category": "unknown",
                    "priority": "high",
                }
            ]
        },
        {
            "notes": [
                {
                    "content": "Fix login",
                    "category": "bug",
                    "priority": "unknown",
                }
            ]
        },
        {
            "notes": [
                {
                    "content": "Fix login",
                    "category": "bug",
                }
            ]
        },
        {
            "notes": [
                {
                    "content": "Fix login",
                    "category": "bug",
                    "priority": "high",
                    "confidence": 0.95,
                }
            ]
        },
        {
            "notes": [],
            "summary": "No notes found",
        },
    ],
)
def test_extract_rejects_invalid_response_structure(
    client: Mock,
    extractor: NoteExtractor,
    payload: dict,
) -> None:
    mock_response(client, json.dumps(payload))

    with pytest.raises(NoteExtractionError) as caught:
        extractor.extract("Fix login")

    assert isinstance(caught.value.__cause__, ValidationError)
