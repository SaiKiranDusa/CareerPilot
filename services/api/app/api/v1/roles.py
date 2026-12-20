from fastapi import APIRouter

from app.rag.retrieval import role_catalog
from app.schemas.roles import RoleSummary

router = APIRouter(prefix="/roles", tags=["roles"])


@router.get("", response_model=list[RoleSummary])
async def list_roles() -> list[dict[str, object]]:
    return role_catalog()
