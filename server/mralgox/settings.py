"""Settings from the environment or a .env file. Secrets stay on this machine."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from mralgox.money import paise


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MRALGOX_", env_file=".env", extra="ignore")

    risk_capital_rupees: Decimal | None = Field(default=None, gt=0)
    upstox_token: SecretStr | None = None
    data_dir: Path = Path("data")
    poll_seconds: float = Field(default=2.0, ge=1.0, le=60)

    @field_validator("risk_capital_rupees", "upstox_token", mode="before")
    @classmethod
    def _blank_is_unset(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value

    @property
    def capital(self) -> int | None:
        """Risk capital in paise. While it is unset the gate blocks every entry."""
        return None if self.risk_capital_rupees is None else paise(self.risk_capital_rupees)
