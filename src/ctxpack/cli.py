"""Command-line interface for ctxpack."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Sequence

from ctxpack import __version__
from ctxpack.packer import PackOptions, pack_directory


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser for ctxpack."""
    parser = argparse.ArgumentParser(
        prog="ctxpack",
        description="Pack a codebase into clean, token-budgeted Markdown, XML, or JSON context for LLMs.",
    )
    parser.add_argument(
        "path",
        nargs="?",
        default=".",
        help="Target directory to pack (default: current directory).",
    )
    parser.add_argument(
        "-o",
        "--output",
        default="-",
        help="Output file path, or '-' for stdout (default: '-').",
    )
    parser.add_argument(
        "-f",
        "--format",
        choices=("markdown", "xml", "json"),
        default="markdown",
        help="Output format (default: markdown).",
    )
    parser.add_argument(
        "-i",
        "--include",
        action="append",
        default=[],
        metavar="GLOB",
        help="Only include files matching this glob pattern (repeatable).",
    )
    parser.add_argument(
        "-e",
        "--exclude",
        action="append",
        default=[],
        metavar="PATTERN",
        help="Exclude files matching this gitignore-style pattern (repeatable).",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=None,
        help="Maximum estimated token budget across included files.",
    )
    parser.add_argument(
        "--max-file-bytes",
        type=int,
        default=256 * 1024,
        help="Skip files larger than this many bytes (default: 262144).",
    )
    parser.add_argument(
        "-n",
        "--line-numbers",
        action="store_true",
        help="Prepend line numbers to file contents (Markdown and XML).",
    )
    parser.add_argument(
        "--no-gitignore",
        action="store_true",
        help="Do not read rules from .gitignore.",
    )
    parser.add_argument(
        "--skip-lockfiles",
        action="store_true",
        help="Skip common package-manager lockfiles (package-lock.json, poetry.lock, etc.).",
    )
    parser.add_argument(
        "--include-secrets",
        action="store_true",
        help="Include files that look like credentials (.env, private keys, etc.). "
        "Excluded by default; use with care.",
    )
    parser.add_argument(
        "--stats",
        action="store_true",
        help="Print packing summary statistics to stderr.",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=0,
        metavar="N",
        help="Print the top N largest files by estimated tokens to stderr.",
    )
    parser.add_argument(
        "-c",
        "--copy",
        action="store_true",
        help="Copy the packed output to the system clipboard.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def _copy_to_clipboard(text: str) -> bool:
    """Copy text to the system clipboard using platform utilities."""
    if sys.platform == "win32":
        candidates = [["clip"]]
    elif sys.platform == "darwin":
        candidates = [["pbcopy"]]
    else:
        candidates = [
            ["wl-copy"],
            ["xclip", "-selection", "clipboard"],
            ["xsel", "--clipboard", "--input"],
        ]

    for cmd in candidates:
        if shutil.which(cmd[0]):
            try:
                subprocess.run(cmd, input=text.encode("utf-8"), check=True)
                return True
            except subprocess.SubprocessError:
                return False
    return False


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint returning process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.max_tokens is not None and args.max_tokens < 0:
        parser.error("--max-tokens must be non-negative")
    if args.max_file_bytes < 0:
        parser.error("--max-file-bytes must be non-negative")
    if args.top < 0:
        parser.error("--top must be non-negative")

    options = PackOptions(
        output_format=args.format,
        include=tuple(args.include),
        exclude=tuple(args.exclude),
        use_gitignore=not args.no_gitignore,
        skip_lockfiles=args.skip_lockfiles,
        include_secrets=args.include_secrets,
        max_file_bytes=args.max_file_bytes,
        max_tokens=args.max_tokens,
        line_numbers=args.line_numbers,
    )

    if args.include_secrets:
        print(
            "ctxpack: warning: --include-secrets is on; credential files "
            "(.env, private keys, etc.) may be included in the output",
            file=sys.stderr,
        )

    try:
        result = pack_directory(args.path, options=options)
    except NotADirectoryError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    rendered = result.format(
        output_format=options.output_format,
        line_numbers=options.line_numbers,
    )

    if args.output == "-":
        sys.stdout.write(rendered)
    else:
        out_path = Path(args.output)
        out_path.write_text(rendered, encoding="utf-8")

    if args.copy:
        if _copy_to_clipboard(rendered):
            print("ctxpack: copied output to clipboard", file=sys.stderr)
        else:
            print("ctxpack: warning: no clipboard utility found", file=sys.stderr)

    if args.stats or args.output != "-":
        print(
            f"ctxpack: {len(result.files)} files, ~{result.total_tokens} tokens "
            f"(skipped: {result.skipped_binary} binary, "
            f"{result.skipped_too_large} too large, "
            f"{result.skipped_budget} over budget, "
            f"{result.skipped_secrets} secret)",
            file=sys.stderr,
        )

    if args.top > 0 and result.files:
        top_files = sorted(result.files, key=lambda f: f.estimated_tokens, reverse=True)[: args.top]
        print(f"ctxpack: top {len(top_files)} files by tokens:", file=sys.stderr)
        for item in top_files:
            print(f"  ~{item.estimated_tokens:>6} tokens  {item.path}", file=sys.stderr)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
