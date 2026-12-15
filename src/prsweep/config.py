"""prsweep.toml loading with safe defaults."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_STALE_DAYS = 7


class ConfigError(RuntimeError):
    """The config file exists but cannot be understood."""

TEMPLATE = """# prsweep configuration
[settings]
include_owned = true
include_authored = true
include_review_requested = false
stale_after_days = 7
log_path = "contribution-log.md"

# Pause a PR so it is reported as paused instead of needing attention.
# [[watch]]
# repo = "PyCalendar/icalendar"
# pr = 2208
# paused = true
# note = "ai-suspicion; do not touch until the user authorizes it"
"""


@dataclass
class Watcher:
    repo: str
    pr: int
    paused: bool = False
    note: str = ""

    @property
    def key(self) -> tuple[str, int]:
        return (self.repo.lower(), self.pr)


@dataclass
class Config:
    include_owned: bool = True
    include_authored: bool = True
    include_review_requested: bool = False
    stale_after_days: int = DEFAULT_STALE_DAYS
    log_path: str = "contribution-log.md"
    watchers: dict[tuple[str, int], Watcher] = field(default_factory=dict)
    path: Path | None = None


def load_config(path: Path | str | None = None) -> Config:
    config = Config()
    if path is None:
        candidate = Path("prsweep.toml")
        path = candidate if candidate.exists() else None
    if path is None:
        return config

    path = Path(path)
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        settings = data.get("settings", {})
        if not isinstance(settings, dict):
            raise TypeError("[settings] must be a table")
        config.include_owned = bool(settings.get("include_owned", True))
        config.include_authored = bool(settings.get("include_authored", True))
        config.include_review_requested = bool(settings.get("include_review_requested", False))
        config.stale_after_days = int(settings.get("stale_after_days", DEFAULT_STALE_DAYS))
        if config.stale_after_days < 0:
            raise ValueError("stale_after_days cannot be negative")
        config.log_path = str(settings.get("log_path", "contribution-log.md"))
        watch = data.get("watch", [])
        if not isinstance(watch, list):
            raise TypeError("[[watch]] entries must be a list of tables")
        for item in watch:
            if not isinstance(item, dict) or "repo" not in item or "pr" not in item:
                raise TypeError("each [[watch]] entry needs repo and pr")
            watcher = Watcher(
                repo=str(item["repo"]),
                pr=int(item["pr"]),
                paused=bool(item.get("paused", False)),
                note=str(item.get("note", "")),
            )
            config.watchers[watcher.key] = watcher
    except (OSError, tomllib.TOMLDecodeError, KeyError, TypeError, ValueError) as exc:
        raise ConfigError(f"invalid config {path}: {exc}") from exc
    config.path = path
    return config
