"""Core directory traversal, token estimation, and formatting for ctxpack."""

from __future__ import annotations

import json
import math
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Literal, Sequence
from xml.sax.saxutils import escape, quoteattr

from ctxpack.ignore import IgnoreMatcher, is_secret_path, matches_any_glob

OutputFormat = Literal["markdown", "xml", "json"]

LANGUAGE_BY_EXT: Dict[str, str] = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "jsx",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".json": "json",
    ".toml": "toml",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".md": "markdown",
    ".sh": "bash",
    ".ps1": "powershell",
    ".html": "html",
    ".css": "css",
    ".sql": "sql",
    ".rs": "rust",
    ".go": "go",
    ".java": "java",
    ".cpp": "cpp",
    ".c": "c",
    ".h": "c",
    ".rb": "ruby",
}


@dataclass(frozen=True)
class PackOptions:
    """Configuration options for packing a directory."""

    output_format: OutputFormat = "markdown"
    include: Sequence[str] = ()
    exclude: Sequence[str] = ()
    use_gitignore: bool = True
    skip_lockfiles: bool = False
    include_secrets: bool = False
    max_file_bytes: int = 256 * 1024
    max_tokens: int | None = None
    line_numbers: bool = False
    # When set, only these root-relative paths are candidates for packing
    # (used by --changed). Every other filter still applies on top.
    only_files: frozenset[Path] | None = None
    # When set, candidates are ranked by relevance to this task description
    # before the token budget is applied (see --task). Per-run only: the
    # CLI deliberately does not read it from ctxpack.toml.
    task: str | None = None


@dataclass(frozen=True)
class PackedFile:
    """A single text file included in the packed output."""

    path: str
    content: str
    size_bytes: int
    estimated_tokens: int
    language: str


@dataclass
class PackResult:
    """Result of packing a directory into LLM-ready context."""

    root: Path
    files: List[PackedFile] = field(default_factory=list)
    skipped_binary: int = 0
    skipped_too_large: int = 0
    skipped_budget: int = 0
    skipped_secrets: int = 0
    # Paths dropped by the token budget, in the order they were considered
    # (ranked order when a task is set, walk order otherwise).
    skipped_budget_files: List[str] = field(default_factory=list)

    @property
    def total_tokens(self) -> int:
        """Total estimated tokens across all included files."""
        return sum(f.estimated_tokens for f in self.files)

    @property
    def total_bytes(self) -> int:
        """Total raw byte size across all included files."""
        return sum(f.size_bytes for f in self.files)

    def render_tree(self) -> str:
        """Render an ASCII directory tree for the included files."""
        if not self.files:
            return "(empty)"

        tree: Dict[str, dict] = {}
        for item in self.files:
            node = tree
            for part in item.path.split("/"):
                node = node.setdefault(part, {})

        lines: List[str] = [f"{self.root.name or str(self.root)}/"]

        def _walk(node: Dict[str, dict], prefix: str) -> None:
            entries = sorted(node.keys(), key=lambda k: (not bool(node[k]), k.lower()))
            for idx, name in enumerate(entries):
                is_last = idx == len(entries) - 1
                connector = "`-- " if is_last else "|-- "
                suffix = "/" if node[name] else ""
                lines.append(f"{prefix}{connector}{name}{suffix}")
                if node[name]:
                    extension = "    " if is_last else "|   "
                    _walk(node[name], prefix + extension)

        _walk(tree, "")
        return "\n".join(lines)

    def format(self, output_format: OutputFormat = "markdown", line_numbers: bool = False) -> str:
        """Serialize the packed result into Markdown, XML, or JSON."""
        if output_format == "markdown":
            return self._to_markdown(line_numbers=line_numbers)
        if output_format == "xml":
            return self._to_xml(line_numbers=line_numbers)
        if output_format == "json":
            return self._to_json()
        raise ValueError(f"Unsupported output format: {output_format}")

    def _to_markdown(self, line_numbers: bool) -> str:
        parts: List[str] = [
            f"# Context: {self.root.name or str(self.root)}",
            "",
            f"- Files: {len(self.files)}",
            f"- Estimated tokens: ~{self.total_tokens}",
            "",
            "## Directory Tree",
            "",
            "```text",
            self.render_tree(),
            "```",
            "",
            "## Files",
            "",
        ]
        for item in self.files:
            body = _add_line_numbers(item.content) if line_numbers else item.content
            fence = _choose_fence(body)
            parts.append(f"### `{item.path}`")
            parts.append("")
            parts.append(f"{fence}{item.language}")
            parts.append(body.rstrip("\n"))
            parts.append(fence)
            parts.append("")
        return "\n".join(parts).rstrip() + "\n"

    def _to_xml(self, line_numbers: bool) -> str:
        lines: List[str] = [
            f'<context root={quoteattr(self.root.name or str(self.root))} '
            f'files="{len(self.files)}" estimated_tokens="{self.total_tokens}">',
            "  <tree>",
            escape(self.render_tree()),
            "  </tree>",
            "  <files>",
        ]
        for item in self.files:
            body = _add_line_numbers(item.content) if line_numbers else item.content
            lines.append(
                f'    <file path={quoteattr(item.path)} language={quoteattr(item.language)} '
                f'estimated_tokens="{item.estimated_tokens}">'
            )
            lines.append(escape(body))
            lines.append("    </file>")
        lines.extend(["  </files>", "</context>"])
        return "\n".join(lines) + "\n"

    def _to_json(self) -> str:
        payload = {
            "root": self.root.name or str(self.root),
            "summary": {
                "files": len(self.files),
                "total_bytes": self.total_bytes,
                "estimated_tokens": self.total_tokens,
                "skipped_binary": self.skipped_binary,
                "skipped_too_large": self.skipped_too_large,
                "skipped_budget": self.skipped_budget,
                "skipped_budget_files": list(self.skipped_budget_files),
                "skipped_secrets": self.skipped_secrets,
            },
            "tree": self.render_tree(),
            "files": [
                {
                    "path": item.path,
                    "language": item.language,
                    "size_bytes": item.size_bytes,
                    "estimated_tokens": item.estimated_tokens,
                    "content": item.content,
                }
                for item in self.files
            ],
        }
        return json.dumps(payload, indent=2) + "\n"


