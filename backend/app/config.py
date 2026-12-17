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
    web_fetch_proxy: str = ""  # our own page fetches: empty = OPENAI_PROXY_URL, off = direct only
    openai_reasoning_effort: str = "low"
    openai_reasoning_effort_plan: str = "medium"  # intake / clarify / outline / generating
    openai_reasoning_effort_design: str = "medium"  # HTML free design: style call and page design calls (v0.3.1)
    free_design_workers: int = 4
    free_design_timeout: int = 90   # seconds per design / style call
    free_design_budget: int = 300   # seconds for all pages of one tool call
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

    @property
    def builtin_skills_path(self) -> Path:
        return ROOT / "assets" / "skills"

    @property
    def builtin_demos_path(self) -> Path:
        return ROOT / "assets" / "demos"


@lru_cache
def get_settings() -> Settings:
    return Settings()
