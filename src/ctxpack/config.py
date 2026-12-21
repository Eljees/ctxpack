"""Support for an optional ``ctxpack.toml`` config file.

The config file lives in the root of the directory being packed and lets a
project commit its preferred ctxpack settings (include/exclude globs, token
budget, format, ...) so every run behaves the same without repeating flags.

Precedence is: CLI flag > config file > built-in default. The CLI resolves
that ordering; this module only reads and validates the file.

Three keys are deliberately not supported: ``include-secrets``,
``changed``, and ``task``. A committed config file must never silently
switch off the secret-safe default, or silently narrow every pack to
changed files, for everyone who clones the repository, and a task
description is a per-run choice. Those keys are ignored with a warning
and stay explicit per-run choices (``--include-secrets``, ``--changed``,
``--task``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List

try:  # Python 3.11+
    import tomllib
except ModuleNotFoundError:  # Python 3.10: conditional dependency, see pyproject
    import tomli as tomllib  # type: ignore[no-redef]

CONFIG_FILENAME = "ctxpack.toml"

_FORMATS = ("markdown", "xml", "json")

# Config key -> PackOptions field name, for keys whose names differ.
_KEY_TO_OPTION = {
    "include": "include",
    "exclude": "exclude",
    "max-tokens": "max_tokens",
    "max-file-bytes": "max_file_bytes",
    "format": "output_format",
    "line-numbers": "line_numbers",
    "skip-lockfiles": "skip_lockfiles",
    "use-gitignore": "use_gitignore",
}

_LIST_KEYS = ("include", "exclude")
_INT_KEYS = ("max-tokens", "max-file-bytes")
_BOOL_KEYS = ("line-numbers", "skip-lockfiles", "use-gitignore")


class ConfigError(ValueError):
    """Raised when ctxpack.toml exists but cannot be used."""


@dataclass(frozen=True)
class Config:
    """Validated config values plus non-fatal warnings for the user."""

    values: Dict[str, Any] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)


def _type_name(value: Any) -> str:
    if isinstance(value, bool):
        return "a boolean"
    if isinstance(value, str):
        return "a string"
    if isinstance(value, list):
        return "a list"
    if isinstance(value, dict):
        return "a table"
    if isinstance(value, int):
        return "an integer"
    if isinstance(value, float):
        return "a float"
    return type(value).__name__


def _validate(key: str, value: Any) -> Any:
    """Validate one config value, returning the normalized Python value."""
    if key in _LIST_KEYS:
        if not isinstance(value, list) or not all(
            isinstance(item, str) for item in value
        ):
            raise ConfigError(
                f"ctxpack.toml: '{key}' must be a list of strings, "
                f"got {_type_name(value)}"
            )
        return tuple(value)
    if key in _INT_KEYS:
        # bool is a subclass of int; reject it explicitly.
        if isinstance(value, bool) or not isinstance(value, int):
            raise ConfigError(
                f"ctxpack.toml: '{key}' must be an integer, "
                f"got {_type_name(value)}"
            )
        if value < 0:
            raise ConfigError(f"ctxpack.toml: '{key}' must be non-negative")
        return value
    if key in _BOOL_KEYS:
        if not isinstance(value, bool):
            raise ConfigError(
                f"ctxpack.toml: '{key}' must be true or false, "
                f"got {_type_name(value)}"
            )
        return value
    if key == "format":
        if not isinstance(value, str) or value not in _FORMATS:
            raise ConfigError(
                "ctxpack.toml: 'format' must be one of "
                + ", ".join(repr(fmt) for fmt in _FORMATS)
                + f", got {value!r}"
            )
        return value
    raise AssertionError(f"unhandled config key: {key}")  # pragma: no cover


def load_config(root: str | Path) -> Config:
    """Read ``<root>/ctxpack.toml`` if present.

    Returns an empty :class:`Config` when the file does not exist. Unknown
    keys and the forbidden ``include-secrets``/``changed``/``task`` keys warn rather
    than errors, so typos are surfaced without breaking the run and future
    keys do not break older versions. Malformed TOML and wrong-typed values
    raise :class:`ConfigError` naming the offending key.
    """
    config_path = Path(root) / CONFIG_FILENAME
    if not config_path.is_file():
        return Config()

    try:
        with config_path.open("rb") as handle:
            raw = tomllib.load(handle)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"ctxpack.toml: invalid TOML: {exc}") from exc
    except OSError as exc:
        raise ConfigError(f"ctxpack.toml: could not read file: {exc}") from exc

    values: Dict[str, Any] = {}
    warnings: List[str] = []
    for key, value in raw.items():
        if key == "include-secrets":
            warnings.append(
                "ctxpack.toml: 'include-secrets' cannot be set in the config "
                "file and was ignored; pass --include-secrets explicitly to "
                "include credential files"
            )
            continue
        if key == "changed":
            warnings.append(
                "ctxpack.toml: 'changed' cannot be set in the config "
                "file and was ignored; pass --changed explicitly to pack "
                "only files changed in git"
            )
            continue
        if key == "task":
            warnings.append(
                "ctxpack.toml: 'task' cannot be set in the config "
                "file and was ignored; pass --task explicitly to rank "
                "files by relevance to a task"
            )
            continue
        option_name = _KEY_TO_OPTION.get(key)
        if option_name is None:
            warnings.append(f"ctxpack.toml: unknown key '{key}' ignored")
            continue
        values[option_name] = _validate(key, value)

    return Config(values=values, warnings=warnings)
