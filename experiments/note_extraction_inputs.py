TRANSCRIPT = """
There seems to be a bug in the login handler because it crashes when the
token is missing. We should add a test for an expired token. I'm also
wondering whether refresh tokens should be stored in the database.
"""

SYSTEM_PROMPT = """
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
"""
