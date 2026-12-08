"""MCP server smoke test: speak the real JSON-RPC protocol over stdio."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

from impactgraph import extract, graph

SHOP = os.path.join(os.path.dirname(__file__), "..", "examples", "shop")


class McpTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.store = os.path.join(cls.tmp.name, "shop.rl")
        graph.build_store(extract.extract(SHOP), cls.store)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def _roundtrip(self, messages):
        proc = subprocess.run(
            [sys.executable, "-m", "impactgraph.mcp_server", "--store", self.store],
            input="\n".join(json.dumps(m) for m in messages) + "\n",
            capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]

    def test_initialize_and_tools(self):
        replies = self._roundtrip([
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
             "params": {"name": "path_between",
                        "arguments": {"a": "main.run",
                                      "b": "shop.pricing.calculate_tax"}}},
        ])
        by_id = {r["id"]: r for r in replies}
        self.assertEqual(by_id[1]["result"]["serverInfo"]["name"], "impactgraph")
        names = [t["name"] for t in by_id[2]["result"]["tools"]]
        self.assertEqual(names, ["impact_of", "path_between", "search_symbols"])
        payload = json.loads(by_id[3]["result"]["content"][0]["text"])
        self.assertTrue(payload["found"])
        self.assertEqual(payload["nodes"][-1], "shop.pricing.calculate_tax")


if __name__ == "__main__":
    unittest.main()
