from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_file_encoding="utf-8", extra="ignore")

    openai_api_key: str = ""
    openai_text_model: str = "gpt-6.2-sol"
    openai_image_model: str = "gpt-image-2.6-sunburst"
    openai_image_model_fast: str = "gpt-image-2.6-flare"
    openai_proxy_url: str = ""
    openai_reasoning_effort: str = "low"
    openai_reasoning_effort_plan: str = "medium"  # intake / clarify / outline / generating
    image_quality: str = "medium"
    image_quality_fast: str = "low"
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    data_dir: str = "./data"
    context_compact_tokens: int = 150000
    image_call_limit: int = 0  # 0 = no limit; counts lines of data/image_calls.jsonl

    @property
    def data_path(self) -> Path:
        p = Path(self.data_dir)
        return p if p.is_absolute() else (ROOT / p).resolve()

    @property
    def fonts_path(self) -> Path:
        return ROOT / "assets" / "fonts"

    @property
    def builtin_templates_path(self) -> Path:
        return ROOT / "assets" / "templates"


@lru_cache
def get_settings() -> Settings:
    return Settings()
