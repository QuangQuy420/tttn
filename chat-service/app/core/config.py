"""Application configuration — pydantic-settings, loaded once from the environment
(mirrors `.env.example`)."""
from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    PORT: int = 8000
    DATABASE_URL: str
    # `X-Internal-Key` shared with api-gateway; every route except /health needs it.
    INTERNAL_API_KEY: str

    # Empty = the chat answers 503 CHAT_NOT_CONFIGURED; the service still starts.
    # SecretStr keeps the key out of logs and reprs.
    GEMINI_API_KEY: SecretStr = SecretStr("")
    GEMINI_BASE_URL: str = "https://generativelanguage.googleapis.com/v1beta"
    GEMINI_MODEL: str = "gemini-3.1-flash-lite"
    GEMINI_TIMEOUT_SECONDS: float = 15.0
    GEMINI_MAX_OUTPUT_TOKENS: int = 600

    PRODUCT_SERVICE_URL: str = "http://product-service:3002"
    PRODUCT_SERVICE_TIMEOUT_SECONDS: float = 5.0
    CATALOG_TTL_SECONDS: float = 60.0

    # Gemini calls for one question (tool rounds + the final answer).
    CHAT_MAX_GEMINI_CALLS: int = 4
    # Whole answer; must stay below the gateway's 30 s chat timeout.
    CHAT_ANSWER_TIMEOUT_SECONDS: float = 25.0
    # Earlier messages of the conversation sent along with a question.
    CHAT_HISTORY_MESSAGES: int = 6
    CHAT_DAILY_LIMIT_PER_USER: int = 50
    # Chat text is erased after this many days (the counts stay for the statistics), glasses
    # preferences after as many days without a new one.
    CHAT_RETENTION_DAYS: int = 14

    PRICE_INPUT_USD_PER_1M: float = 0.25
    PRICE_OUTPUT_USD_PER_1M: float = 1.50


@lru_cache
def get_settings() -> Settings:
    return Settings()
