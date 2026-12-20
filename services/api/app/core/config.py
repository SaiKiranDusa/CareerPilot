from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "CareerPilot API"
    app_env: str = "development"
    database_url: str = "postgresql://careerpilot:careerpilot@localhost:5432/careerpilot"
    database_pool_max_size: int = Field(default=10, ge=1, le=50)
    knowledge_root: Path = Path("./knowledge")
    chroma_path: Path = Path(".chroma")
    web_origin: str = "http://localhost:3000"
    default_model_preference: str = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-helium"
    qwen_enabled: bool = True
    qwen_base_url: str = "http://localhost:30000/v1"
    qwen_model: str = "Qwen/Qwen3-1.7B"
    qwen_max_tokens: int = Field(default=1024, ge=32, le=2048)
    qwen_api_key: str = ""
    groq_api_key: str = ""
    groq_model: str = ""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
