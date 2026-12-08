"""The three questions ImpactGraph answers, as Cypher over Relate.

These are the same operations the MCP server exposes to coding agents:
the graph traversal *is* the product. A flat index or a grep cannot answer
"what breaks, transitively, if I change this function" — a graph can.
"""

from __future__ import annotations

# Dependency edges, in the direction "depends on / calls / is built from".
DEP_EDGES = "CALLS|IMPORTS|INHERITS"
MAX_DEPTH = 10


def resolve_symbol(db, symbol: str) -> list[dict]:
    """Find nodes by exact qname, or by simple name when no qname matches."""
    rows = list(
        db.execute(
            "MATCH (n) WHERE n.qname = $s AND (n:Function OR n:Class OR n:Module) "
            "RETURN labels(n)[0] AS kind, n.qname AS qname, n.name AS name, "
            "n.file AS file, n.line AS line",
            {"s": symbol},
        )
    )
    if rows:
        return rows
    return list(
        db.execute(
            "MATCH (n) WHERE n.name = $s AND (n:Function OR n:Class OR n:Module) "
            "RETURN labels(n)[0] AS kind, n.qname AS qname, n.name AS name, "
            "n.file AS file, n.line AS line ORDER BY qname",
            {"s": symbol},
        )
    )


def impact_of(db, symbol: str, max_depth: int = MAX_DEPTH) -> dict:
    """Everything that transitively depends on *symbol* — i.e. what can break.

    Walks CALLS / IMPORTS / INHERITS edges backwards from the target and
    reports each affected symbol once, with its minimum distance.
    """
    targets = resolve_symbol(db, symbol)
    if not targets:
        return {"symbol": symbol, "found": False, "affected": []}
    target = targets[0]["qname"]
    rows = list(
        db.execute(
            f"MATCH p = (t {{qname: $q}})<-[:{DEP_EDGES}*1..{int(max_depth)}]-(other) "
            "WHERE other:Function OR other:Class OR other:Module "
            "RETURN other.qname AS qname, labels(other)[0] AS kind, "
            "other.file AS file, min(length(p)) AS depth "
            "ORDER BY depth, qname",
            {"q": target},
        )
    )
    affected: dict[str, dict] = {}
    for row in rows:
        affected.setdefault(row["qname"], row)
    return {
        "symbol": target,
        "found": True,
        "ambiguous_matches": [t["qname"] for t in targets] if len(targets) > 1 else [],
        "affected": sorted(affected.values(), key=lambda r: (r["depth"], r["qname"])),
        "total": len(affected),
        "max_depth_reached": max((r["depth"] for r in affected.values()), default=0),
    }


def path_between(db, a: str, b: str) -> dict:
    """The shortest dependency chain between two symbols, with edge types."""
    ta, tb = resolve_symbol(db, a), resolve_symbol(db, b)
    if not ta or not tb:
        return {"found": False, "a": a, "b": b,
                "reason": "symbol not found" if not ta or not tb else ""}
    qa, qb = ta[0]["qname"], tb[0]["qname"]
    for src, dst, direction in ((qa, qb, "forward"), (qb, qa, "reverse")):
        rows = list(
            db.execute(
                f"MATCH p = shortestPath((x {{qname: $s}})-[:{DEP_EDGES}|CONTAINS*1..12]->"
                "(y {qname: $d})) "
                "RETURN [n IN nodes(p) | n.qname] AS nodes, "
                "[r IN relationships(p) | type(r)] AS edges",
                {"s": src, "d": dst},
            )
        )
        if rows:
            return {"found": True, "a": qa, "b": qb, "direction": direction,
                    "nodes": rows[0]["nodes"], "edges": rows[0]["edges"]}
    return {"found": False, "a": qa, "b": qb, "reason": "no dependency path"}


def search_symbols(db, query: str, limit: int = 20) -> dict:
    """Text search over names/docstrings, enriched with graph neighbourhood.

    A plain text hit list is what grep gives you. ImpactGraph adds, for each
    hit, how connected the symbol is (in/out degree over dependency edges) so
    an agent can tell a leaf helper from a load-bearing hub.
    """
    rows = list(
        db.execute(
            "MATCH (n) WHERE (n:Function OR n:Class OR n:Module) AND "
            "(toLower(n.qname) CONTAINS toLower($q) OR toLower(n.doc) CONTAINS toLower($q)) "
            "RETURN labels(n)[0] AS kind, n.qname AS qname, n.file AS file, "
            "n.line AS line, n.doc AS doc ORDER BY qname LIMIT $lim",
            {"q": query, "lim": int(limit)},
        )
    )
    results = []
    for row in rows:
        deg = list(
            db.execute(
                f"MATCH (n {{qname: $q}}) OPTIONAL MATCH (n)-[ro:{DEP_EDGES}]->() "
                f"OPTIONAL MATCH (n)<-[ri:{DEP_EDGES}]-() "
                "RETURN count(DISTINCT ro) AS out_degree, count(DISTINCT ri) AS in_degree",
                {"q": row["qname"]},
            )
        )[0]
        results.append({**row, "depends_on": deg["out_degree"],
                        "depended_on_by": deg["in_degree"]})
    return {"query": query, "results": results, "total": len(results)}
