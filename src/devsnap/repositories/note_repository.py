import sqlite3

from datetime import datetime, timezone

from devsnap.entities import Note, NoteStatus, NotePriority, NoteType
from devsnap.extraction_models import ExtractedNote


class NoteStorageError(Exception):
    pass


class NoteRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def create_many(
        self, capture_id: int, extracted_notes: list[ExtractedNote]
    ) -> list[Note]:
        if not extracted_notes:
            return []

        created_at = datetime.now(timezone.utc)
        notes: list[Note] = []

        try:
            for extracted_note in extracted_notes:
                cursor = self._connection.execute(
                    """
                    INSERT INTO notes (
                        capture_id, 
                        content, 
                        type, 
                        priority,
                        status, 
                        created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                """,
                    (
                        capture_id,
                        extracted_note.content,
                        extracted_note.type.value,
                        extracted_note.priority.value,
                        NoteStatus.ACTIVE.value,
                        created_at.isoformat(),
                    ),
                )

                note_id = cursor.lastrowid

                if note_id is None:
                    raise RuntimeError("Note was created without an ID")

                notes.append(
                    Note(
                        id=note_id,
                        capture_id=capture_id,
                        content=extracted_note.content,
                        type=extracted_note.type,
                        priority=extracted_note.priority,
                        status=NoteStatus.ACTIVE,
                        created_at=created_at,
                    )
                )

            self._connection.commit()

        except sqlite3.Error as error:
            self._connection.rollback()
            raise NoteStorageError("Could not save the notes.") from error

        except RuntimeError:
            self._connection.rollback()
            raise

        return notes

    def list_by_project(self, project_id: int) -> list[Note]:
        cursor = self._connection.execute(
            """
            SELECT
                notes.id,
                notes.capture_id,
                notes.content,
                notes.type,
                notes.priority,
                notes.status,
                notes.created_at
            FROM notes
            JOIN captures ON captures.id = notes.capture_id
            WHERE captures.project_id = ?
            ORDER BY notes.created_at DESC, notes.id DESC
            """,
            (project_id,),
        )

        return [
            Note(
                id=row["id"],
                capture_id=row["capture_id"],
                content=row["content"],
                type=NoteType(row["type"]),
                priority=NotePriority(row["priority"]),
                status=NoteStatus(row["status"]),
                created_at=datetime.fromisoformat(row["created_at"]),
            )
            for row in cursor.fetchall()
        ]
