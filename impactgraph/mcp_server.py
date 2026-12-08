"""ImpactGraph MCP server (stdio transport).

Exposes the Relate-backed queries as MCP tools so a coding agent can ask
"what breaks if I change this?" *before* it edits code:

  - impact_of(symbol)      transitive dependents of a symbol, with depth
  - path_between(a, b)     shortest dependency chain between two symbols
  - search_symbols(query)  text search enriched with graph neighbourhood

The server is implemented directly on the MCP JSON-RPC protocol using only
the Python standard library plus Relate — no extra dependencies, no API
keys, no network. Point any MCP client at:

    python -m impactgraph.mcp_server --store path/to/store.rl
"""

from __future__ import annotations

import argparse
import json
import sys

from . import graph, queries

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "impactgraph", "version": "0.1.0"}

TOOLS = [
    {
        "name": "impact_of",
        "description": (
            "Change-impact analysis: list every symbol that transitively "
            "depends on the given symbol (via CALLS / IMPORTS / INHERITS), "
            "with the minimum dependency depth. Use before editing a "
            "function, class or module to see what can break."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "symbol": {"type": "string",
                           "description": "Qualified name (shop.pricing.apply_discount) or simple name"},
                "max_depth": {"type": "integer", "default": 10},
            },
            "required": ["symbol"],
        },
    },
    {
        "name": "path_between",
        "description": (
            "Shortest dependency path between two symbols, with the edge "
            "type of each hop — explains *how* one symbol reaches another."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "a": {"type": "string"},
                "b": {"type": "string"},
            },
            "required": ["a", "b"],
        },
    },
    {
        "name": "search_symbols",
        "description": (
            "Search symbols by name or docstring text. Each hit is enriched "
            "with its dependency degree (depends_on / depended_on_by) so "
            "load-bearing hubs stand out from leaf helpers."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "limit": {"type": "integer", "default": 20},
            },
            "required": ["query"],
        },
    },
]


class McpServer:
    def __init__(self, store_path: str) -> None:
        self.db = graph.open_store(store_path)

    def call_tool(self, name: str, arguments: dict) -> dict:
        if name == "impact_of":
            result = queries.impact_of(
                self.db, arguments["symbol"],
                max_depth=int(arguments.get("max_depth", 10)))
        elif name == "path_between":
            result = queries.path_between(self.db, arguments["a"], arguments["b"])
        elif name == "search_symbols":
            result = queries.search_symbols(
                self.db, arguments["query"],
                limit=int(arguments.get("limit", 20)))
        else:
            raise ValueError(f"unknown tool: {name}")
        return {"content": [{"type": "text",
                             "text": json.dumps(result, indent=2, ensure_ascii=False)}]}

    def handle(self, message: dict) -> dict | None:
        method = message.get("method", "")
        msg_id = message.get("id")
        if method == "initialize":
            return self._reply(msg_id, {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            })
        if method in ("notifications/initialized", "notifications/cancelled"):
            return None
        if method == "ping":
            return self._reply(msg_id, {})
        if method == "tools/list":
            return self._reply(msg_id, {"tools": TOOLS})
        if method == "tools/call":
            params = message.get("params", {})
            try:
                result = self.call_tool(params.get("name", ""),
                                        params.get("arguments", {}))
            except Exception as exc:  # surface as a tool error, not a crash
                result = {"content": [{"type": "text", "text": f"Error: {exc}"}],
                          "isError": True}
            return self._reply(msg_id, result)
        if msg_id is not None:
            return {"jsonrpc": "2.0", "id": msg_id,
                    "error": {"code": -32601, "message": f"method not found: {method}"}}
        return None

    @staticmethod
    def _reply(msg_id, result: dict) -> dict:
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="impactgraph-mcp")
    parser.add_argument("--store", default="impact.rl",
                        help="Relate store path (default: impact.rl)")
    args = parser.parse_args(argv)
    server = McpServer(args.store)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            continue
        response = server.handle(message)
        if response is not None:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
