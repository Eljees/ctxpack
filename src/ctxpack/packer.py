"""Core directory traversal, token estimation, and formatting for ctxpack."""

from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Literal, Sequence
from xml.sax.saxutils import escape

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
            f'<context root="{escape(self.root.name or str(self.root))}" '
            f'files="{len(self.files)}" estimated_tokens="{self.total_tokens}">',
            "  <tree>",
            escape(self.render_tree()),
            "  </tree>",
            "  <files>",
        ]
        for item in self.files:
            body = _add_line_numbers(item.content) if line_numbers else item.content
            lines.append(
                f'    <file path="{escape(item.path)}" language="{escape(item.language)}" '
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


def pack_directory(root: str | Path, options: PackOptions | None = None) -> PackResult:
    """Walk root and pack eligible text files according to options."""
    opts = options or PackOptions()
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
    used_tokens = 0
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
            tokens = estimate_tokens(text)
            if opts.max_tokens is not None and (used_tokens + tokens) > opts.max_tokens:
                result.skipped_budget += 1
                continue

            used_tokens += tokens
            result.files.append(
                PackedFile(
                    path=rel_posix,
                    content=text,
                    size_bytes=size_bytes,
                    estimated_tokens=tokens,
                    language=_detect_language(full_path),
                )
            )

    return result
