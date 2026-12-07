"""Application settings (environment-driven, validated)."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# src/gst_sahayak/core/config.py -> project root is three levels above this package
PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="GST_SAHAYAK_", env_file=".env", extra="ignore"
    )

    data_dir: Path = Field(default=PROJECT_ROOT / "data")
    log_level: str = "INFO"
    max_folder_files: int = 500

    @property
    def db_path(self) -> Path:
        return self.data_dir / "gst_sahayak.db"

    @property
    def db_url(self) -> str:
        return f"sqlite:///{self.db_path.as_posix()}"

    @property
    def cases_dir(self) -> Path:
        return self.data_dir / "cases"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()
