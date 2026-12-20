"""Recover pre-lock user attachment snapshots from matching LangGraph input checkpoints."""

import argparse
import asyncio
import sys
from collections import defaultdict

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg import AsyncConnection
from psycopg.types.json import Jsonb

from app.core.config import get_settings
from app.rag.store import get_store


async def backfill(apply: bool) -> None:
    recovered = skipped = 0
    async with await AsyncConnection.connect(get_settings().database_url, autocommit=True) as conn:
        cursor = await conn.execute(
            "SELECT id, thread_id, content FROM messages WHERE role = 'user' "
            "AND metadata_json @> '{\"document_turn\":true}' AND NOT metadata_json ? 'attachments' "
            "ORDER BY created_at DESC"
        )
        threads = defaultdict(list)
        for message_id, thread, content in await cursor.fetchall():
            threads[thread].append((message_id, content))
        saver = AsyncPostgresSaver(conn)
        for thread, messages in threads.items():
            snapshots = defaultdict(list)
            async for item in saver.alist({"configurable": {"thread_id": thread}}):
                state = item.checkpoint["channel_values"].get("__start__")
                if isinstance(state, dict) and state.get("documents"):
                    snapshots[state["message"]].append(state["documents"])
            for message_id, content in messages:
                matches = snapshots[content]
                if not matches or any(files != matches[0] for files in matches):
                    skipped += 1
                    continue
                files = [{"id": f["id"], "name": f["name"], "locked": True} for f in matches[0]]
                if apply:
                    get_store().submit(thread, only={f["id"] for f in files})
                    await conn.execute(
                        "UPDATE messages SET metadata_json = metadata_json || %s "
                        "WHERE id = %s AND NOT metadata_json ? 'attachments'",
                        (Jsonb({"attachments": files}), message_id),
                    )
                recovered += 1
    print(f"{'Restored' if apply else 'Matched'} {recovered} message(s), skipped {skipped}.")


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Update user snapshots and lock files")
    asyncio.run(backfill(parser.parse_args().apply))
