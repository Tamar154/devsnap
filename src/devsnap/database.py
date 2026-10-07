import sqlite3


class Database:
    def __init__(self, path: str) -> None:
        self._connection = sqlite3.connect(path)
        self._connection.row_factory = (
            sqlite3.Row
        )  # For accessing with [] e.g., row["id"]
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
        self._connection.commit()
