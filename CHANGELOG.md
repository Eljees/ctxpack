# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]

### Added
- Automatic `.ctxpackignore` support for excluding LLM-noisy files without modifying `.gitignore`.
- `--skip-lockfiles` CLI flag (and `skip_lockfiles` option) to skip common package-manager lockfiles.

## [0.1.0] - 2026-12-15

### Added
- Zero-dependency Python 3.9+ CLI (`ctxpack`) and library (`pack_directory`, `PackOptions`, `PackResult`).
- `.gitignore`-aware traversal with `!` negation, directory-only rules, and sensible default ignores.
- Binary file detection, `--max-file-bytes`, and `--max-tokens` budgeting.
- Output formats: `markdown` (with ASCII tree and fenced code blocks), `xml`, and `json`.
- `--line-numbers`, `--stats`, `--top N` largest-files breakdown, and `--copy` clipboard support.
- GitHub Actions CI matrix across `ubuntu-latest` and `windows-latest` (Python 3.10–3.13).
