from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BACKEND_DIR / ".env"


class Settings(BaseSettings):
    """Process-level config, read from env vars (HELIX_*) or backend/.env."""

    model_config = SettingsConfigDict(env_prefix="HELIX_", env_file=ENV_FILE, extra="ignore")

    app_name: str = "Helix"
    version: str = "0.1.0"
    data_dir: Path = BACKEND_DIR / "data"
    web_dist: Path = BACKEND_DIR.parent / "dist"
    cors_origins: list[str] = ["http://127.0.0.1:5173", "http://localhost:5173"]
    # Daily token ceiling (PLAN B17.1): true stops every call to a quota provider at `daily_quota_tokens` per UTC
    # day (OpenAI's complimentary 2.5M); false (a billed project) records usage but never stops.
    daily_quota: bool = True
    daily_quota_tokens: int = Field(default=2_400_000, ge=100_000)

    @field_validator("daily_quota", mode="before")
    @classmethod
    def _true_or_false(cls, v: object) -> object:
        if isinstance(v, bool):
            return v
        if isinstance(v, str) and v.strip().lower() in ("true", "false"):
            return v.strip().lower() == "true"
        raise ValueError("HELIX_DAILY_QUOTA must be true or false")


class ProviderKeys(BaseSettings):
    """Third-party API keys, using each provider's conventional variable name. Never sent to the client."""

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    openai_api_key: str = ""
    anthropic_api_key: str = ""
    gemini_api_key: str = ""
    ncbi_api_key: str = ""
    ollama_api_key: str = ""  # only needed for ollama.com cloud models
    openalex_api_key: str = ""  # research search and citation graph (required by OpenAlex since Feb 2026)
    semantic_scholar_api_key: str = ""  # optional; higher Semantic Scholar rate limit
    unpaywall_email: str = ""  # contact email Unpaywall requires; Helix never fills it in

    def present(self) -> set[str]:
        return {name for name, value in self.model_dump().items() if value.strip()}


settings = Settings()
