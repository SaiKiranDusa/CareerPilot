from fastapi import Request
from psycopg_pool import AsyncConnectionPool

from app.db.repository import ChatRepository


def get_database_pool(request: Request) -> AsyncConnectionPool:
    return request.app.state.database_pool


def get_chat_repository(request: Request) -> ChatRepository:
    return request.app.state.chat_repository


def get_career_graph(request: Request):
    return request.app.state.career_graph
