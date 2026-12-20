from pydantic_settings import BaseSettings
from pydantic import ConfigDict
from typing import Literal

class Settings(BaseSettings):
    DB_URL: str
    MAX_UPLOAD_SIZE_MB: int = 10
    CLOUDFLARE_ACCOUNT_ID: str = ""
    CLOUDFLARE_API_TOKEN: str = ""
    EMBEDDING_MODEL: str = "@cf/baai/bge-base-en-v1.5"
    EMBEDDING_DIMENSION: int = 768
    EMBEDDING_BATCH_SIZE: int = 16
    MAX_RETRIES: int  = 3
    RETRYABLE_STATUS:set[int] = {429, 500, 502, 503, 504}
    QUERY_PREFIX: str  = "Represent this sentence for searching relevant passages: "
    LLM_MODEL: str = "@cf/meta/llama-3.1-8b-instruct"
    LLM_MAX_TOKENS: int = 512
    LLM_TEMPERATURE: float = 0.0
    MIN_RELEVANCE_SCORE:float = 0.45
    CHUNKING_STRATEGY: Literal["fixed", "recursive"] = "recursive"
    JOBS_BASE_URL:str = "https://jobviareferral.com"
    FRESHEROFFCAMPUS_BASE_URL: str = "https://www.fresheroffcampus.com"
    FRESHERSVOICE_BASE_URL: str = "https://www.freshersvoice.com"
    FINDMYJOBSS_BASE_URL: str = "https://findmyjobss.com"
    JOBS_CATEGORY_ID: int = 4
    JOBS_PER_PAGE: int = 20
    JOBS_MAX_PAGES: int = 10
    JOBS_PAGE_DELAY_SECONDS: float = 2.0
    JOBS_TIMEOUT_SECONDS: int = 20
    JOBS_MAX_TEXT_CHARS: int = 4000
    MAX_ALLOWED_MIN_EXPERIENCE: int = 1
    TARGET_CITIES: dict[str, list[str]] = {
        "chennai": ["chennai"],
        "bangalore": ["bangalore", "bengaluru"],
        "hyderabad": ["hyderabad", "secunderabad"],
    }
    GRADUATION_YEAR: int | None = None
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_CHAT_ID: str = ""
    TELEGRAM_API_BASE_URL: str = "https://api.telegram.org"
    
   
    
    model_config = ConfigDict(env_file=".env")  

settings = Settings()


