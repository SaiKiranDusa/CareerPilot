import json
import unittest
from uuid import uuid4
from unittest.mock import AsyncMock, patch

import httpx
import pymupdf
from langgraph.checkpoint.memory import InMemorySaver

from app.agents.graphs.learning.graph import build_graph
from app.db.repository import ChatRepository
from app.main import create_app
from app.models.gateway import ModelGateway
from app.rag.documents import MISSING, cited, reformulate
from app.rag.parser import InvalidDocument, parse
from app.rag.store import get_store


class ParserTests(unittest.TestCase):
    def test_pdf_page_and_text_line_numbers(self):
        with pymupdf.open() as pdf:
            pdf.new_page()
            pdf.new_page().insert_text((50, 50), "Alpha\nBeta")
            chunks = parse("notes.PDF", pdf.tobytes())
        self.assertEqual(len(chunks), 1)
        self.assertEqual((chunks[0].page, chunks[0].first, chunks[0].last), (2, 1, 2))
        chunks = parse("test.txt", b"\nAlpha\n\nBeta\fGamma")
        self.assertEqual([(c.page, c.first, c.last) for c in chunks], [(1, 2, 4), (2, 1, 1)])

    def test_empty_binary_and_mislabeled_files(self):
        for name, data in [
            ("a.txt", b" \n"), ("x.pdf", b"random"), ("a.txt", b"x\x00"),
            ("bad.docx", b"invalid"), ("bad.doc", b"text"), ("file.exe", b"test"),
        ]:
            with self.subTest(name=name), self.assertRaises(InvalidDocument):
                parse(name, data)

    def test_long_line_preserves_page_and_coordinates(self):
        chunks = parse("x.txt", b"a" * 2000 + b"\n\nEnd")
        self.assertEqual(len(chunks), 3)
        self.assertEqual(chunks[-1].first, 1)
        self.assertEqual(chunks[-1].last, 3)

    def test_missing_model_reference_resolved_only_for_exact_quotes(self):
        source = {"source_id": "file", "title": "notes.txt", "page": 2, "lines": [1, 4],
                  "section": "Page 2, lines 1–4", "excerpt": "Where\nThe code is ROCK-6548."}
        answer, refs = cited("The code is ROCK-6548.", [source])
        self.assertEqual(answer, "The code is ROCK-6548. [1]")
        self.assertEqual(refs[0]["section"], "Page 2, lines 4–4")
        self.assertNotIn("[1]", cited("The code is SOMETHING-ELSE.", [source])[0])

    def test_reference_validation_and_followup(self):
        sources = [{"source_id": "one"}, {"source_id": "two"}]
        answer, used = cited("Second [2] [23] and first [1]", sources)
        self.assertEqual(answer, "Second [1]  and first [2]")
        self.assertEqual(used, sources[::-1])
        self.assertEqual(cited("NOT_FOUND", sources), (MISSING, []))
        query = reformulate({"message": "When is it?", "history": [
            {"role": "user", "content": "Where is the workshop?"}
        ]})
        self.assertIn("workshop", query)


class AttachmentTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.thread = str(uuid4())
        self.other = str(uuid4())
        self.store = get_store()
        self.addCleanup(self.store.remove, self.thread)
        self.addCleanup(self.store.remove, self.other)
        self.repo = AsyncMock(spec=ChatRepository)
        self.repo.thread_exists.return_value = True
        self.repo.get_thread_title.return_value = "Example"
        self.repo.get_thread_messages.return_value = []
        self.repo.save_turn.return_value = "turn"
        self.gateway = AsyncMock(spec=ModelGateway)
        app = create_app()
        app.state.chat_repository = self.repo
        app.state.career_graph = build_graph(self.gateway, InMemorySaver())
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test/api/v1/chat/"
        )
        self.addAsyncCleanup(self.client.aclose)

    async def test_scoped_upload_qa_reopen_and_remove(self):
        upload = await self.client.post(self.thread + "/attachments", files=[
            ("files", ("one.txt", b"Page one\f\nThe job code is LUNA42.")),
            ("files", ("two.txt", b"Another file about sports.")),
        ])
        self.assertEqual(upload.status_code, 201, upload.text)
        files = upload.json()
        self.assertEqual(len(files), 2)
        self.assertFalse(self.store.attachments(self.other))
        self.assertFalse(self.store.evidence(self.other, [files[0]["id"]], None))
        self.store.remove(self.other, files[0]["id"])
        self.gateway.generate.return_value = ("LUNA42 [1]", "local")
        reply = await self.client.post(self.thread + "/user-message?stream=true", json={
            "message": "What is the job code in one.txt?", "model_preference": "gemini",
        })
        turn = json.loads(reply.text.splitlines()[-1])["done"]
        self.assertEqual(turn["intent"], "DOCUMENT_QA")
        self.assertEqual(turn["citations"][0]["section"], "Page 2, lines 2–2")
        args = self.gateway.generate.await_args.args
        self.assertEqual(args[0], "qwen")
        self.assertNotIn("sports", args[2])
        reopened = await self.client.get("threads/" + self.thread)
        locked = [{**file, "locked": True} for file in files]
        self.assertEqual(reopened.json()["attachments"], locked)
        self.assertEqual(turn["attachments"], locked)
        self.assertEqual(self.repo.save_turn.await_args.args[-1]["attachments"], locked)
        result = await self.client.delete(self.thread + "/attachments/" + files[0]["id"])
        self.assertEqual(result.status_code, 409)
        self.assertEqual(len(self.store.attachments(self.thread)), 2)
        new_files = self.store.upload(self.thread, [("new.txt", b"Draft")])
        draft = next(f for f in new_files if f["name"] == "new.txt")
        self.assertFalse(draft["locked"])
        result = await self.client.delete(self.thread + "/attachments/" + draft["id"])
        self.assertEqual(result.status_code, 204)
        self.assertEqual(self.store.attachments(self.thread), locked)
        await self.client.delete(self.thread)
        self.assertFalse(self.store.attachments(self.thread))

    async def test_failed_reply_keeps_submission_locked(self):
        files = self.store.upload(self.thread, [("intro.txt", b"Chapter one")])
        self.gateway.generate.side_effect = TimeoutError
        with self.assertLogs(level="ERROR"):
            reply = await self.client.post(self.thread + "/user-message", json={"message": "Explain"})
        self.assertEqual(reply.status_code, 503)
        self.assertTrue(self.repo.save_turn.await_args.args[-1]["attachments"][0]["locked"])
        result = await self.client.delete(self.thread + "/attachments/" + files[0]["id"])
        self.assertEqual(result.status_code, 409)

    async def test_summary_reads_all_sections_and_keeps_citations(self):
        text = "\f".join(f"Section {n}" for n in range(1, 9))
        self.store.upload(self.thread, [("notes.txt", text.encode())])
        self.gateway.generate.side_effect = [
            ("First [1] [2] [3] [4]", "qwen"), ("Last [5] [6] [7] [8]", "qwen"),
            ("Highlights [1] [3] [4] [6] [8]", "qwen"),
        ]
        with patch.object(self.store.documents, "query", side_effect=AssertionError):
            response = await self.client.post(
                self.thread + "/user-message", json={"message": "Summarize my documents"},
            )
        self.assertEqual(response.status_code, 200, response.text)
        calls = self.gateway.generate.await_args_list
        self.assertEqual(len(calls), 3)
        self.assertIn("Section 1", calls[0].args[2])
        self.assertIn("Section 8", calls[1].args[2])
        self.assertIn("Last", calls[2].args[2])
        metadata = self.repo.save_turn.await_args.args[-1]
        self.repo.get_thread_messages.return_value = [
            {"role": "assistant", "content": "Summary", "created_at": "now", "metadata": metadata}
        ]
        reopened = await self.client.get("threads/" + self.thread)
        saved = reopened.json()["messages"][0]["metadata"]["citations"]
        self.assertEqual(len(saved), 5)
        self.assertEqual(saved[-1]["section"], "Page 8, lines 1–1")

    async def test_qwen_history_extension_excludes_document_turns(self):
        self.repo.get_thread_messages.return_value = [
            {"role": "user", "content": f"Example {n}."} for n in range(16)
        ] + [{"role": "user", "content": "Attached file secret",
              "metadata": {"document_turn": True}}]
        self.gateway.generate.return_value = ("Good.", "qwen")
        reply = await self.client.post(self.thread + "/user-message", json={
            "message": "How are you?", "model_preference": "qwen",
        })
        self.assertEqual(reply.status_code, 200)
        call = self.gateway.generate.await_args
        self.assertIn("Example 3.", call.kwargs["earlier_history"])
        self.assertIn("Example 4.", call.args[2])
        self.assertNotIn("Example 3.", call.args[2])
        self.assertNotIn("Attached file secret", str(call))

    async def test_invalid_batch_does_not_leave_partial_upload(self):
        reply = await self.client.post(self.thread + "/attachments", files=[
            ("files", ("ok.txt", b"Valid")), ("files", ("bad.pdf", b"not pdf")),
        ])
        self.assertEqual(reply.status_code, 422)
        self.assertFalse(self.store.attachments(self.thread))
