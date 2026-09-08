"""Configuration loading shared by interfaces and core services."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SETTINGS_PATH = REPOSITORY_ROOT / "config" / "settings.yaml"


class ConfigurationError(RuntimeError):
    """Raised when the local assistant configuration is unavailable or invalid."""


@dataclass(frozen=True)
class LLMSettings:
    """Settings required to connect to the local Ollama server."""

    host: str
    model: str
    temperature: float
    request_timeout_seconds: int


@dataclass(frozen=True)
class WebSettings:
    """Settings for the self-hosted search and readable-page services."""

    searxng_url: str
    max_results: int
    fetch_cache_hours: int
    page_cache_path: Path


@dataclass(frozen=True)
class MemorySettings:
    sqlite_path: Path
    chroma_path: Path
    collection_name: str
    recall_limit: int


def load_llm_settings(path: Path | str = DEFAULT_SETTINGS_PATH) -> LLMSettings:
    """Load and validate the ``llm`` section from the editable YAML settings file."""
    try:
        import yaml
    except ImportError as exc:
        raise ConfigurationError(
            "PyYAML is required to read configuration. Run: pip install -r requirements.txt"
        ) from exc

    settings_path = Path(path)
    try:
        raw_settings: dict[str, Any] = yaml.safe_load(settings_path.read_text()) or {}
        llm = raw_settings["llm"]
        return LLMSettings(
            host=str(llm["host"]),
            model=str(llm["model"]),
            temperature=float(llm["temperature"]),
            request_timeout_seconds=int(llm["request_timeout_seconds"]),
        )
    except (KeyError, OSError, TypeError, ValueError) as exc:
        raise ConfigurationError(
            f"Invalid LLM configuration in {settings_path}. Check config/settings.yaml."
        ) from exc


def load_web_settings(path: Path | str = DEFAULT_SETTINGS_PATH) -> WebSettings:
    """Load web-search and page-cache settings from the editable YAML file."""
    try:
        import yaml
    except ImportError as exc:
        raise ConfigurationError(
            "PyYAML is required to read configuration. Run: pip install -r requirements.txt"
        ) from exc

    settings_path = Path(path)
    try:
        raw_settings: dict[str, Any] = yaml.safe_load(settings_path.read_text()) or {}
        search = raw_settings["search"]
        runtime = raw_settings["runtime"]
        cache_path = Path(runtime["page_cache_path"])
        if not cache_path.is_absolute():
            cache_path = REPOSITORY_ROOT / cache_path
        return WebSettings(
            searxng_url=str(search["searxng_url"]).rstrip("/"),
            max_results=int(search["max_results"]),
            fetch_cache_hours=int(search["fetch_cache_hours"]),
            page_cache_path=cache_path,
        )
    except (KeyError, OSError, TypeError, ValueError) as exc:
        raise ConfigurationError(
            f"Invalid web configuration in {settings_path}. Check config/settings.yaml."
        ) from exc


def load_memory_settings(path: Path | str = DEFAULT_SETTINGS_PATH) -> MemorySettings:
    """Load local SQLite and ChromaDB locations from YAML configuration."""
    try:
        import yaml
    except ImportError as exc:
        raise ConfigurationError("PyYAML is required to read configuration. Run: pip install -r requirements.txt") from exc
    settings_path = Path(path)
    try:
        memory = (yaml.safe_load(settings_path.read_text()) or {})["memory"]
        def local_path(key: str) -> Path:
            value = Path(memory[key])
            return value if value.is_absolute() else REPOSITORY_ROOT / value
        return MemorySettings(local_path("sqlite_path"), local_path("chroma_path"), str(memory["collection_name"]), int(memory["recall_limit"]))
    except (KeyError, OSError, TypeError, ValueError) as exc:
        raise ConfigurationError(f"Invalid memory configuration in {settings_path}.") from exc


def load_max_tool_steps(path: Path | str = DEFAULT_SETTINGS_PATH) -> int:
    """Load the bounded number of native tool-call iterations per user request."""
    try:
        import yaml
        value = int((yaml.safe_load(Path(path).read_text()) or {})["agent"]["max_tool_steps"])
    except (ImportError, KeyError, OSError, TypeError, ValueError) as exc:
        raise ConfigurationError(f"Invalid agent configuration in {path}.") from exc
    if not 1 <= value <= 10:
        raise ConfigurationError("agent.max_tool_steps must be between 1 and 10.")
    return value
