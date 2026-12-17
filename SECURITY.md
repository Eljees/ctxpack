# Security Policy

ctxpack packs codebases into context that is usually shared with an LLM,
so accidentally including credentials is the main security risk this
project cares about. Secret-looking files (`.env`, private keys,
credential files, `secrets/` directories) are excluded by default; see
the Safety section of the README.

## Reporting a vulnerability

Please do not open a public issue for security problems — for example, a
way to make ctxpack include a secret file it should have excluded.

Instead, use GitHub's private vulnerability reporting on this repository
(Security tab → "Report a vulnerability"). If that is unavailable, open a
minimal public issue saying you have a security report and asking for a
private channel, without including the details.

Please include:

- The ctxpack version and Python version
- A minimal reproduction using fake credentials
- What you expected to be excluded and what was included instead

## Supported versions

Only the latest release receives security fixes.
