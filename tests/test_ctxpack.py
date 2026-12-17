"""Unit tests for ctxpack."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ctxpack import PackOptions, pack_directory
from ctxpack.cli import main


class CtxpackTests(unittest.TestCase):
    """Test suite for directory packing, filtering, formatting, and CLI."""

    def test_respects_gitignore_and_negation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".gitignore").write_text("*.log\n!keep.log\nsecret/\n", encoding="utf-8")
            (root / "app.py").write_text("print('hello')\n", encoding="utf-8")
            (root / "debug.log").write_text("noise\n", encoding="utf-8")
            (root / "keep.log").write_text("important\n", encoding="utf-8")
            (root / "secret").mkdir()
            (root / "secret" / "keys.txt").write_text("top-secret\n", encoding="utf-8")

            result = pack_directory(root)
            paths = [f.path for f in result.files]
            self.assertEqual(paths, [".gitignore", "app.py", "keep.log"])

    def test_respects_nested_gitignore(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".gitignore").write_text("*.tmp\n", encoding="utf-8")
            (root / "app.py").write_text("print('hello')\n", encoding="utf-8")
            (root / "a.tmp").write_text("noise\n", encoding="utf-8")
            (root / "d.log").write_text("not covered by the nested file\n", encoding="utf-8")
            sub = root / "sub"
            sub.mkdir()
            (sub / ".gitignore").write_text("*.log\n!keep.tmp\n", encoding="utf-8")
            (sub / "b.log").write_text("noise\n", encoding="utf-8")
            (sub / "keep.tmp").write_text("important\n", encoding="utf-8")
            (sub / "c.tmp").write_text("still ignored by the root file\n", encoding="utf-8")

            result = pack_directory(root)
            paths = [f.path for f in result.files]
            # sub/.gitignore only applies below sub/ (*.log there, not
            # d.log at the root) and re-includes keep.tmp over the root
            # rule; c.tmp stays ignored by the root file.
            self.assertEqual(
                paths,
                [".gitignore", "app.py", "d.log", "sub/.gitignore", "sub/keep.tmp"],
            )

    def test_skips_binary_and_large_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ok.txt").write_text("hello world\n", encoding="utf-8")
            (root / "image.bin").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00")
            (root / "huge.txt").write_text("x" * 200, encoding="utf-8")

            result = pack_directory(root, PackOptions(max_file_bytes=50))
            self.assertEqual([f.path for f in result.files], ["ok.txt"])
            self.assertEqual(result.skipped_binary, 1)
            self.assertEqual(result.skipped_too_large, 1)

    def test_include_exclude_and_token_budget(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.py").write_text("a" * 40, encoding="utf-8")  # ~10 tokens
            (root / "b.py").write_text("b" * 40, encoding="utf-8")  # ~10 tokens
            (root / "c.md").write_text("c" * 40, encoding="utf-8")

            result = pack_directory(
                root,
                PackOptions(include=("*.py",), max_tokens=15),
            )
            self.assertEqual([f.path for f in result.files], ["a.py"])
            self.assertEqual(result.skipped_budget, 1)

    def test_formats_markdown_xml_and_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "src" / "main.py").write_text("def hi():\n    return 1\n", encoding="utf-8")

            result = pack_directory(root)

            md = result.format("markdown", line_numbers=True)
            self.assertIn("### `src/main.py`", md)
            self.assertIn("1 | def hi():", md)
            self.assertIn("```python", md)

            xml = result.format("xml", line_numbers=False)
            self.assertIn('<file path="src/main.py" language="python"', xml)
            self.assertIn("return 1", xml)

            parsed = json.loads(result.format("json"))
            self.assertEqual(parsed["summary"]["files"], 1)
            self.assertEqual(parsed["files"][0]["path"], "src/main.py")

    def test_cli_writes_output_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "hello.py").write_text("x = 42\n", encoding="utf-8")
            out_file = root / "bundle.md"

            with patch("sys.stderr"):
                code = main([str(root), "-o", str(out_file), "--stats"])

            self.assertEqual(code, 0)
            content = out_file.read_text(encoding="utf-8")
            self.assertIn("hello.py", content)
            self.assertIn("x = 42", content)

    def test_cli_nonexistent_directory_returns_2(self) -> None:
        with patch("sys.stderr"):
            code = main(["/definitely/does/not/exist/ctxpack-test"])
        self.assertEqual(code, 2)

    def test_cli_top_prints_largest_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "small.py").write_text("a = 1\n", encoding="utf-8")
            (root / "large.py").write_text("x = 1\n" * 50, encoding="utf-8")
            out_file = root / "bundle.md"
            err = io.StringIO()

            with patch("sys.stderr", err):
                code = main([str(root), "-o", str(out_file), "--top", "1"])

            self.assertEqual(code, 0)
            stderr_text = err.getvalue()
            self.assertIn("top 1 files by tokens", stderr_text)
            self.assertIn("large.py", stderr_text)

    def test_cli_copy_invokes_clipboard_helper(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "hello.py").write_text("x = 1\n", encoding="utf-8")
            out_file = root / "bundle.md"
            err = io.StringIO()

            with patch("ctxpack.cli._copy_to_clipboard", return_value=True) as mock_copy, patch(
                "sys.stderr", err
            ):
                code = main([str(root), "-o", str(out_file), "--copy"])

            self.assertEqual(code, 0)
            mock_copy.assert_called_once()
            self.assertIn("copied output to clipboard", err.getvalue())

    def test_respects_ctxpackignore_and_skip_lockfiles(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".ctxpackignore").write_text("*.snap\ndocs/\n", encoding="utf-8")
            (root / "app.py").write_text("print('ok')\n", encoding="utf-8")
            (root / "ui.snap").write_text("snapshot\n", encoding="utf-8")
            (root / "package-lock.json").write_text("{}\n", encoding="utf-8")
            (root / "docs").mkdir()
            (root / "docs" / "guide.md").write_text("# Guide\n", encoding="utf-8")

            result = pack_directory(root, PackOptions(skip_lockfiles=True))
            paths = [f.path for f in result.files]
            self.assertEqual(paths, [".ctxpackignore", "app.py"])


    def test_secrets_excluded_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app.py").write_text("print('ok')\n", encoding="utf-8")
            (root / ".env").write_text("API_KEY=super-secret\n", encoding="utf-8")
            (root / ".env.example").write_text("API_KEY=\n", encoding="utf-8")
            (root / "deploy.pem").write_text("-----BEGIN KEY-----\n", encoding="utf-8")
            (root / "secrets").mkdir()
            (root / "secrets" / "prod.txt").write_text("hidden\n", encoding="utf-8")

            result = pack_directory(root)
            paths = [f.path for f in result.files]
            self.assertEqual(paths, [".env.example", "app.py"])
            self.assertEqual(result.skipped_secrets, 3)

    def test_include_secrets_opt_in(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".env").write_text("API_KEY=super-secret\n", encoding="utf-8")

            result = pack_directory(root, PackOptions(include_secrets=True))
            self.assertEqual([f.path for f in result.files], [".env"])
            self.assertEqual(result.skipped_secrets, 0)

    def test_gitignore_negation_cannot_reinclude_secret(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".gitignore").write_text("!.env\n", encoding="utf-8")
            (root / ".env").write_text("API_KEY=super-secret\n", encoding="utf-8")
            (root / "app.py").write_text("print('ok')\n", encoding="utf-8")

            result = pack_directory(root, PackOptions(include=(".env", "app.py")))
            self.assertEqual([f.path for f in result.files], ["app.py"])
            self.assertEqual(result.skipped_secrets, 1)

    def test_cli_include_secrets_warns_and_stats_count_secrets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".env").write_text("API_KEY=super-secret\n", encoding="utf-8")
            (root / "app.py").write_text("print('ok')\n", encoding="utf-8")
            out_file = root / "bundle.md"
            err = io.StringIO()

            with patch("sys.stderr", err):
                code = main([str(root), "-o", str(out_file), "--stats"])

            self.assertEqual(code, 0)
            self.assertIn("1 secret", err.getvalue())
            self.assertNotIn("super-secret", out_file.read_text(encoding="utf-8"))

            err = io.StringIO()
            with patch("sys.stderr", err):
                code = main(
                    [str(root), "-o", str(out_file), "--include-secrets"]
                )
            self.assertEqual(code, 0)
            self.assertIn("warning: --include-secrets", err.getvalue())


if __name__ == "__main__":
    unittest.main()
