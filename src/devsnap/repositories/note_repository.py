import sqlite3
from datetime import datetime, timezone

from devsnap.entities import Note, NoteCategory, NotePriority


class NoteStorageError(Exception):
    pass


class NoteRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def create(
        self,
        capture_id: int,
        content: str,
        category: NoteCategory,
        priority: NotePriority,
    ) -> Note:
        if not content.strip():
            raise ValueError("Content should not be empty")

        created_at = datetime.now(timezone.utc)

        try:
            cursor = self._connection.execute(
                """
                INSERT INTO notes (capture_id, content, category, priority, is_done, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    capture_id,
                    content,
                    category.value,
                    priority.value,
                    False,
                    created_at.isoformat(),
                ),
            )

            note_id = cursor.lastrowid

            if note_id is None:
                raise RuntimeError("Note was created without an ID")

            self._connection.commit()

        except sqlite3.Error as error:
            self._connection.rollback()
            raise NoteStorageError("Could not save the note.") from error
        except RuntimeError:
            self._connection.rollback()
            raise

        return Note(
            id=note_id,
            capture_id=capture_id,
            content=content,
            category=category,
            priority=priority,
            is_done=False,
            created_at=created_at,
        )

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
