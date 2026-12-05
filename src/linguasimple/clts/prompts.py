"""Versioned prompt registry. Each YAML file is one (family, version); its hash is logged."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from jinja2 import Environment, StrictUndefined


class PromptNotFound(KeyError):
    pass


_env = Environment(undefined=StrictUndefined, keep_trailing_newline=False, autoescape=False)


@dataclass(frozen=True)
class PromptSet:
    family: str
    version: str
    data: dict[str, Any]
    hash: str

    def render(self, key: str, **variables: Any) -> str:
        """Render a top-level key (e.g. 'system', 'judge_user') or a key under 'templates'."""
        source = self.data.get(key)
        if source is None:
            source = self.data.get("templates", {}).get(key)
        if source is None:
            raise PromptNotFound(f"{self.family}@{self.version} has no prompt {key!r}")
        return _env.from_string(source).render(**variables).strip()

    def has(self, key: str) -> bool:
        return key in self.data or key in self.data.get("templates", {})

    def level_description(self, level: int | None) -> str | None:
        if level is None:
            return None
        return self.data.get("levels", {}).get(level)


class PromptRegistry:
    def __init__(self, prompts_dir: Path) -> None:
        self._sets: dict[tuple[str, str], PromptSet] = {}
        for path in sorted(prompts_dir.glob("*.yaml")):
            raw = path.read_bytes()
            data = yaml.safe_load(raw.decode("utf-8"))
            key = (str(data["family"]), str(data["version"]))
            if key in self._sets:
                raise ValueError(f"duplicate prompt set {key} in {path}")
            digest = hashlib.sha256(raw).hexdigest()[:12]
            self._sets[key] = PromptSet(key[0], key[1], data, digest)

    def get(self, family: str, version: str) -> PromptSet:
        try:
            return self._sets[(family, version)]
        except KeyError as exc:
            raise PromptNotFound(f"no prompt set {family}@{version}") from exc

    def versions(self, family: str) -> list[str]:
        return sorted(v for f, v in self._sets if f == family)
