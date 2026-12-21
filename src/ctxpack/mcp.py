"""Minimal stdio MCP server for ctxpack."""

from __future__ import annotations

import json
import sys
from typing import TextIO

from ctxpack import __version__
from ctxpack.packer import PackOptions, TaskError, pack_directory

_PROTOCOL_VERSION = "2024-11-05"
_TOOL = {
    "name": "pack_directory",
    "description": (
        "Pack a directory into Markdown context. Secret files are excluded "
        "by default; use include and exclude globs and a token budget as needed."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "root": {
                "type": "string",
                "description": "Directory to pack.",
            },
            "include": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Only include files matching these glob patterns.",
            },
            "exclude": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Exclude files matching these gitignore-style patterns.",
            },
            "max_tokens": {
                "type": "integer",
                "minimum": 0,
                "description": "Maximum estimated token budget.",
            },
            "task": {
                "type": "string",
                "description": "Rank files by relevance to this task.",
            },
        },
        "required": ["root"],
        "additionalProperties": False,
    },
}


def _tool_result(arguments: object) -> dict:
    if not isinstance(arguments, dict):
        raise ValueError("tool arguments must be an object")

    unknown = set(arguments) - {"root", "include", "exclude", "max_tokens", "task"}
    if unknown:
        raise ValueError(f"unknown argument(s): {', '.join(sorted(unknown))}")

    root = arguments.get("root")
    if not isinstance(root, str) or not root:
        raise ValueError("'root' must be a non-empty directory path")

    def patterns(name: str) -> tuple[str, ...]:
        value = arguments.get(name, [])
        if not isinstance(value, list) or not all(
            isinstance(pattern, str) for pattern in value
        ):
            raise ValueError(f"'{name}' must be an array of strings")
        return tuple(value)

    max_tokens = arguments.get("max_tokens")
    if max_tokens is not None and (
        type(max_tokens) is not int or max_tokens < 0
    ):
        raise ValueError("'max_tokens' must be a non-negative integer")

    task = arguments.get("task")
    if task is not None and not isinstance(task, str):
        raise ValueError("'task' must be a string")

    result = pack_directory(
        root,
        PackOptions(
            include=patterns("include"),
            exclude=patterns("exclude"),
            max_tokens=max_tokens,
            task=task,
        ),
    )
    return {
        "content": [
            {
                "type": "text",
                "text": result.format("markdown"),
            }
        ],
        "isError": False,
    }


def _handle_message(message: object) -> dict | None:
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return {
            "jsonrpc": "2.0",
            "id": None,
            "error": {"code": -32600, "message": "Invalid Request"},
        }

    method = message.get("method")
    if not isinstance(method, str):
        return {
            "jsonrpc": "2.0",
            "id": message.get("id"),
            "error": {"code": -32600, "message": "Invalid Request"},
        }

    has_id = "id" in message
    request_id = message.get("id")
    params = message.get("params", {})

    if method == "notifications/initialized" or (
        method.startswith("notifications/") and not has_id
    ):
        return None
    if not has_id:
        return None

    if method == "initialize":
        if not isinstance(params, dict):
            return _rpc_error(request_id, -32602, "Invalid params")
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {
                "protocolVersion": _PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "ctxpack", "version": __version__},
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": request_id, "result": {}}
    if method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {"tools": [_TOOL]},
        }
    if method == "tools/call":
        if not isinstance(params, dict) or params.get("name") != _TOOL["name"]:
            return _rpc_error(request_id, -32602, "Unknown tool or invalid params")
        try:
            result = _tool_result(params.get("arguments", {}))
        except (NotADirectoryError, OSError, TaskError, ValueError) as exc:
            result = {
                "content": [{"type": "text", "text": str(exc)}],
                "isError": True,
            }
        return {"jsonrpc": "2.0", "id": request_id, "result": result}

    return _rpc_error(request_id, -32601, "Method not found")


def _rpc_error(request_id: object, code: int, message: str) -> dict:
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "error": {"code": code, "message": message},
    }


def serve(reader: TextIO, writer: TextIO) -> None:
    """Read newline-delimited JSON-RPC messages and write MCP responses."""
    for line in reader:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            response = _rpc_error(None, -32700, "Parse error")
        else:
            response = _handle_message(message)
        if response is not None:
            writer.write(json.dumps(response, ensure_ascii=False) + "\n")
            writer.flush()


def main() -> None:
    """Run the MCP server over standard input and output."""
    serve(sys.stdin, sys.stdout)


if __name__ == "__main__":
    main()
