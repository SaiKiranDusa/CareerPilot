import json
import unittest
from unittest.mock import AsyncMock, Mock, patch

import httpx

from app.core.config import Settings
from app.models.gateway import ModelGateway, ModelUnavailable


class GeminiGatewayTests(unittest.IsolatedAsyncioTestCase):
    async def test_gemini_retries_rate_limits_and_overload_only_once(self) -> None:
        for status in (429, 503):
            for streaming in (False, True):
                with self.subTest(status=status, streaming=streaming):
                    handler = Mock(side_effect=lambda request: httpx.Response(status, json={}))
                    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
                    gateway = ModelGateway(Settings(gemini_api_key="test-key"))
                    with (
                        patch("app.models.gateway.httpx.AsyncClient", return_value=client),
                        patch("app.models.gateway.asyncio.sleep", new_callable=AsyncMock) as wait,
                        self.assertRaisesRegex(ModelUnavailable, str(status)),
                    ):
                        await gateway.generate("gemini", "system", "question", Mock() if streaming else None)
                    self.assertEqual(handler.call_count, 2)
                    wait.assert_awaited_once()

    async def test_default_and_auto_prefer_gemini_steps(self) -> None:
        from app.schemas.chat import ChatTurnRequest

        self.assertEqual(ChatTurnRequest(message="test").model_preference, "gemini")
        gateway = ModelGateway(Settings(gemini_api_key="test-key"))
        data = {"steps": [
            {"type": "thought", "content": [{"type": "text", "text": "hidden"}]},
            {"type": "model_output", "content": [{"type": "text", "text": "answer"}]},
        ]}
        client = httpx.AsyncClient(transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json=data)
        ))
        with patch("app.models.gateway.httpx.AsyncClient", return_value=client):
            answer, _ = await gateway.generate("auto", "Be concise.", "Question")
        self.assertEqual(answer, "answer")

    async def test_stream_forwards_only_visible_deltas(self) -> None:
        gateway = ModelGateway(Settings(gemini_api_key="test-key"))
        events = [
            {"event_type": "step.start", "index": 0, "step": {"type": "thought"}},
            {"event_type": "step.delta", "index": 0, "delta": {"type": "text", "text": "hidden"}},
            {"event_type": "step.start", "index": 1, "step": {"type": "model_output"}},
            {"event_type": "step.delta", "index": 1, "delta": {"type": "text", "text": "AI"}},
            {"event_type": "step.delta", "index": 1, "delta": {"type": "text", "text": " works."}},
            {"event_type": "interaction.completed", "interaction": {"status": "completed"}},
        ]
        chunks = []
        response = httpx.Response(200, text="".join(f"data: {json.dumps(e)}\n\n" for e in events))
        answer = await gateway._read_gemini_stream(response, chunks.append)
        self.assertEqual(chunks, ["AI", " works."])
        self.assertEqual(answer, "".join(chunks))

    async def test_interrupted_stream_cannot_fall_back_after_first_delta(self) -> None:
        gateway = ModelGateway(Settings(gemini_api_key="test-key"))
        async def partial(system, user, on_text):
            on_text("partial")
            raise ModelUnavailable("interrupted")

        with patch.object(gateway, "_gemini", partial), patch.object(gateway, "_openai_compatible") as qwen:
            with self.assertRaises(ModelUnavailable):
                await gateway.generate("auto", "system", "question", on_text=Mock())
        qwen.assert_not_called()

    async def test_gemini_uses_interactions_api(self) -> None:
        response = httpx.Response(
            200,
            json={"outputs": [{"type": "text", "text": "AI works with patterns."}]},
        )
        client = AsyncMock()
        client.post.return_value = response

        class AsyncClientContext:
            def __init__(self, *_args, **_kwargs):
                self.client = client

            async def __aenter__(self):
                return self.client

            async def __aexit__(self, *_args):
                return False

        settings = Settings(gemini_api_key="test-key", gemini_model="gemini-helium")
        gateway = ModelGateway(settings)

        with patch("app.models.gateway.httpx.AsyncClient", AsyncClientContext):
            answer, model = await gateway._gemini("Be concise.", "Explain AI.")

        self.assertEqual(answer, "AI works with patterns.")
        self.assertEqual(model, "gemini-helium")
        request = client.post.await_args
        self.assertEqual(
            request.args[0],
            "https://generativelanguage.googleapis.com/v1beta/interactions",
        )
        self.assertEqual(request.kwargs["headers"]["x-goog-api-key"], "test-key")
        self.assertEqual(request.kwargs["json"]["model"], "gemini-helium")

    async def test_gemini_reports_http_error(self) -> None:
        response = httpx.Response(
            404,
            json={"error": {"message": "Model not found"}},
        )
        client = AsyncMock()
        client.post.return_value = response

        class AsyncClientContext:
            def __init__(self, *_args, **_kwargs):
                self.client = client

            async def __aenter__(self):
                return self.client

            async def __aexit__(self, *_args):
                return False

        gateway = ModelGateway(Settings(gemini_api_key="test-key"))

        with patch("app.models.gateway.httpx.AsyncClient", AsyncClientContext):
            with self.assertRaises(ModelUnavailable) as raised:
                await gateway._gemini("Be concise.", "Hello")

        self.assertIn("HTTP 404", str(raised.exception))

    async def test_qwen_disables_thinking_for_responsive_chat(self) -> None:
        response = httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "Use evidence to explain the role.",
                            "reasoning_content": "The user needs a concise explanation.",
                        }
                    }
                ]
            },
            request=httpx.Request(
                "POST",
                "http://localhost:30000/v1/chat/completions",
            ),
        )
        client = AsyncMock()
        client.post.return_value = response

        class AsyncClientContext:
            def __init__(self, *_args, **_kwargs):
                self.client = client

            async def __aenter__(self):
                return self.client

            async def __aexit__(self, *_args):
                return False

        gateway = ModelGateway(
            Settings(
                qwen_base_url="http://localhost:30000/v1",
                qwen_model="Qwen/Qwen3-1.7B",
            )
        )

        with patch("app.models.gateway.httpx.AsyncClient", AsyncClientContext):
            answer, model = await gateway._openai_compatible(
                "http://localhost:30000/v1",
                "",
                "Qwen/Qwen3-1.7B",
                "Be concise.",
                "Explain AI.",
                "qwen",
            )

        self.assertEqual(answer, "Use evidence to explain the role.")
        self.assertEqual(model, "Qwen/Qwen3-1.7B")
        request = client.post.await_args
        self.assertEqual(
            request.kwargs["json"]["chat_template_kwargs"],
            {"enable_thinking": False},
        )


if __name__ == "__main__":
    unittest.main()
