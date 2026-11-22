"""Settings for fundamental_live, from `config/fundamental_live.yaml`."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

PATH = Path("config/fundamental_live.yaml")


class Tolerance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    relative: float = 0.01
    """A filing value within 1% of Screener's counts as the same number."""
    money_abs: float = 1.0
    """₹ crore. Screener rounds money to whole crores."""
    percent_abs: float = 1.0
    other_abs: float = 0.05


class Config(BaseModel):
    model_config = ConfigDict(extra="forbid")

    since: date = date(2021, 3, 31)
    """First period end served: the last five financial years and the current one."""
    fill_from_screener: bool = False
    """Operator decision 2026-11-22 (ADR-220): off. Gaps stay blank; Screener only feeds the private report."""
    host: str = "127.0.0.1"
    port: int = 8010
    tolerance: Tolerance = Field(default_factory=Tolerance)


def load(path: Path = PATH) -> Config:
    if not path.exists():
        return Config()
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return Config.model_validate(raw)
