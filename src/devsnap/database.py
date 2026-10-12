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
        # Create "projects" table
        self._connection.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY, 
                name TEXT NOT NULL COLLATE NOCASE UNIQUE
            )
        """)

        # Create "captures" table
        self._connection.execute("""
            CREATE TABLE IF NOT EXISTS captures (
                id INTEGER PRIMARY KEY,
                project_id INTEGER NOT NULL,
                transcript TEXT NOT NULL,
                created_at TEXT NOT NULL,
                extraction_status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (extraction_status IN ('pending', 'succeeded', 'failed')),
                FOREIGN KEY (project_id)
                    REFERENCES projects(id)
                    ON DELETE CASCADE
            )
        """)

        # Create "notes" table
        self._connection.execute("""
            CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY,
                capture_id INTEGER NOT NULL,
                content TEXT NOT NULL CHECK (length(trim(content)) > 0),
                type TEXT NOT NULL CHECK (
                    type IN ('bug', 'edge_case', 'idea', 'task', 'question')
                ),
                priority TEXT NOT NULL CHECK (
                    priority IN ('high', 'medium', 'low')
                ),
                status TEXT NOT NULL DEFAULT 'active' CHECK (
                    status IN ('active', 'completed')
                ),
                created_at TEXT NOT NULL,
                FOREIGN KEY (capture_id)
                    REFERENCES captures(id)
                    ON DELETE CASCADE
            )
        """)

        self._connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_captures_project_id
            ON captures(project_id)
        """)

        self._connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_notes_capture_id
            ON notes(capture_id)
        """)

        self._connection.commit()
