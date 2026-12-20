import unittest

from app.agents.graphs.learning.nodes import build_nodes
from app.schemas.chat import ThreadMessage


class FakeModelGateway:
    def __init__(self) -> None:
        self.last_request: tuple[str, str, str] | None = None

    async def generate(
        self,
        preference: str,
        system_prompt: str,
        user_prompt: str,
        on_text=None,
    ) -> tuple[str, str]:
        self.last_request = (preference, system_prompt, user_prompt)
        return "Grounded answer [1]", "test-model"


class LearningGraphTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.gateway = FakeModelGateway()
        self.classify, self.retrieve_context, self.respond = build_nodes(self.gateway)

    async def test_learning_turn_returns_corpus_citations(self) -> None:
        state = {
            "message": "Explain vector databases",
            "role_id": "ai_engineer",
            "model_preference": "auto",
        }
        classified = await self.classify(state)
        retrieved = await self.retrieve_context({**state, **classified})
        result = await self.respond({**state, **classified, **retrieved})

        self.assertEqual(classified["intent"], "LEARN")
        self.assertEqual(result["model_used"], "test-model")
        self.assertTrue(result["citations"])
        last_request = self.gateway.last_request
        self.assertIsNotNone(last_request)
        assert last_request is not None
        self.assertIn("EVIDENCE:\n[1]", last_request[2])

    async def test_only_three_ranked_sources_for_new_and_reopened_turns(self) -> None:
        passages = [
            {"source_id": str(i), "title": "Title", "section": "Test", "content": f"Passage {i}"}
            for i in range(5)
        ]
        result = await self.respond({"message": "Explain", "intent": "LEARN", "passages": passages})
        self.assertEqual([c["source_id"] for c in result["citations"]], ["0", "1", "2"])
        self.assertNotIn("[4]", self.gateway.last_request[2])
        saved = ThreadMessage(role="assistant", content="Hello", created_at="2026-01-01",
                              metadata={"citations": passages})
        self.assertEqual(saved.metadata["citations"], passages[:3])
        self.assertEqual(len(passages), 5)

    async def test_planned_job_workflow_does_not_call_model(self) -> None:
        state = {
            "message": "Find a job opening",
            "role_id": "ai_engineer",
            "model_preference": "auto",
        }
        classified = await self.classify(state)
        retrieved = await self.retrieve_context({**state, **classified})
        result = await self.respond({**state, **classified, **retrieved})

        self.assertEqual(classified["intent"], "JOB_SEARCH")
        self.assertEqual(result["model_used"], "workflow-router")
        self.assertIn("planned", result["answer"])
