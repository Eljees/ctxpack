"""Regression tests for binary-file handling."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree

from ctxpack import pack_directory


class BinaryFileTests(unittest.TestCase):
    def test_binary_file_excluded_from_all_formats(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "keep.txt").write_text("hello\n", encoding="utf-8")
            (root / "image.png").write_bytes(
                b"\x89PNG\r\n\x1a\n\x00binary-marker"
            )

            result = pack_directory(root)
            self.assertEqual([f.path for f in result.files], ["keep.txt"])
            self.assertEqual(result.summary.skipped_binary, 1)

            for fmt in ("markdown", "xml", "json"):
                with self.subTest(format=fmt):
                    content = result.format(fmt)
                    self.assertIn("hello", content)
                    self.assertNotIn("image.png", content)
                    self.assertNotIn("binary-marker", content)
                    if fmt == "xml":
                        ElementTree.fromstring(content)
                    if fmt == "json":
                        parsed = json.loads(content)
                        self.assertIn("keep.txt", json.dumps(parsed))


if __name__ == "__main__":
    unittest.main()
