# Contributing to ctxpack

Contributions are welcome! Bug reports, feature ideas, docs fixes, and
code are all appreciated. Issues labelled `good first issue` are a good
place to start.

## Local Setup

1. Clone the repository and create a virtual environment:
   ```bash
   git clone https://github.com/syedaamish11/ctxpack.git
   cd ctxpack
   python -m venv .venv
   ```
2. Run the unit tests:
   ```bash
   PYTHONPATH=src python -m unittest discover -s tests -v
   ```
3. Try the CLI on this repo itself:
   ```bash
   PYTHONPATH=src python -m ctxpack . --stats --top 5 -o /tmp/context.md
   ```

## Making a Change

- Keep ctxpack zero-dependency: standard library only.
- Add or update tests for any behaviour change, especially around ignore
  rules and secret exclusions.
- Update the README and `CHANGELOG.md` (under "Unreleased") when users
  would notice the change.
- Open a pull request with a clear description of what changed and why,
  and make sure CI is green.

## Reporting Bugs and Security Issues

Use the issue templates for bugs and feature requests. For anything
security-related — especially ways secret files could leak into packed
output — follow [SECURITY.md](SECURITY.md) instead of opening a public
issue, and never paste real credentials into a report.
