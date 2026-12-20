import asyncio
import json
from collections.abc import Callable

import httpx

from app.core.config import Settings
from app.models.qwen3_model import build_chat_template_kwargs, build_chat_template_messages


class ModelUnavailable(RuntimeError):
    pass


class GeminiRateLimited(ModelUnavailable):
    pass


class ModelGateway:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def generate(
        self, preference: str, system_prompt: str, user_prompt: str,
        on_text: Callable[[str], None] | None = None,
        *, max_tokens: int | None = None, earlier_history: str = "",
    ) -> tuple[str, str]:
        if preference == "gemini" or (preference == "auto" and self.settings.gemini_api_key):
            started = False

            def emit(text: str) -> None:
                nonlocal started
                started = True
                if on_text:
                    on_text(text)

            try:
                return await self._gemini(system_prompt, user_prompt, emit if on_text else None)
            except ModelUnavailable:
                if started or preference != "auto" or not self.settings.qwen_enabled:
                    raise
        if preference == "qwen" or self.settings.qwen_enabled:
            return await self._openai_compatible(
                self.settings.qwen_base_url,
                self.settings.qwen_api_key,
                self.settings.qwen_model,
                system_prompt,
                user_prompt,
                "qwen",
                min(max_tokens or self.settings.qwen_max_tokens, self.settings.qwen_max_tokens),
                on_text=on_text, earlier_history=earlier_history,
            )
        return self._local_evidence_response(user_prompt), "local-evidence-preview"

    @staticmethod
    def _gemini_text(data: dict) -> str:
        # Interactions can contain thought and tool steps alongside the final answer.
        parts = [
            part for step in data.get("steps", []) if step.get("type") == "model_output"
            for part in step.get("content", [])
        ] or data.get("outputs", []) or [
            part for candidate in data.get("candidates", [])
            for part in candidate.get("content", {}).get("parts", [])
        ]
        return "".join(
            part.get("text", "") for part in parts
            if part.get("type", "text") == "text" and not part.get("thought")
        )

    @staticmethod
    async def _read_gemini_stream(response: httpx.Response, on_text: Callable[[str], None]) -> str:
        output_steps = set()
        chunks = []
        async for line in response.aiter_lines():
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            event = json.loads(data)
            kind = event.get("event_type")
            index = event.get("index")
            if kind == "step.start" and event["step"]["type"] == "model_output":
                output_steps.add(index)
            elif kind == "step.delta" and index in output_steps:
                delta = event["delta"]
                if delta.get("type") == "text" and delta.get("text"):
                    chunks.append(delta["text"])
                    on_text(delta["text"])
            elif kind == "interaction.completed":
                if event.get("interaction", {}).get("status", "completed") != "completed":
                    raise ModelUnavailable("Gemini did not finish the reply. Please retry.")
                return "".join(chunks)
            elif kind in {"error", "interaction.failed", "interaction.cancelled"}:
                error = event.get("error") or event.get("interaction", {}).get("error") or {}
                if error.get("code") in (429, "429") or error.get("status") == "RESOURCE_EXHAUSTED":
                    raise GeminiRateLimited("Gemini rate limit (HTTP 429)")
                raise ModelUnavailable("Gemini could not complete this reply. Please retry.")
        raise ModelUnavailable("Gemini's connection closed before the reply was complete.")

    async def _gemini(
        self, system_prompt: str, user_prompt: str, on_text: Callable[[str], None] | None = None,
    ) -> tuple[str, str]:
        if not self.settings.gemini_api_key:
            raise ModelUnavailable("Gemini is not configured. Set GEMINI_API_KEY.")
        url = "https://generativelanguage.googleapis.com/v1beta/interactions"
        headers = {"Content-Type": "application/json", "x-goog-api-key": self.settings.gemini_api_key}
        payload = {
            "model": self.settings.gemini_model,
            "system_instruction": system_prompt,
            "input": user_prompt,
            "store": False,
            "stream": on_text is not None,
        }
        if self.settings.gemini_model == "gemini-helium":
            payload["generation_config"] = {"thinking_level": "low"}
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(115, connect=10)) as client:
                for attempt in range(2):
                    if on_text:
                        async with client.stream("POST", url, headers=headers, json=payload) as response:
                            if not attempt and await self._retry_gemini(response):
                                continue
                            self._check_gemini_status(response)
                            if "text/event-stream" in response.headers.get("content-type", ""):
                                answer = await self._read_gemini_stream(response, on_text)
                            else:
                                answer = self._gemini_text(json.loads(await response.aread()))
                    else:
                        response = await client.post(url, headers=headers, json=payload)
                        if not attempt and await self._retry_gemini(response):
                            continue
                        self._check_gemini_status(response)
                        answer = self._gemini_text(response.json())
                    break
            if not answer.strip():
                raise ModelUnavailable("Gemini returned no visible text. Please retry.")
            return answer, self.settings.gemini_model
        except httpx.TimeoutException as exc:
            raise ModelUnavailable("Gemini timed out. Please retry.") from exc
        except (httpx.HTTPError, KeyError, ValueError, TypeError, AttributeError) as exc:
            raise ModelUnavailable(f"Gemini response failed ({type(exc).__name__}). Please retry.") from exc

    @staticmethod
    async def _retry_gemini(response: httpx.Response) -> bool:
        if response.status_code in (502, 503, 504):
            await asyncio.sleep(1)
            return True
        if response.status_code != 429:
            return False
        # A single retry before streaming. Never replay a partial answer.
        await response.aread()
        delay = response.headers.get("Retry-After")
        try:
            if not delay:
                details = response.json().get("error", {}).get("details", [])
                delay = next((item["retryDelay"] for item in details if "retryDelay" in item), "")
            seconds = float(delay.rstrip("s") or "1")
        except (ValueError, TypeError, AttributeError):
            seconds = 1
        if 0 <= seconds <= 60:
            await asyncio.sleep(max(seconds, 1))
            return True
        return False

    @staticmethod
    def _check_gemini_status(response: httpx.Response) -> None:
        if response.status_code == 429:
            raise GeminiRateLimited("Gemini rate limit (HTTP 429)")
        if response.is_error:
            raise ModelUnavailable(f"Gemini is unavailable (HTTP {response.status_code}). Please retry.")

    async def _openai_compatible(
        self,
        base_url: str,
        api_key: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        label: str,
        max_tokens: int | None = None,
        on_text: Callable[[str], None] | None = None,
        earlier_history: str = "",
    ) -> tuple[str, str]:
        url = f"{base_url.rstrip('/')}/chat/completions"
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        payload = {
            "model": model,
            "messages": build_chat_template_messages(system_prompt, user_prompt),
            "temperature": 0.25,
            "enable_thinking": False,
            "chat_template_kwargs": build_chat_template_kwargs(enable_thinking=False),
        }
        if earlier_history:
            payload["earlier_history"] = earlier_history
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(600, connect=10)) as client:
                if on_text:
                    payload["stream"] = True
                    async with client.stream("POST", url, headers=headers, json=payload) as response:
                        response.raise_for_status()
                        if "text/event-stream" in response.headers.get("content-type", ""):
                            chunks = []
                            async for line in response.aiter_lines():
                                if not line.startswith("data:"):
                                    continue
                                data = line[5:].strip()
                                if data == "[DONE]":
                                    if not chunks:
                                        raise ModelUnavailable(f"{label} returned an empty answer.")
                                    return "".join(chunks), model
                                text = json.loads(data)["choices"][0]["delta"].get("content")
                                if text:
                                    chunks.append(text)
                                    on_text(text)
                            raise ModelUnavailable(f"{label} ended the reply early. Please retry.")
                        await response.aread()
                else:
                    response = await client.post(url, headers=headers, json=payload)
                    response.raise_for_status()
            message = response.json()["choices"][0]["message"]
            answer = message.get("content")
            if not answer:
                raise ModelUnavailable(f"{label} returned an empty answer.")
            return answer, model
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
            raise ModelUnavailable(
                f"{label} is unavailable: {exc.__class__.__name__}: {exc}"
            ) from exc

    @staticmethod
    def _local_evidence_response(user_prompt: str) -> str:
        excerpts = user_prompt.split("EVIDENCE:\n", maxsplit=1)
        if len(excerpts) == 1:
            return "I couldn't find matching role knowledge yet. Choose a role with a ready knowledge base or add a source."
        lines = [line for line in excerpts[1].splitlines() if line.strip()]
        usable = [line for line in lines if line.startswith("[")]
        if not usable:
            return "I couldn't find enough evidence in this role's knowledge base to answer confidently."
        return (
            "Here is a local evidence preview from the selected role knowledge base. "
            "Configure Gemini or Qwen for a generated explanation.\n\n"
            + "\n\n".join(usable[:3])
        )
