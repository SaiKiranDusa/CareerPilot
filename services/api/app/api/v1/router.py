from fastapi import APIRouter

from app.api.v1.chat import router as chat_router
from app.api.v1.roles import router as roles_router

router = APIRouter()
router.include_router(chat_router)
router.include_router(roles_router)
