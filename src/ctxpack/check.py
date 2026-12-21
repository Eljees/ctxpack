"""Check whether a directory fits within an estimated token budget."""

from __future__ import annotations

import argparse
import sys
from typing import Sequence

from ctxpack.packer import PackOptions, pack_directory


def build_parser() -> argparse.ArgumentParser:
    """Create the token-budget checker argument parser."""
    parser = argparse.ArgumentParser(
        prog="ctxpack-check",
        description="Check a directory's estimated token count against a budget.",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        required=True,
        help="Maximum estimated token budget.",
    )
    parser.add_argument(
        "path",
        nargs="?",
        default=".",
        help="Target directory to check (default: current directory).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Return nonzero when the directory exceeds its token budget."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.max_tokens < 0:
        parser.error("--max-tokens must be non-negative")

    try:
        result = pack_directory(args.path, options=PackOptions())
    except NotADirectoryError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(
        f"Estimated context tokens: {result.total_tokens} / {args.max_tokens}",
        file=sys.stderr,
    )
    if result.total_tokens > args.max_tokens:
        print("Context token budget exceeded", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
