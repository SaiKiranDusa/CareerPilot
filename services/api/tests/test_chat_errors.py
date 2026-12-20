import json
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from langgraph.checkpoint.memory import InMemorySaver

from app.agents.graphs.learning.graph import build_graph
from app.core.config import Settings
from app.db.repository import ChatRepository
from app.main import create_app
from app.models.gateway import ModelGateway
from app.services.chat import GENERIC_ERROR, RATE_LIMIT_ERROR


class ChatFailureTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        settings = Settings(gemini_api_key="test-key")
        app = create_app(settings)
        self.repo = AsyncMock(spec=ChatRepository)
        self.repo.thread_exists.return_value = True
        self.repo.get_thread_title.return_value = "Example"
        self.repo.get_thread_messages.return_value = []
        self.gateway = ModelGateway(settings)
        app.state.chat_repository = self.repo
        app.state.career_graph = build_graph(self.gateway, InMemorySaver())
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test/api/v1/chat/"
        )
        self.addAsyncCleanup(self.client.aclose)

    async def test_rate_limit_saved_once_after_retry_and_excluded_from_context(self):
        provider = httpx.AsyncClient(transport=httpx.MockTransport(
            lambda request: httpx.Response(429, json={"error": {"code": 429}})
        ))
        with (
            patch("app.models.gateway.httpx.AsyncClient", return_value=provider),
            patch("app.models.gateway.asyncio.sleep", new_callable=AsyncMock),
        ):
            response = await self.client.post("one/user-message?stream=true", json={"message": "Explain AI"})
        self.assertEqual(response.json(), {"error": RATE_LIMIT_ERROR, "saved": True})
        self.repo.save_turn.assert_awaited_once()
        thread, question, answer, metadata = self.repo.save_turn.await_args.args
        self.assertEqual((thread, question, answer), ("one", "Explain AI", RATE_LIMIT_ERROR))
        self.assertTrue(metadata["failed"])
        self.assertEqual(metadata["citations"], [])
        self.repo.get_thread_messages.return_value = [
            {"role": "user", "content": question, "created_at": "now"},
            {"role": "assistant", "content": answer, "created_at": "now", "metadata": metadata},
        ]
        reopened = await self.client.get("threads/one")
        self.assertEqual([m["content"] for m in reopened.json()["messages"]], [question, answer])
        self.repo.save_turn.return_value = "turn-2"
        with patch.object(self.gateway, "generate", return_value=("OK", "gemini")) as generate:
            reply = await self.client.post("one/user-message", json={"message": "Try again"})
        self.assertEqual(reply.json()["answer"], "OK")
        self.assertIn(question, generate.await_args.args[2])
        self.assertNotIn(RATE_LIMIT_ERROR, generate.await_args.args[2])

    async def test_internal_error_after_partial_reply_saves_only_safe_message(self):
        async def interrupted(*args, on_text):
            on_text("unfinished")
            raise RuntimeError("private error detail")

        with patch.object(self.gateway, "generate", interrupted), self.assertLogs(level="ERROR"):
            response = await self.client.post("two/user-message?stream=true", json={"message": "Hello"})
        self.assertEqual([json.loads(line) for line in response.text.splitlines()], [
            {"delta": "unfinished"}, {"error": GENERIC_ERROR, "saved": True},
        ])
        self.repo.save_turn.assert_awaited_once()
        self.assertEqual(self.repo.save_turn.await_args.args[:3], ("two", "Hello", GENERIC_ERROR))

    async def test_nonstream_failure_is_saved_before_http_error(self):
        with patch.object(self.gateway, "generate", side_effect=TimeoutError), self.assertLogs(level="ERROR"):
            response = await self.client.post("three/user-message", json={"message": "Hello"})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"], GENERIC_ERROR)
        self.repo.save_turn.assert_awaited_once()
        self.assertEqual(self.repo.save_turn.await_args.args[:3], ("three", "Hello", GENERIC_ERROR))
