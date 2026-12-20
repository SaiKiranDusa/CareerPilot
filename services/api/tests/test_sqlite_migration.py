import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from app.db.migrate_sqlite import read_legacy_records


class SQLiteMigrationTests(unittest.TestCase):
    def test_reads_legacy_chat_records_from_read_only_source(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            source = Path(temporary_directory) / "legacy.sqlite3"
            with closing(sqlite3.connect(source)) as connection:
                connection.executescript(
                    """
                    CREATE TABLE threads (
                        id TEXT PRIMARY KEY,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    CREATE TABLE messages (
                        id TEXT PRIMARY KEY,
                        thread_id TEXT NOT NULL,
                        role TEXT NOT NULL,
                        content TEXT NOT NULL,
                        metadata_json TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );
                    INSERT INTO threads VALUES ('thread-1', '2025-01-01T00:00:00+00:00',
                        '2025-01-01T00:00:00+00:00');
                    INSERT INTO messages VALUES ('message-1', 'thread-1', 'user', 'hello',
                        '{}', '2025-01-01T00:00:00+00:00');
                    """
                )

            threads, messages = read_legacy_records(source)

        self.assertEqual(threads[0][0], "thread-1")
        self.assertEqual(messages[0][3], "hello")
