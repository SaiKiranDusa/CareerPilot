import asyncio
import sys
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg_pool import AsyncConnectionPool

from app.agents.graphs.learning.graph import build_graph
from app.api.v1.health import router as health_router
from app.api.v1.router import router as api_router
from app.core.config import Settings, get_settings
from app.db.repository import ChatRepository, initialize_database
from app.models.gateway import ModelGateway


if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


def create_app(settings: Settings | None = None) -> FastAPI:
    app_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncGenerator[None, None]:
        pool = AsyncConnectionPool(
            conninfo=app_settings.database_url,
            min_size=1,
            max_size=app_settings.database_pool_max_size,
            open=False,
            kwargs={"autocommit": True, "prepare_threshold": 0},
        )
        await pool.open()
        try:
            await pool.wait()
            checkpointer = AsyncPostgresSaver(pool)
            await checkpointer.setup()
            await initialize_database(pool)
            application.state.database_pool = pool
            application.state.chat_repository = ChatRepository(pool)
            application.state.career_graph = build_graph(ModelGateway(app_settings), checkpointer)
            yield
        finally:
            await pool.close()

    application = FastAPI(
        title=app_settings.app_name,
        version="0.2.0",
        lifespan=lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=[app_settings.web_origin],
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type"],
    )
    application.include_router(health_router)
    application.include_router(api_router, prefix="/api/v1")
    return application


app = create_app()
