import sqlite3


class Database:
    def __init__(self, path: str) -> None:
        self._connection = sqlite3.connect(path)
        self._connection.execute("PRAGMA foreign_keys = ON")
        # For accessing with [] e.g., row["id"]
        self._connection.row_factory = sqlite3.Row
        self._initialize_schema()

    @property
    def connection(self) -> sqlite3.Connection:
        return self._connection

    def close(self) -> None:
        self._connection.close()

    def _initialize_schema(self) -> None:
        self._connection.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY, 
                name TEXT NOT NULL COLLATE NOCASE UNIQUE
            )
        """)

        self._connection.execute("""
            CREATE TABLE IF NOT EXISTS captures (
                id INTEGER PRIMARY KEY,
                project_id INTEGER NOT NULL,
                transcript TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (project_id)
                    REFERENCES projects(id)
                    ON DELETE CASCADE
                )
        """)

        self._connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_captures_project_id
            ON captures(project_id)
        """)

        self._connection.commit()
