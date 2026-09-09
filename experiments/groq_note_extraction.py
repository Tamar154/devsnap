import os
from dotenv import load_dotenv

from groq import Groq

from note_extraction_inputs import SYSTEM_PROMPT, TRANSCRIPT
from note import NotesResponse

load_dotenv()

api_key = os.environ.get("GROQ_API_KEY")

if api_key is None:
    raise RuntimeError("GROQ_API_KEY is not set.")

client = Groq(api_key=api_key)


chat_completion = client.chat.completions.create(
    model="openai/gpt-oss-20b",
    messages=[
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": TRANSCRIPT},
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

response = chat_completion.choices[0].message.content

if response is None:
    raise ValueError("The model returned an empty response.")

validated_response = NotesResponse.model_validate_json(response)

print(validated_response.model_dump_json(indent=2))
