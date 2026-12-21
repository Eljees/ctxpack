"""Tests for the stdio MCP server."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from pathlib import Path

from ctxpack.mcp import serve


class McpServerTests(unittest.TestCase):
    def _send(self, *messages: dict) -> list[dict]:
        source = io.StringIO(
            "".join(json.dumps(message) + "\n" for message in messages)
        )
        output = io.StringIO()
        serve(source, output)
        return [json.loads(line) for line in output.getvalue().splitlines()]

    def test_initialize_and_list_tool(self) -> None:
        responses = self._send(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        )

        self.assertEqual(responses[0]["result"]["protocolVersion"], "2024-11-05")
        tool = responses[1]["result"]["tools"][0]
        self.assertEqual(tool["name"], "pack_directory")
        self.assertEqual(tool["inputSchema"]["required"], ["root"])
        self.assertNotIn("include_secrets", tool["inputSchema"]["properties"])

    def test_tool_uses_options_and_preserves_secret_exclusions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "wanted.py").write_text("print('wanted')\n", encoding="utf-8")
            (root / "skip.py").write_text("print('excluded')\n", encoding="utf-8")
            (root / "ignored.txt").write_text("not included\n", encoding="utf-8")
            (root / ".env").write_text("MCP_TEST_SECRET_VALUE", encoding="utf-8")
            responses = self._send(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {
                        "name": "pack_directory",
                        "arguments": {
                            "root": tmp,
                            "include": ["*.py"],
                            "exclude": ["skip.py"],
                            "max_tokens": 100,
                            "task": "wanted python file",
                        },
                    },
                }
            )

        result = responses[0]["result"]
        self.assertFalse(result["isError"])
        output = result["content"][0]["text"]
        self.assertIn("wanted.py", output)
        self.assertIn("print('wanted')", output)
        self.assertNotIn("skip.py", output)
        self.assertNotIn("ignored.txt", output)
        self.assertNotIn("MCP_TEST_SECRET_VALUE", output)

    def test_tool_reports_invalid_arguments_as_tool_error(self) -> None:
        responses = self._send(
            {
                "jsonrpc": "2.0",
                "id": "bad",
                "method": "tools/call",
                "params": {
                    "name": "pack_directory",
                    "arguments": {"root": ".", "max_tokens": -1},
                },
            }
        )
        result = responses[0]["result"]
        self.assertTrue(result["isError"])
        self.assertIn("non-negative integer", result["content"][0]["text"])

    def test_invalid_json_returns_parse_error(self) -> None:
        output = io.StringIO()
        serve(io.StringIO("{not-json}\n"), output)
        response = json.loads(output.getvalue())
        self.assertEqual(response["error"]["code"], -32700)


if __name__ == "__main__":
    unittest.main()
