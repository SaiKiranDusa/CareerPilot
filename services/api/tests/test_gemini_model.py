"""Run directly to smoke-test Gemini without calling it during unit-test discovery."""
import asyncio

from app.core.config import get_settings
from app.models.gateway import ModelGateway


async def main() -> None:
    gateway = ModelGateway(get_settings())
    await gateway.generate(
        "gemini", "Be concise.", "Tell me about how to use AI.",
        on_text=lambda text: print(text, end="", flush=True),
    )
    print()


if __name__ == "__main__":
    asyncio.run(main())
