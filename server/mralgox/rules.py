"""Dated rules. A lookup that no entry covers fails; it never guesses."""

from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

RULES_DIR = Path(__file__).resolve().parents[2] / "rules"


class RuleError(LookupError):
    """No rule covers the request."""


class Rule(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)

    id: str
    key: str
    value: str | tuple[str, ...]
    basis: Literal["trade_date", "expiry_date"]
    start: date = Field(alias="from")
    end: date | None = Field(default=None, alias="to")
    status: Literal["verified", "secondary", "owner", "placeholder"]
    source: str = Field(min_length=1)
    checked: date

    @model_validator(mode="after")
    def _check(self) -> Rule:
        if self.end is not None and self.end < self.start:
            raise ValueError(f"{self.id}/{self.key}: ends before it starts")
        if self.status in ("verified", "secondary") and not self.source.startswith("https://"):
            raise ValueError(f"{self.id}/{self.key}: needs a source link")
        return self

    def covers(self, on: date) -> bool:
        return self.start <= on and (self.end is None or on <= self.end)


class Event(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    at: datetime
    name: str
    status: Literal["verified", "secondary"]
    source: str


class EventCalendar(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    covers_from: date
    covers_to: date
    events: tuple[Event, ...]

    def covers(self, on: date) -> bool:
        return self.covers_from <= on <= self.covers_to


class RuleBook:
    def __init__(self, rules: list[Rule], events: EventCalendar) -> None:
        self.rules = rules
        self.events = events
        self._index: dict[tuple[str, str], list[Rule]] = {}
        for rule in sorted(rules, key=lambda r: r.start):
            group = self._index.setdefault((rule.id, rule.key), [])
            if group and (group[-1].end is None or group[-1].end >= rule.start):
                raise ValueError(f"{rule.id}/{rule.key}: entries overlap at {rule.start}")
            if group and group[-1].basis != rule.basis:
                raise ValueError(f"{rule.id}/{rule.key}: entries disagree on basis")
            group.append(rule)

    @classmethod
    def load(cls, directory: Path = RULES_DIR) -> RuleBook:
        rules: list[Rule] = []
        for path in sorted(directory.glob("*.yaml")):
            if path.name == "events.yaml":
                continue
            rules += [Rule.model_validate(row) for row in yaml.safe_load(path.read_text("utf-8"))]
        events = EventCalendar.model_validate(yaml.safe_load((directory / "events.yaml").read_text("utf-8")))
        return cls(rules, events)

    def get(self, rule_id: str, key: str, on: date) -> Rule:
        for rule in self._index.get((rule_id, key), []):
            if rule.covers(on):
                return rule
        raise RuleError(f"no rule {rule_id}/{key} covers {on}")

    def text(self, rule_id: str, key: str, on: date) -> str:
        value = self.get(rule_id, key, on).value
        if not isinstance(value, str):
            raise TypeError(f"{rule_id}/{key} is a list")
        return value

    def values(self, rule_id: str, key: str, on: date) -> tuple[str, ...]:
        value = self.get(rule_id, key, on).value
        if isinstance(value, str):
            raise TypeError(f"{rule_id}/{key} is a single value")
        return value

    def decimal(self, rule_id: str, key: str, on: date) -> Decimal:
        return Decimal(self.text(rule_id, key, on))

    def integer(self, rule_id: str, key: str, on: date) -> int:
        return int(self.text(rule_id, key, on))

    def clock(self, rule_id: str, key: str, on: date) -> time:
        return time.fromisoformat(self.text(rule_id, key, on))
