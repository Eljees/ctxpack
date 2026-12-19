"""List files changed in git, for ``ctxpack --changed``.

The changed set is staged + unstaged modifications plus untracked files,
as reported by ``git status``. This module only answers "which files
changed"; every other ctxpack filter (ignore rules, secret exclusions,
size and token budgets) still applies on top in the packer, so
``--changed`` can never become a back door around the secret-safe
default.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import List


class GitError(RuntimeError):
    """Raised when the changed-file list cannot be obtained from git."""


def _run_git(root: Path, *args: str) -> bytes:
    """Run git in root, returning stdout bytes or raising GitError."""
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            check=False,
        )
    except FileNotFoundError as exc:
        raise GitError(
            "--changed requires git, but no git executable was found on PATH"
        ) from exc
    except OSError as exc:
        raise GitError(f"could not run git: {exc}") from exc
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", errors="replace").strip()
        raise GitError(detail or f"git {' '.join(args)} failed")
    return proc.stdout


def changed_files(root: str | Path) -> List[Path]:
    """Return changed files under root, as paths relative to root.

    Includes staged and unstaged modifications and untracked files.
    Deleted files are skipped (their content is gone), renames are
    reported under the new name, and changes outside ``root`` (when
    packing a subdirectory of a repository) are dropped.

    Raises GitError if root is not inside a git repository or git is
    unavailable.
    """
    root_path = Path(root).resolve()
    if not root_path.is_dir():
        raise GitError(f"Not a directory: {root_path}")

    try:
        toplevel_raw = _run_git(root_path, "rev-parse", "--show-toplevel")
    except GitError as exc:
        raise GitError(
            f"--changed requires a git repository: {root_path} "
            f"is not inside one ({exc})"
        ) from exc
    toplevel = Path(os.fsdecode(toplevel_raw.strip())).resolve()

    # -z: NUL-separated, unquoted paths (spaces/unicode survive verbatim).
    # --untracked-files=all: expand untracked directories into their
    # files instead of collapsing them to "dir/".
    status_raw = _run_git(
        toplevel,
        "status",
        "--porcelain=v1",
        "-z",
        "--untracked-files=all",
    )

    changed: List[Path] = []
    tokens = status_raw.split(b"\0")
    index = 0
    while index < len(tokens):
        entry = tokens[index]
        index += 1
        if len(entry) < 4:
            continue
        status = entry[:2].decode("ascii", errors="replace")
        # Porcelain v1 -z rename/copy format: "R  new\0old\0" — the
        # following token is the original path; keep only the new one.
        if "R" in status or "C" in status:
            index += 1  # skip the original-path token
        if "D" in status:
            continue  # deleted: nothing left to pack
        rel_to_repo = Path(os.fsdecode(entry[3:]))
        absolute = (toplevel / rel_to_repo).resolve()
        try:
            rel_to_root = absolute.relative_to(root_path)
        except ValueError:
            continue  # changed, but outside the packed directory
        if absolute.is_file():
            changed.append(rel_to_root)

    return sorted(set(changed))
