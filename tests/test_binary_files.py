"""Regression tests for binary-file handling."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree

from ctxpack import PackOptions, pack_directory


class BinaryFileTests(unittest.TestCase):
    def test_binary_file_excluded_from_all_formats(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "keep.txt").write_text("hello\n", encoding="utf-8")
            (root / "image.png").write_bytes(
                b"\x89PNG\r\n\x1a\n\x00binary-marker"
            )

            for fmt in ("markdown", "xml", "json"):
                with self.subTest(format=fmt):
                    result = pack_directory(root, PackOptions(format=fmt))
                    self.assertEqual(
                        [f.path for f in result.files], ["keep.txt"]
                    )
                    self.assertEqual(result.summary.skipped_binary, 1)
                    self.assertIn("hello", result.content)
                    self.assertNotIn("image.png", result.content)
                    self.assertNotIn("binary-marker", result.content)
                    if fmt == "xml":
                        ElementTree.fromstring(result.content)
                    if fmt == "json":
                        parsed = json.loads(result.content)
                        self.assertEqual(
                            parsed["files"][0]["path"], "keep.txt"
                        )


if __name__ == "__main__":
    unittest.main()

# Binary payloads must never leak into any packed format.
