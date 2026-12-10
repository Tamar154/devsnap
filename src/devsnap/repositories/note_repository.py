import sqlite3
from datetime import datetime, timezone

from devsnap.entities import Note, NoteCategory, NotePriority
from devsnap.extraction.note_extractor import ExtractedNote


class NoteStorageError(Exception):
    pass


class NoteRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def create_many(
        self, capture_id: int, extracted_notes: list[ExtractedNote]
    ) -> list[Note]:
        created_notes: list[Note] = []

        try:
            for note in extracted_notes:
                created = self._insert_note(capture_id, note)
                created_notes.append(created)

            self._connection.commit()

        except (sqlite3.Error, RuntimeError, ValueError) as error:
            self._connection.rollback()
            raise NoteStorageError("Could not save notes.") from error

        return created_notes

    def list_by_project(self, project_id: int) -> list[Note]:
        cursor = self._connection.execute(
            """
            SELECT
                notes.id,
                notes.capture_id,
                notes.content,
                notes.category,
                notes.priority,
                notes.is_done,
                notes.created_at
            FROM notes
            JOIN captures ON notes.capture_id = captures.id
            WHERE captures.project_id = ?
            ORDER BY notes.created_at DESC, notes.id DESC
            """,
            (project_id,),
        )

        rows = cursor.fetchall()

        return [
            Note(
                id=row["id"],
                capture_id=row["capture_id"],
                content=row["content"],
                category=NoteCategory(row["category"]),
                priority=NotePriority(row["priority"]),
                is_done=bool(row["is_done"]),
                created_at=datetime.fromisoformat(row["created_at"]),
            )
            for row in rows
        ]

    def _insert_note(self, capture_id: int, note: ExtractedNote) -> Note:

        if not note.content.strip():
            raise ValueError("Content should not be empty")

        created_at = datetime.now(timezone.utc)

        cursor = self._connection.execute(
            """
            INSERT INTO notes (capture_id, content, category, priority, is_done, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                capture_id,
                note.content,
                note.category.value,
                note.priority.value,
                False,
                created_at.isoformat(),
            ),
        )

        note_id = cursor.lastrowid

        if note_id is None:
            raise RuntimeError("Note was created without an ID")

        return Note(
            id=note_id,
            capture_id=capture_id,
            content=note.content,
            category=note.category,
            priority=note.priority,
            is_done=False,
            created_at=created_at,
        )
