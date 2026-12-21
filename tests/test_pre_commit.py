"""Tests for the pre-commit token-budget checker."""

from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ctxpack.check import main


class TokenBudgetCheckTests(unittest.TestCase):
    def test_check_passes_within_budget(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app.py").write_text("print('hello')\n", encoding="utf-8")
            err = io.StringIO()

            with patch("sys.stderr", err):
                code = main(["--max-tokens", "100", str(root)])

            self.assertEqual(code, 0)
            self.assertIn("Estimated context tokens:", err.getvalue())
            self.assertNotIn("Context token budget exceeded", err.getvalue())

    def test_check_fails_when_uncapped_pack_exceeds_budget(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ctxpack.toml").write_text("max-tokens = 0\n", encoding="utf-8")
            (root / "app.py").write_text("x" * 40, encoding="utf-8")
            (root / ".env").write_text("secret-value", encoding="utf-8")
            err = io.StringIO()

            with patch("sys.stderr", err):
                code = main(["--max-tokens", "0", str(root)])

            self.assertEqual(code, 1)
            self.assertIn("Context token budget exceeded", err.getvalue())
            self.assertRegex(err.getvalue(), r"Estimated context tokens: [1-9]\d* / 0")
            self.assertNotIn("secret-value", err.getvalue())


if __name__ == "__main__":
    unittest.main()
