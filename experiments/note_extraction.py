"""
Given a transcript, can a local language model produce valid atomic notes with content, type, and priority?
"""

import time
from typing import Literal

from ollama import chat
from pydantic import BaseModel, ConfigDict, Field

NANOSECONDS_PER_SECOND = 1_000_000_000


class Note(BaseModel):
    # Forbid extra fields to ensure that only the specified fields are present in the model
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1)
    type: Literal["bug", "edge_case", "idea", "task", "question"]
    priority: Literal["high", "medium", "low"]


class NotesResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    notes: list[Note]


def format_duration(duration: int | None) -> str:
    if duration is None:
        return "N/A"
    return f"{duration / NANOSECONDS_PER_SECOND:.2f} seconds"


def extract_notes(model_name: str, system_prompt: str, transcript: str):
    start = time.perf_counter()

    response = chat(
        model=model_name,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": transcript},
        ],
        format=NotesResponse.model_json_schema(),
        think=False,
        options={"temperature": 0},
    )

    elapsed_time = time.perf_counter() - start

    return response, elapsed_time


def run_experiment(model_name: str, system_prompt: str, transcript: str) -> None:
    print()
    print("-" * 80)
    print(f"MODEL: {model_name}")
    print("-" * 80)

    print("\nTranscript:")
    print(transcript)
    print()

    response, elapsed_time = extract_notes(model_name, system_prompt, transcript)

    raw_response = response.message.content

    print("Raw response:")
    print(raw_response)

    if raw_response is None:
        raise ValueError("The model returned an empty response.")

    validated_response = NotesResponse.model_validate_json(raw_response)

    print(f"\nValidated {len(validated_response.notes)} notes.")
    print(f"Elapsed time: {elapsed_time:.2f} seconds")
    print(f"Model load time: " f"{format_duration(response.load_duration)}")
    print(
        f"Prompt processing time: " f"{format_duration(response.prompt_eval_duration)}"
    )
    print(f"Response generation time: " f"{format_duration(response.eval_duration)}")


MODEL_NAMES = ("qwen3:8b", "qwen3:4b", "qwen3:1.7b", "gemma3:4b")

SYSTEM_PROMPTS = (
    """
Convert a developer's transcript into distinct atomic notes.

Each note must:
- preserve one thought from the transcript
- be clear, concise, and self-contained
- not introduce information that the developer did not say

Priority rules:
- high: crashes, security risks, data loss, or work-blocking defects
- medium: important correctness work or planned development
- low: optional improvements or non-urgent questions
""",
    """
Convert the transcript into atomic notes.

Create one note for each distinct actionable or informational thought.

Types:
- bug: something that is broken, failing, incorrect, or crashes
- task: an action explicitly proposed or requested
- question: something explicitly uncertain or asked about, without a decision
- idea: a proposed improvement or possibility that is not an explicit task
- edge_case: a specific unusual condition or scenario that should be handled

Priority:
- high: security issue, data loss, crash, blocker, or severe correctness problem
- medium: normal correctness work, tests, planned development, or important maintenance
- low: optional improvements, exploratory ideas, or non-urgent questions

Rules:
- Do not invent facts.
- Do not infer technical details not stated in the transcript.
- Preserve the meaning of the transcript.
- Keep each note atomic: one distinct thought per note.
- Do not combine separate thoughts.
- Do not create a note merely because something is mentioned incidentally.
- A proposed action is a task, even if phrased casually.
- A question remains a question unless the transcript explicitly answers it.

""",
)

TRANSCRIPTS = (
    """
There seems to be a bug in the login handler because it crashes when the
token is missing. We should add a test for an expired token. I'm also
wondering whether refresh tokens should be stored in the database.
""",
    """
Login's kind of weird right now. If there's no token it just dies. We probably
 ought to get coverage around the expired case too. Not sure I love having
refresh tokens sitting in SQL though.
""",
)


for system_prompt in SYSTEM_PROMPTS:
    print("\nSYSTEM PROMPT:")
    print(system_prompt)
    for model_name in MODEL_NAMES:
        for transcript in TRANSCRIPTS:
            run_experiment(model_name, system_prompt, transcript)