def estimate_tokens(text: str) -> int:
    """Estimate LLM token count using a fast ~4 chars/token heuristic."""
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 4))


def _is_binary_bytes(sample: bytes) -> bool:
    if b"\x00" in sample:
        return True
    try:
        sample.decode("utf-8")
    except UnicodeDecodeError:
        return True
    return False


def _detect_language(path: Path) -> str:
    return LANGUAGE_BY_EXT.get(path.suffix.lower(), "")


def _add_line_numbers(text: str) -> str:
    lines = text.splitlines()
    width = max(1, len(str(len(lines))))
    return "\n".join(f"{idx:>{width}} | {line}" for idx, line in enumerate(lines, start=1))


def _choose_fence(text: str) -> str:
    fence = "```"
    while fence in text:
        fence += "`"
    return fence


class TaskError(ValueError):
    """Raised when a task description has no usable keywords."""


# Words that describe the act of changing code rather than the code itself,
# plus common English filler. Dropping them keeps "fix the login bug"
# ranking on "login" alone.
_TASK_STOPWORDS = frozenset(
    """
    the and for with when why how what where which who whom this that these
    those from into onto upon about after before between through during
    fix fixes fixed fixing bug bugs error errors issue issues problem
    problems add adds added adding remove removes removed removing delete
    change changes changed changing update updates updated updating make
    makes made implement implements implemented create creates created
    refactor refactors improve improves improved support supports feature
    features code file files function functions class classes method
    methods work works working broken break breaks broke fail fails
    failing failure failures crash crashes please help need needs want
    should would could does done get gets got use uses using used new
    """.split()
)

# Scoring weights. A filename-stem match beats a directory match, which
# beats any amount of content matching: content occurrences are capped
# per keyword so one huge file cannot dominate the ranking.
_STEM_TOKEN_SCORE = 100
_STEM_SUBSTRING_SCORE = 60
_DIR_TOKEN_SCORE = 40
_DIR_SUBSTRING_SCORE = 20
_CONTENT_OCCURRENCE_SCORE = 5
_CONTENT_OCCURRENCE_CAP = 5


def task_keywords(task: str) -> List[str]:
    """Extract ranking keywords from a task description.

    Lowercases, splits on non-alphanumerics, and drops stopwords and
    1-2 character tokens. Raises :class:`TaskError` when nothing usable
    remains, so a stopword-only task is an error rather than a silent
    no-op pack.
    """
    keywords: List[str] = []
    for token in re.findall(r"[a-z0-9]+", task.lower()):
        if len(token) < 3 or token in _TASK_STOPWORDS:
            continue
        if token not in keywords:
            keywords.append(token)
    if not keywords:
        raise TaskError(
            f"task {task!r} has no usable keywords after removing "
            "stopwords; describe the relevant code, e.g. "
            '--task "fix the login bug"'
        )
    return keywords


def _split_path_part(part: str) -> List[str]:
    """Split one path component into lowercase word tokens.

    Handles snake_case, kebab-case, dotted names, and camelCase /
    PascalCase / acronym boundaries, so ``login`` matches both
    ``login_form.py`` and ``LoginForm.tsx``.
    """
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", part)
    spaced = re.sub(r"(?<=[A-Z])(?=[A-Z][a-z])", " ", spaced)
    return re.findall(r"[a-z0-9]+", spaced.lower())


