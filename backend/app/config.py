"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Typed application settings for the Talent Market Scout backend."""

    model_config = SettingsConfigDict(
        env_file=(str(BASE_DIR / ".env"), str(BASE_DIR.parent / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM settings
    llm_provider: str = Field(default="groq", description="LLM provider: groq | gemini | openai")
    groq_api_key: str = Field(default="")
    groq_model: str = Field(default="openai/gpt-oss-120b")
    groq_fallback_model: str = Field(default="openai/gpt-oss-20b")

    gemini_api_key: str = Field(default="")
    gemini_model: str = Field(default="gemini-2.5-flash")

    openai_api_key: str = Field(default="")
    openai_model: str = Field(default="gpt-4o-mini")

    # Adzuna API settings
    adzuna_app_id: str = Field(default="")
    adzuna_app_key: str = Field(default="")
    adzuna_base_url: str = Field(default="https://api.adzuna.com/v1/api/jobs")

    # Agent execution & analysis settings
    analysis_batch_size: int = Field(default=40, ge=5, le=200)
    min_postings_threshold: int = Field(default=8, ge=1, le=50)
    max_search_retries: int = Field(default=2, ge=0, le=2)
    default_results_per_page: int = Field(default=50, ge=10, le=50)
    http_timeout_seconds: float = Field(default=15.0)
    http_max_retries: int = Field(default=3)

    # Confidence thresholds (transparent & documented)
    confidence_high_min_postings: int = Field(default=25)
    confidence_medium_min_postings: int = Field(default=8)
    confidence_high_min_salary_records: int = Field(default=5)

    # Storage & runtime
    sqlite_db_path: str = Field(default=str(BASE_DIR / "data" / "scout_history.db"))
    demo_mode: bool = Field(default=False)
    cors_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def has_adzuna_credentials(self) -> bool:
        """Check whether real Adzuna credentials are configured."""
        return bool(
            self.adzuna_app_id
            and self.adzuna_app_key
            and "your_" not in self.adzuna_app_id.lower()
            and "your_" not in self.adzuna_app_key.lower()
        )

    @property
    def has_llm_credentials(self) -> bool:
        """Check whether the selected LLM provider has an API key configured."""
        provider = self.llm_provider.lower()
        if provider == "groq":
            return bool(self.groq_api_key and "your_" not in self.groq_api_key.lower())
        if provider == "gemini":
            return bool(self.gemini_api_key and "your_" not in self.gemini_api_key.lower())
        if provider == "openai":
            return bool(self.openai_api_key and "your_" not in self.openai_api_key.lower())
        return False


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
