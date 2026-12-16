# ctxpack

Pack any codebase or directory into clean, token-budgeted **Markdown**, **XML**, or **JSON** context for LLMs—with zero runtime dependencies.

## Features

- **Zero dependencies**: Pure Python 3.9+ standard library.
- **`.gitignore` & `.ctxpackignore`-aware**: Automatically respects `.gitignore` and `.ctxpackignore` rules (including `!` negation) plus common build/cache directories and optional `--skip-lockfiles`.
- **Binary & size safe**: Skips binary files and oversized files (`--max-file-bytes`).
- **Token budgeting**: Cap output size with `--max-tokens` and inspect summary stats with `--stats`.
- **Multiple formats**: Output `markdown` (with fenced code blocks), `xml`, or `json`.
- **Library + CLI**: Use `ctxpack` from the terminal or import `pack_directory` in Python.

## Installation

```bash
pip install git+https://github.com/syedaamish11/ctxpack.git
```

Or install from a local clone:

```bash
pip install .
```

Or run directly without installing:

```bash
python -m ctxpack /path/to/repo --stats
```

## Quick Start

Pack the current directory into Markdown on stdout:

```bash
ctxpack .
```

Pack only Python files into `context.md` with line numbers and a 30,000-token budget:

```bash
ctxpack . -i "*.py" --line-numbers --max-tokens 30000 -o context.md
```

Copy the packed output directly to your clipboard and inspect the top 5 largest files by tokens:

```bash
ctxpack . --copy --top 5
```

Export structured JSON or XML:

```bash
ctxpack . --format json -o context.json
ctxpack . --format xml -o context.xml
```

## Python API

```python
from ctxpack import PackOptions, pack_directory

result = pack_directory(
    ".",
    PackOptions(include=("*.py", "*.md"), max_tokens=20000),
)
print(result.render_tree())
print(result.format("markdown", line_numbers=True))
```

## Development

Run the test suite:

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

## License

MIT — see [LICENSE](LICENSE).
