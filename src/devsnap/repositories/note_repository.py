import sqlite3
from datetime import datetime, timezone

from devsnap.entities import Note, NoteCategory, NotePriority
from devsnap.entities import NoteDraft


class NoteStorageError(Exception):
    pass


class NoteRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def create_many(self, capture_id: int, drafts: list[NoteDraft]) -> list[Note]:
        created_notes: list[Note] = []

        try:
            for note in drafts:
                created = self._insert_note(capture_id, note)
                created_notes.append(created)

            self._connection.commit()

        except (sqlite3.Error, RuntimeError, ValueError) as error:
            self._connection.rollback()
            raise NoteStorageError("Could not save notes.") from error

        return created_notes

    def list_notes(
        self,
        project_id: int,
        category: NoteCategory | None = None,
        priority: NotePriority | None = None,
        show_done: bool = False,
    ) -> list[Note]:
        # Construct the query bases on whether category and priority were given or not
        query = """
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
        """
        params: list[object] = [project_id]

        if category is not None:
            query += " AND notes.category = ?"
            params.append(category.value)

        if priority is not None:
            query += " AND notes.priority = ?"
            params.append(priority.value)

        if not show_done:
            query += " AND notes.is_done = 0"

        query += " ORDER BY notes.created_at DESC, notes.id DESC"

        # Query the DB
        cursor = self._connection.execute(query, params)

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

    def update(self, note_id: int, draft: NoteDraft) -> bool:
        try:
            self._validate_draft(draft)

            with self._connection:
                cursor = self._connection.execute(
                    """
                    UPDATE notes
                    SET content = ?,
                        category = ?,
                        priority = ?
                    WHERE id = ?
                    """,
                    (
                        draft.content,
                        draft.category.value,
                        draft.priority.value,
                        note_id,
                    ),
                )

        except (sqlite3.Error, ValueError) as error:
            raise NoteStorageError(
                f"Could not update note with id: {note_id}"
            ) from error

        return cursor.rowcount > 0

    def set_done(self, note_id: int, is_done: bool) -> bool:
        try:
            with self._connection:
                cursor = self._connection.execute(
                    """
                    UPDATE notes
                    SET is_done = ?
                    WHERE id = ?
                    """,
                    (
                        is_done,
                        note_id,
                    ),
                )
        except sqlite3.Error as error:
            raise NoteStorageError("Could not mark note's completion flag") from error

        return cursor.rowcount > 0

    def delete(self, note_id: int) -> bool:
        try:
            with self._connection:
                cursor = self._connection.execute(
                    """
                    DELETE FROM notes
                    WHERE id = ?
                    """,
                    (note_id,),
                )
        except sqlite3.Error as error:
            raise NoteStorageError("Could not delete note.") from error

        return cursor.rowcount > 0

    def get_category_counts(
        self, project_id: int, show_done: bool = False
    ) -> dict[NoteCategory, int]:
        query = """
        SELECT notes.category, COUNT(*) AS count
        FROM notes
        JOIN captures ON notes.capture_id = captures.id
        WHERE captures.project_id = ?
        """

        if not show_done:
            query += " AND notes.is_done = 0"

        query += " GROUP BY notes.category"

        cursor = self._connection.execute(
            query,
            (project_id,),
        )

        # Initialize with zero counts, because the query above
        # doesn't return categories that have zero notes
        category_counts: dict[NoteCategory, int] = {
            category: 0 for category in NoteCategory
        }

        for row in cursor.fetchall():
            category_counts[NoteCategory(row["category"])] = row["count"]

        return category_counts

    def get_priority_counts(
        self,
        project_id: int,
        category: NoteCategory | None = None,
        show_done: bool = False,
    ) -> dict[NotePriority, int]:
        query = """
        SELECT notes.priority, COUNT(*) AS count
        FROM notes
        JOIN captures ON notes.capture_id = captures.id
        WHERE captures.project_id = ?
        """

        params: list[object] = [project_id]

        if category is not None:
            query += " AND notes.category = ?"
            params.append(category.value)

        if not show_done:
            query += " AND notes.is_done = 0"

        query += " GROUP BY notes.priority"

        cursor = self._connection.execute(query, params)

        # Initialize with zero counts, because the query above
        # doesn't return categories that have zero notes
        priority_counts: dict[NotePriority, int] = {
            priority: 0 for priority in NotePriority
        }

        for row in cursor.fetchall():
            priority_counts[NotePriority(row["priority"])] = row["count"]

        return priority_counts

    def _insert_note(self, capture_id: int, note: NoteDraft) -> Note:

        self._validate_draft(note)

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

    def _validate_draft(self, draft: NoteDraft) -> None:
        if not draft.content.strip():
            raise ValueError("Content should not be empty")
