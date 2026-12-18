"""Settings. Values come from the environment or a .env file; secrets are never printed."""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

EMBEDDERS = ("fake", "azure")
AZURE_NAMES = (
    "AZURE_OPENAI_ENDPOINT",
    "AZURE_OPENAI_API_KEY",
    "AZURE_OPENAI_API_VERSION",
    "AZURE_OPENAI_EMBED_DEPLOYMENT",
    "AZURE_OPENAI_EMBED_DIMENSIONS",
)


class SettingsError(Exception):
    """A setting is missing or wrong. The message holds names, never values."""


@dataclass(frozen=True)
class Config:
    chunk_size_tokens: int = 400
    chunk_overlap: float = 0.15
    embed_batch_size: int = 16


@dataclass(frozen=True)
class Settings:
    corpus_dir: Path | None = None
    database_url: str | None = field(default=None, repr=False)  # holds a password
    embedder: str = "fake"


def read_env_file(path: Path) -> dict[str, str]:
    """KEY=VALUE lines. A quoted value is taken as it is; otherwise " #" starts a comment."""
    if not path.is_file():
        return {}
    values = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        name, sep, value = line.partition("=")
        name, value = name.strip(), value.strip()
        if not sep or name.startswith("#"):
            continue
        if value[:1] in ("'", '"') and value.find(value[0], 1) > 0:
            value = value[1 : value.find(value[0], 1)]
        elif value.startswith("#"):
            value = ""
        else:
            value = value.split(" #", 1)[0].rstrip()
        values[name] = value
    return values


def environment(env_file: Path = Path(".env")) -> dict[str, str]:
    """The .env file, overridden by real environment variables."""
    return {**read_env_file(env_file), **os.environ}


def load_settings(env: Mapping[str, str], corpus: str | None = None) -> Settings:
    embedder = env.get("EMBEDDER") or "fake"
    if embedder not in EMBEDDERS:
        raise SettingsError(f"EMBEDDER must be one of: {', '.join(EMBEDDERS)}")
    if embedder == "azure":
        missing = [name for name in AZURE_NAMES if not env.get(name)]
        if missing:
            raise SettingsError("EMBEDDER=azure also needs: " + ", ".join(missing))
    folder = corpus or env.get("CORPUS_DIR")
    path = Path(folder) if folder else None
    if path is not None and not path.is_dir():
        raise SettingsError(f"the corpus folder does not exist: {path}")
    return Settings(path, env.get("DATABASE_URL_INGEST") or None, embedder)
