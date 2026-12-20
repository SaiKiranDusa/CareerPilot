from fastapi import APIRouter, HTTPException, Request
from psycopg import Error as PsycopgError

router = APIRouter(tags=["health"])


@router.get("/health/live")
async def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/ready")
async def ready(request: Request) -> dict[str, str]:
    pool = getattr(request.app.state, "database_pool", None)
    if pool is None:
        raise HTTPException(status_code=503, detail="Database is not initialized")
    try:
        async with pool.connection() as connection:
            await connection.execute("SELECT 1")
    except PsycopgError as exc:
        raise HTTPException(status_code=503, detail="Database is unavailable") from exc
    return {"status": "ready"}
