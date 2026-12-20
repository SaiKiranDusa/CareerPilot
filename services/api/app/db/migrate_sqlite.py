import argparse
import asyncio
import json
import sqlite3
from contextlib import closing
from pathlib import Path


def read_legacy_records(source: Path) -> tuple[list[tuple], list[tuple]]:
    if not source.is_file():
        raise FileNotFoundError(f"SQLite database not found: {source}")
    uri = f"{source.resolve().as_uri()}?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as connection:
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        if not {"threads", "messages"}.issubset(tables):
            raise ValueError(f"{source} does not contain the expected chat tables")
        threads = connection.execute(
            "SELECT id, created_at, updated_at FROM threads"
        ).fetchall()
        messages = connection.execute(
            "SELECT id, thread_id, role, content, metadata_json, created_at FROM messages"
        ).fetchall()
    return threads, messages


async def migrate(source: Path) -> None:
    from psycopg.types.json import Jsonb
    from psycopg_pool import AsyncConnectionPool

    from app.core.config import get_settings
    from app.db.repository import initialize_database

    threads, messages = read_legacy_records(source)
    settings = get_settings()
    pool = AsyncConnectionPool(
        conninfo=settings.database_url,
        min_size=1,
        max_size=settings.database_pool_max_size,
        open=False,
        kwargs={"autocommit": True, "prepare_threshold": 0},
    )
    await pool.open()
    try:
        await pool.wait()
        await initialize_database(pool)
        async with pool.connection() as connection:
            async with connection.transaction():
                for thread_id, created_at, updated_at in threads:
                    await connection.execute(
                        "INSERT INTO threads (id, created_at, updated_at) VALUES (%s, %s, %s) "
                        "ON CONFLICT (id) DO NOTHING",
                        (thread_id, created_at, updated_at),
                    )
                for message in messages:
                    message_id, thread_id, role, content, metadata_json, created_at = message
                    await connection.execute(
                        "INSERT INTO messages "
                        "(id, thread_id, role, content, metadata_json, created_at) "
                        "VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (id) DO NOTHING",
                        (
                            message_id,
                            thread_id,
                            role,
                            content,
                            Jsonb(json.loads(metadata_json)),
                            created_at,
                        ),
                    )
    finally:
        await pool.close()
    print(f"Migrated or preserved {len(threads)} threads and {len(messages)} messages.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Copy legacy SQLite chats into PostgreSQL.")
    parser.add_argument("--source", type=Path, required=True, help="Path to the legacy SQLite database.")
    arguments = parser.parse_args()
    asyncio.run(migrate(arguments.source))


if __name__ == "__main__":
    main()
