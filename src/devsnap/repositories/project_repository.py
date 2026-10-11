import sqlite3

from devsnap.entities import Project


class ProjectNameAlreadyExistsError(Exception):
    pass


class ProjectRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection = connection

    def create(self, project_name: str) -> Project:
        project_name = project_name.strip()

        if not project_name:
            raise ValueError("Project name should not be empty")

        try:
            cursor = self._connection.execute(
                """
                INSERT INTO projects (name)
                VALUES (?)
                """,
                (project_name,),
            )
        except sqlite3.IntegrityError as error:
            self._connection.rollback()
            raise ProjectNameAlreadyExistsError(
                "A project with that name already exists"
            ) from error

        project_id = cursor.lastrowid

        if project_id is None:
            raise RuntimeError("Project was created without an ID")

        self._connection.commit()

        return Project(id=project_id, name=project_name)

    def get(self, project_id: int) -> Project | None:
        cursor = self._connection.execute(
            """
            SELECT id, name
            FROM projects
            WHERE id = ?
        """,
            (project_id,),
        )

        row = cursor.fetchone()

        if row is None:
            return None

        return Project(id=row["id"], name=row["name"])

    def list_all(self) -> list[Project]:

        cursor = self._connection.execute("""
            SELECT id, name
            FROM projects
            ORDER BY name
            """)

        rows = cursor.fetchall()

        return [Project(id=row["id"], name=row["name"]) for row in rows]

    def rename(self, project_id: int, new_name: str) -> Project | None:

        new_name = new_name.strip()

        if not new_name:
            raise ValueError("Project name should not be empty")

        try:
            cursor = self._connection.execute(
                """
                UPDATE projects
                SET name = ?
                WHERE id = ?
                """,
                (new_name, project_id),
            )
        except sqlite3.IntegrityError as error:
            self._connection.rollback()
            raise ProjectNameAlreadyExistsError(
                "A project with that name already exists"
            ) from error

        self._connection.commit()

        if cursor.rowcount == 0:
            return None

        return Project(id=project_id, name=new_name)

    def delete(self, project_id: int) -> bool:
        cursor = self._connection.execute(
            """
            DELETE FROM projects
            WHERE id = ?
            """,
            (project_id,),
        )

        self._connection.commit()

        if cursor.rowcount == 0:
            return False

        return True
