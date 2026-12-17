# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]

### Added
- Nested `.gitignore` files are now read, not just the root one. Each file's
  rules are scoped to its own directory (patterns are relative to it) and
  deeper files take precedence over shallower ones, including `!` negation,
  matching git. `.ctxpackignore` stays root-only.

## [0.2.0] - 2026-12-17

### Added
- Secret-safe defaults: `.env` files, private keys, credential files, and
  `secrets/` directories are excluded even when they are not gitignored.
  `--include-secrets` (or `include_secrets=True`) opts back in explicitly,
  and skipped secret files are counted in `--stats` and the JSON summary.
- Automatic `.ctxpackignore` support for excluding LLM-noisy files without modifying `.gitignore`.
- `--skip-lockfiles` CLI flag (and `skip_lockfiles` option) to skip common package-manager lockfiles.
- Issue templates, `SECURITY.md`, and an expanded contributing guide.

### Changed
- Minimum supported Python is now 3.10, matching the CI matrix.

## [0.1.0] - 2026-12-15

### Added
- Zero-dependency Python 3.9+ CLI (`ctxpack`) and library (`pack_directory`, `PackOptions`, `PackResult`).
- `.gitignore`-aware traversal with `!` negation, directory-only rules, and sensible default ignores.
- Binary file detection, `--max-file-bytes`, and `--max-tokens` budgeting.
- Output formats: `markdown` (with ASCII tree and fenced code blocks), `xml`, and `json`.
- `--line-numbers`, `--stats`, `--top N` largest-files breakdown, and `--copy` clipboard support.
- GitHub Actions CI matrix across `ubuntu-latest` and `windows-latest` (Python 3.10–3.13).
