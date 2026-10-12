import sqlite3
from datetime import datetime, timezone

from devsnap.entities import Capture, ExtractionStatus


class CaptureStorageError(Exception):
    pass


class CaptureRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def create(self, project_id: int, transcript: str) -> Capture:
        if not transcript.strip():
            raise ValueError("Transcript should not be empty")

        created_at = datetime.now(timezone.utc)

        try:
            cursor = self._connection.execute(
                """
                INSERT INTO captures (project_id, transcript, created_at)
                VALUES (?, ?, ?)
            """,
                (project_id, transcript, created_at.isoformat()),
            )

            capture_id = cursor.lastrowid

            if capture_id is None:
                raise RuntimeError("Capture was created without an ID")

            self._connection.commit()
        except sqlite3.Error as error:
            self._connection.rollback()
            raise CaptureStorageError("Could not save the transcript.") from error
        except RuntimeError:
            self._connection.rollback()
            raise

        return Capture(
            id=capture_id,
            project_id=project_id,
            transcript=transcript,
            created_at=created_at,
        )

    def list_by_project(self, project_id: int) -> list[Capture]:
        cursor = self._connection.execute(
            """
            SELECT id, project_id, transcript, created_at, extraction_status
            FROM captures
            WHERE project_id = ?
            ORDER BY created_at DESC, id DESC
        """,
            (project_id,),
        )

        rows = cursor.fetchall()

        return [
            Capture(
                id=row["id"],
                project_id=row["project_id"],
                transcript=row["transcript"],
                created_at=datetime.fromisoformat(row["created_at"]),
                extraction_status=ExtractionStatus(row["extraction_status"]),
            )
            for row in rows
        ]

    def mark_extraction_failed(self, capture_id: int) -> None:
        try:
            cursor = self._connection.execute(
                """
                UPDATE captures
                SET extraction_status = ?
                WHERE id = ?
                AND extraction_status IN (?, ?)
                """,
                (
                    ExtractionStatus.FAILED.value,
                    capture_id,
                    ExtractionStatus.PENDING.value,
                    ExtractionStatus.FAILED.value,
                ),
            )

            if cursor.rowcount == 0:
                raise CaptureStorageError(
                    "The capture does not exist or has already been processed."
                )

            self._connection.commit()

        except sqlite3.Error as error:
            self._connection.rollback()
            raise CaptureStorageError(
                "Could not update the capture's extraction status."
            ) from error

        except CaptureStorageError:
            self._connection.rollback()
            raise
