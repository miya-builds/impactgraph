"""ImpactGraph command line.

    python -m impactgraph.cli build  <source-dir> --store shop.rl
    python -m impactgraph.cli stats  --store shop.rl
    python -m impactgraph.cli impact <symbol>     --store shop.rl
    python -m impactgraph.cli path   <a> <b>      --store shop.rl
    python -m impactgraph.cli search <text>       --store shop.rl

Every command prints human-readable text, or JSON with --json.
"""

from __future__ import annotations

import argparse
import json
import sys

from . import extract, graph, queries

DEFAULT_STORE = "impact.rl"


def _print_json(obj) -> None:
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def cmd_build(args) -> int:
    code = extract.extract(args.source)
    graph.build_store(code, args.store)
    stats = code.stats()
    print(f"Extracted {args.source} -> Relate store {args.store}")
    for key in ("File", "Module", "Class", "Function",
                "DEFINES", "CONTAINS", "IMPORTS", "CALLS", "INHERITS"):
        if key in stats:
            print(f"  {key:<9} {stats[key]}")
    return 0


def cmd_stats(args) -> int:
    db = graph.open_store(args.store)
    stats = graph.store_stats(db)
    if args.json:
        _print_json(stats)
    else:
        for key, value in stats.items():
            print(f"{key:<9} {value}")
    return 0


def cmd_impact(args) -> int:
    db = graph.open_store(args.store)
    result = queries.impact_of(db, args.symbol, max_depth=args.depth)
    if args.json:
        _print_json(result)
        return 0
    if not result["found"]:
        print(f"Symbol not found: {args.symbol}")
        return 1
    if result["ambiguous_matches"]:
        print(f"(name matched several symbols; using {result['symbol']}: "
              f"{', '.join(result['ambiguous_matches'])})")
    print(f"Impact of changing {result['symbol']}: "
          f"{result['total']} symbol(s) can be affected "
          f"(max depth {result['max_depth_reached']})")
    by_depth: dict[int, list[dict]] = {}
    for row in result["affected"]:
        by_depth.setdefault(row["depth"], []).append(row)
    for depth in sorted(by_depth):
        print(f"  depth {depth}:")
        for row in by_depth[depth]:
            print(f"    {row['qname']}  ({row['kind']}, {row['file']})")
    return 0


def cmd_path(args) -> int:
    db = graph.open_store(args.store)
    result = queries.path_between(db, args.a, args.b)
    if args.json:
        _print_json(result)
        return 0
    if not result["found"]:
        print(f"No dependency path between {args.a} and {args.b} "
              f"({result.get('reason', '')})")
        return 1
    nodes, edges = result["nodes"], result["edges"]
    if result["direction"] == "reverse":
        nodes, edges = nodes[::-1], edges[::-1]
    parts: list[str] = []
    for i, node in enumerate(nodes):
        parts.append(node)
        if i < len(edges):
            parts.append(f"-[{edges[i]}]->")
    print(" ".join(parts))
    return 0


def cmd_search(args) -> int:
    db = graph.open_store(args.store)
    result = queries.search_symbols(db, args.query)
    if args.json:
        _print_json(result)
        return 0
    print(f"{result['total']} symbol(s) matching '{args.query}':")
    for row in result["results"]:
        print(f"  {row['qname']}  ({row['kind']}, {row['file']}:{row['line']}) "
              f"depends_on={row['depends_on']} depended_on_by={row['depended_on_by']}")
        if row["doc"]:
            print(f"      {row['doc']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="impactgraph", description=__doc__)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--store", default=DEFAULT_STORE,
                        help=f"Relate store path (default: {DEFAULT_STORE})")
    common.add_argument("--json", action="store_true", help="print JSON")
    sub = parser.add_subparsers(dest="command", required=True)

    p_build = sub.add_parser("build", parents=[common],
                             help="extract a codebase into a Relate store")
    p_build.add_argument("source", help="source directory to analyse")
    p_build.set_defaults(func=cmd_build)

    p_stats = sub.add_parser("stats", parents=[common],
                             help="node/edge counts of a store")
    p_stats.set_defaults(func=cmd_stats)

    p_impact = sub.add_parser("impact", parents=[common],
                              help="what breaks if this symbol changes")
    p_impact.add_argument("symbol", help="qualified name or simple name")
    p_impact.add_argument("--depth", type=int, default=queries.MAX_DEPTH)
    p_impact.set_defaults(func=cmd_impact)

    p_path = sub.add_parser("path", parents=[common],
                            help="shortest dependency path between symbols")
    p_path.add_argument("a")
    p_path.add_argument("b")
    p_path.set_defaults(func=cmd_path)

    p_search = sub.add_parser("search", parents=[common],
                              help="search symbols by name/docstring")
    p_search.add_argument("query")
    p_search.set_defaults(func=cmd_search)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
