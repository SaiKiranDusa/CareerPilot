import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


async def initialize_database(pool: AsyncConnectionPool) -> None:
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    async with pool.connection() as connection:
        for statement in (part.strip() for part in schema.split(";")):
            if statement:
                await connection.execute(statement)


class ChatRepository:
    def __init__(self, pool: AsyncConnectionPool):
        self._pool = pool

    async def create_thread(self, title: str = "New conversation") -> str:
        thread_id = str(uuid4())
        now = datetime.now(UTC)
        async with self._pool.connection() as connection:
            await connection.execute(
                "INSERT INTO threads (id, title, created_at, updated_at) VALUES (%s, %s, %s, %s)",
                (thread_id, title, now, now),
            )
        return thread_id

    async def thread_exists(self, thread_id: str) -> bool:
        async with self._pool.connection() as connection:
            cursor = await connection.execute(
                "SELECT 1 FROM threads WHERE id = %s",
                (thread_id,),
            )
            return await cursor.fetchone() is not None

    async def get_thread_title(self, thread_id: str) -> str:
        async with self._pool.connection() as connection:
            cursor = await connection.execute(
                "SELECT title FROM threads WHERE id = %s", (thread_id,)
            )
            row = await cursor.fetchone()
        if row is None:
            raise LookupError("Conversation not found")
        return row[0]

    async def set_thread_title(self, thread_id: str, title: str) -> None:
        async with self._pool.connection() as connection:
            cursor = await connection.execute(
                "UPDATE threads SET title = %s, updated_at = %s WHERE id = %s",
                (title, datetime.now(UTC), thread_id),
            )
            if cursor.rowcount == 0:
                raise LookupError("Conversation not found")

    async def list_threads(self) -> list[dict[str, str]]:
        async with self._pool.connection() as connection:
            async with connection.cursor(row_factory=dict_row) as cursor:
                await cursor.execute(
                    "SELECT id, title, updated_at FROM threads ORDER BY updated_at DESC"
                )
                rows = await cursor.fetchall()
        return [
            {"thread_id": row["id"], "title": row["title"], "updated_at": row["updated_at"].isoformat()}
            for row in rows
        ]

    async def delete_thread(self, thread_id: str) -> bool:
        async with self._pool.connection() as connection:
            async with connection.transaction():
                cursor = await connection.execute("DELETE FROM threads WHERE id = %s", (thread_id,))
                if not cursor.rowcount:
                    return False
                # Messages cascade. LangGraph keeps its own copy of the turn in checkpoints.
                await AsyncPostgresSaver(connection).adelete_thread(thread_id)
                return True

    async def save_turn(
        self,
        thread_id: str,
        user_message: str,
        answer: str,
        metadata: dict[str, object],
    ) -> str:
        attachments = metadata.get("attachments", [])
        user_metadata = {"document_turn": True, "attachments": attachments} if attachments else {}
        assistant_metadata = {k: v for k, v in metadata.items() if k != "attachments"}
        turn_id = str(uuid4())
        now = datetime.now(UTC)
        async with self._pool.connection() as connection:
            async with connection.transaction():
                await connection.execute(
                    "INSERT INTO messages (id, thread_id, role, content, metadata_json, created_at) "
                    "VALUES (%s, %s, 'user', %s, %s, %s)",
                    (str(uuid4()), thread_id, user_message, Jsonb(user_metadata), now),
                )
                await connection.execute(
                    "INSERT INTO messages (id, thread_id, role, content, metadata_json, created_at) "
                    "VALUES (%s, %s, 'assistant', %s, %s, %s)",
                    (turn_id, thread_id, answer, Jsonb(assistant_metadata), now),
                )
                await connection.execute(
                    "UPDATE threads SET updated_at = %s WHERE id = %s",
                    (now, thread_id),
                )
        return turn_id

    async def get_thread_messages(self, thread_id: str) -> list[dict[str, object]]:
        async with self._pool.connection() as connection:
            async with connection.cursor(row_factory=dict_row) as cursor:
                await cursor.execute(
                    "SELECT role, content, metadata_json, created_at "
                    "FROM messages WHERE thread_id = %s "
                    "ORDER BY created_at, CASE role WHEN 'user' THEN 0 ELSE 1 END, id",
                    (thread_id,),
                )
                rows = await cursor.fetchall()
        return [
            {
                "role": row["role"],
                "content": row["content"],
                "metadata": (
                    row["metadata_json"]
                    if isinstance(row["metadata_json"], dict)
                    else json.loads(row["metadata_json"])
                ),
                "created_at": row["created_at"].isoformat(),
            }
            for row in rows
        ]
