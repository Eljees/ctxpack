"""Path filtering and .gitignore rule matching for ctxpack."""

from __future__ import annotations

import fnmatch
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Sequence

DEFAULT_IGNORES: tuple[str, ...] = (
    ".git/",
    ".hg/",
    ".svn/",
    "__pycache__/",
    "*.py[cod]",
    ".pytest_cache/",
    ".mypy_cache/",
    ".ruff_cache/",
    ".tox/",
    ".venv/",
    "venv/",
    "env/",
    "node_modules/",
    "dist/",
    "build/",
    "*.egg-info/",
    ".DS_Store",
    "Thumbs.db",
)

LOCKFILE_IGNORES: tuple[str, ...] = (
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "bun.lockb",
    "poetry.lock",
    "Pipfile.lock",
    "uv.lock",
    "Cargo.lock",
    "composer.lock",
    "Gemfile.lock",
    "go.sum",
)

# Files that commonly contain credentials. These are excluded by default
# even when they are not listed in .gitignore, because packed output is
# usually pasted into an LLM. Only an explicit opt-in re-includes them.
SECRET_FILE_PATTERNS: tuple[str, ...] = (
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "*.keystore",
    "id_rsa*",
    "id_ed25519*",
    "id_ecdsa*",
    "id_dsa*",
    "credentials.json",
    "service-account*.json",
    "*.credentials",
    ".npmrc",
    ".pypirc",
    ".netrc",
)

# Template/example files and public keys are safe to share.
SECRET_FILE_EXCEPTIONS: tuple[str, ...] = (
    ".env.example",
    ".env.sample",
    ".env.template",
    "*.pub",
)

SECRET_DIR_NAMES: tuple[str, ...] = (
    "secrets",
    ".secrets",
)


def is_secret_path(rel_posix: str, is_dir: bool = False) -> bool:
    """Return True if a relative POSIX path looks like it holds credentials."""
    parts = [part for part in rel_posix.strip("/").split("/") if part]
    if not parts:
        return False
    if any(part in SECRET_DIR_NAMES for part in parts[:-1]):
        return True
    if is_dir:
        return parts[-1] in SECRET_DIR_NAMES
    name = parts[-1]
    if any(fnmatch.fnmatch(name, pat) for pat in SECRET_FILE_EXCEPTIONS):
        return False
    return any(fnmatch.fnmatch(name, pat) for pat in SECRET_FILE_PATTERNS)


@dataclass(frozen=True)
class IgnoreRule:
    """Represents a single gitignore-style pattern."""

    pattern: str
    negated: bool
    dir_only: bool
    anchored: bool

    @classmethod
    def parse(cls, raw_line: str) -> IgnoreRule | None:
        """Parse a single line from a .gitignore file or ignore list."""
        line = raw_line.strip()
        if not line or line.startswith("#"):
            return None

        negated = line.startswith("!")
        if negated:
            line = line[1:].strip()
            if not line:
                return None

        dir_only = line.endswith("/")
        if dir_only:
            line = line.rstrip("/")

        anchored = line.startswith("/")
        if anchored:
            line = line.lstrip("/")

        if not line:
            return None

        return cls(
            pattern=line,
            negated=negated,
            dir_only=dir_only,
            anchored=anchored,
        )

    def matches(self, rel_posix: str, is_dir: bool) -> bool:
        """Return True if this rule matches the given relative POSIX path."""
        if self.dir_only and not is_dir:
            return False

        rel = rel_posix.strip("/")
        if not rel:
            return False

        if self.anchored or "/" in self.pattern:
            if fnmatch.fnmatch(rel, self.pattern):
                return True
            if is_dir and fnmatch.fnmatch(rel, f"{self.pattern}/*"):
                return True
            return False

        parts = rel.split("/")
        if self.dir_only:
            return any(fnmatch.fnmatch(part, self.pattern) for part in parts)
        return fnmatch.fnmatch(parts[-1], self.pattern) or any(
            fnmatch.fnmatch(part, self.pattern) for part in parts[:-1]
        )


class IgnoreMatcher:
    """Evaluates whether relative paths should be excluded."""

    def __init__(self, rules: Sequence[IgnoreRule]) -> None:
        self._rules: List[IgnoreRule] = list(rules)

    @classmethod
    def from_directory(
        cls,
        root: Path,
        use_gitignore: bool = True,
        skip_lockfiles: bool = False,
        extra_excludes: Iterable[str] = (),
    ) -> IgnoreMatcher:
        """Build a matcher from default ignores, .gitignore, .ctxpackignore, and extra patterns."""
        lines: List[str] = list(DEFAULT_IGNORES)
        if skip_lockfiles:
            lines.extend(LOCKFILE_IGNORES)
        if use_gitignore:
            gitignore_path = root / ".gitignore"
            if gitignore_path.is_file():
                lines.extend(gitignore_path.read_text(encoding="utf-8", errors="replace").splitlines())
        ctxpackignore_path = root / ".ctxpackignore"
        if ctxpackignore_path.is_file():
            lines.extend(ctxpackignore_path.read_text(encoding="utf-8", errors="replace").splitlines())
        lines.extend(extra_excludes)

        rules: List[IgnoreRule] = []
        for line in lines:
            parsed = IgnoreRule.parse(line)
            if parsed is not None:
                rules.append(parsed)
        return cls(rules)

    def is_ignored(self, rel_posix: str, is_dir: bool) -> bool:
        """Return True if the relative POSIX path is ignored by the ruleset."""
        ignored = False
        for rule in self._rules:
            if rule.matches(rel_posix, is_dir=is_dir):
                ignored = not rule.negated
        return ignored


def matches_any_glob(rel_posix: str, patterns: Sequence[str]) -> bool:
    """Return True if rel_posix or its filename matches any glob pattern."""
    if not patterns:
        return True
    name = rel_posix.rsplit("/", 1)[-1]
    return any(
        fnmatch.fnmatch(rel_posix, pat) or fnmatch.fnmatch(name, pat)
        for pat in patterns
    )
