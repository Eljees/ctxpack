"""Command-line interface for ctxpack."""

from __future__ import annotations

import argparse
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
        "--stats",
        action="store_true",
        help="Print packing summary statistics to stderr.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint returning process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.max_tokens is not None and args.max_tokens < 0:
        parser.error("--max-tokens must be non-negative")
    if args.max_file_bytes < 0:
        parser.error("--max-file-bytes must be non-negative")

    options = PackOptions(
        output_format=args.format,
        include=tuple(args.include),
        exclude=tuple(args.exclude),
        use_gitignore=not args.no_gitignore,
        max_file_bytes=args.max_file_bytes,
        max_tokens=args.max_tokens,
        line_numbers=args.line_numbers,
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

    if args.stats or args.output != "-":
        print(
            f"ctxpack: {len(result.files)} files, ~{result.total_tokens} tokens "
            f"(skipped: {result.skipped_binary} binary, "
            f"{result.skipped_too_large} too large, "
            f"{result.skipped_budget} over budget)",
            file=sys.stderr,
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
