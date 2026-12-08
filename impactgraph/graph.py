"""Load an extracted CodeGraph into a persistent Relate store.

Relate runs embedded, in the same process: no server, no sign-up, no API key.
The store is a single `.rl` file, so it can be committed to a repo, shipped
with a project, and inspected by anyone with the Relate CLI or this package.
"""

from __future__ import annotations

import os

import relate

from .extract import CodeGraph

NODE_PROPS = ("name", "qname", "file", "line", "doc")


def build_store(graph: CodeGraph, store_path: str) -> str:
    """Write *graph* into a fresh Relate store at *store_path* (single file)."""
    if os.path.exists(store_path):
        os.remove(store_path)
    os.makedirs(os.path.dirname(os.path.abspath(store_path)), exist_ok=True)
    db = relate.connect(store_path)
    for node in graph.nodes.values():
        props = {k: getattr(node, k) for k in NODE_PROPS}
        db.execute(
            f"CREATE (n:{node.label} {{name: $name, qname: $qname, file: $file, "
            "line: $line, doc: $doc})",
            props,
        )
    for edge in graph.edges:
        db.execute(
            f"MATCH (a {{qname: $src}}), (b {{qname: $dst}}) "
            f"CREATE (a)-[:{edge.kind}]->(b)",
            {"src": edge.src, "dst": edge.dst},
        )
    return store_path


def open_store(store_path: str):
    """Open an existing Relate store (read/write; Relate is single-process)."""
    if not os.path.exists(store_path):
        raise FileNotFoundError(
            f"Relate store not found: {store_path}. "
            "Build one first: python -m impactgraph.cli build <source-dir> --store <path>"
        )
    return relate.connect(store_path)


def store_stats(db) -> dict[str, int]:
    out: dict[str, int] = {}
    for label in ("File", "Module", "Class", "Function"):
        rows = list(db.execute(f"MATCH (n:{label}) RETURN count(n) AS n"))
        out[label] = rows[0]["n"]
    for kind in ("DEFINES", "CONTAINS", "IMPORTS", "CALLS", "INHERITS"):
        rows = list(db.execute(f"MATCH ()-[r:{kind}]->() RETURN count(r) AS n"))
        out[kind] = rows[0]["n"]
    return out