def _score_file(item: PackedFile, keywords: Sequence[str]) -> int:
    """Score one candidate file against the task keywords."""
    parts = item.path.split("/")
    stem = Path(parts[-1]).stem
    stem_tokens = _split_path_part(stem)
    stem_flat = "".join(stem_tokens)
    dir_tokens: List[str] = []
    for part in parts[:-1]:
        dir_tokens.extend(_split_path_part(part))
    dir_flat = "".join(dir_tokens)
    content_lower = item.content.lower()

    score = 0
    for keyword in keywords:
        if keyword in stem_tokens:
            score += _STEM_TOKEN_SCORE
        elif keyword in stem_flat:
            score += _STEM_SUBSTRING_SCORE
        if keyword in dir_tokens:
            score += _DIR_TOKEN_SCORE
        elif keyword in dir_flat:
            score += _DIR_SUBSTRING_SCORE
        occurrences = content_lower.count(keyword)
        score += _CONTENT_OCCURRENCE_SCORE * min(
            occurrences, _CONTENT_OCCURRENCE_CAP
        )
    return score


def _rank_candidates(
    candidates: List[PackedFile], keywords: Sequence[str]
) -> List[PackedFile]:
    """Sort candidates most-relevant first, deterministically.

    Ties break on smaller estimated tokens, then path alphabetical, so
    every clone ranks identically. No git activity or mtime signals:
    ranking must be reproducible.
    """
    return sorted(
        candidates,
        key=lambda item: (
            -_score_file(item, keywords),
            item.estimated_tokens,
            item.path,
        ),
    )


def pack_directory(root: str | Path, options: PackOptions | None = None) -> PackResult:
    """Walk root and pack eligible text files according to options."""
    opts = options or PackOptions()
    # Validate the task before walking so a stopword-only task errors
    # immediately instead of after a full traversal.
    keywords = task_keywords(opts.task) if opts.task is not None else None
    root_path = Path(root).resolve()
    if not root_path.is_dir():
        raise NotADirectoryError(f"Not a directory: {root_path}")

    matcher = IgnoreMatcher.from_directory(
        root_path,
        use_gitignore=opts.use_gitignore,
        skip_lockfiles=opts.skip_lockfiles,
        extra_excludes=opts.exclude,
    )
    result = PackResult(root=root_path)
    # Phase 1: collect every eligible candidate. All existing filters
    # (gitignore, secrets, include/exclude, size, binary, only_files)
    # apply here exactly as before, so secret files are never read or
    # scored. Phase 2 below applies ranking (if any) and the budget.
    candidates: List[PackedFile] = []
    only_posix = (
        None
        if opts.only_files is None
        else {Path(p).as_posix() for p in opts.only_files}
    )

    for current_dir, dirnames, filenames in os.walk(root_path):
        rel_dir = Path(current_dir).relative_to(root_path)
        kept_dirs: List[str] = []
        for dname in sorted(dirnames):
            rel_posix = (rel_dir / dname).as_posix()
            if not opts.include_secrets and is_secret_path(rel_posix, is_dir=True):
                result.skipped_secrets += 1
                continue
            if not matcher.is_ignored(rel_posix, is_dir=True):
                kept_dirs.append(dname)
        dirnames[:] = kept_dirs

        for fname in sorted(filenames):
            rel_path = rel_dir / fname
            rel_posix = rel_path.as_posix()
            if only_posix is not None and rel_posix not in only_posix:
                continue
            if not opts.include_secrets and is_secret_path(rel_posix):
                result.skipped_secrets += 1
                continue
            if matcher.is_ignored(rel_posix, is_dir=False):
                continue
            if not matches_any_glob(rel_posix, opts.include):
                continue

            full_path = root_path / rel_path
            try:
                size_bytes = full_path.stat().st_size
            except OSError:
                continue

            if size_bytes > opts.max_file_bytes:
                result.skipped_too_large += 1
                continue

            try:
                raw = full_path.read_bytes()
            except OSError:
                continue

            if _is_binary_bytes(raw[:8192]):
                result.skipped_binary += 1
                continue

            text = raw.decode("utf-8", errors="replace")
            candidates.append(
                PackedFile(
                    path=rel_posix,
                    content=text,
                    size_bytes=size_bytes,
                    estimated_tokens=estimate_tokens(text),
                    language=_detect_language(full_path),
                )
            )

    # Phase 2: with a task, consider candidates most-relevant first so a
    # tight budget keeps the files the task is about; without one, walk
    # order is preserved and output is unchanged. The budget is greedy:
    # a file that does not fit is skipped and smaller later files can
    # still be packed.
    if keywords is not None:
        candidates = _rank_candidates(candidates, keywords)

    used_tokens = 0
    for item in candidates:
        if (
            opts.max_tokens is not None
            and (used_tokens + item.estimated_tokens) > opts.max_tokens
        ):
            result.skipped_budget += 1
            result.skipped_budget_files.append(item.path)
            continue
        used_tokens += item.estimated_tokens
        result.files.append(item)

    return result
