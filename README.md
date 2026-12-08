# ImpactGraph

**Know what breaks *before* you change it.**

ImpactGraph turns a Python codebase into a dependency graph stored in
[Relate](https://relatedb.ai) — Neo4j's embedded, agent-native graph
database — and exposes it to coding agents over MCP. When an agent is about
to edit a function, it can ask one question first:

> *"If I change `shop.pricing.calculate_tax`, what else can break?"*

…and get the transitive answer, with depths, in milliseconds. No server, no
sign-up, no API key: Relate runs in the same process as the agent's tools,
and the whole graph is a single file that travels with the repository.

## Who it is for

Developers who work with AI coding agents. Agents are fast at editing and
bad at knowing the blast radius of an edit. ImpactGraph is the agent's
memory of how the codebase is connected — queried through the graph,
not guessed from filenames.

## Quick start

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt        # the only dependency is relate-db

# 1. Ask the bundled example store a question (no build step needed)
python -m impactgraph.cli impact shop.pricing.calculate_tax --store examples/shop.rl

# 2. Build a graph from any Python codebase
python -m impactgraph.cli build path/to/your/code --store your.rl

# 3. Explore it
python -m impactgraph.cli path   main.run shop.pricing.calculate_tax --store examples/shop.rl
python -m impactgraph.cli search discount --store examples/shop.rl
python -m impactgraph.cli stats  --store examples/shop.rl
```

Expected output of step 1:

```
Impact of changing shop.pricing.calculate_tax: 5 symbol(s) can be affected (max depth 3)
  depth 1:
    shop.payments.charge  (Function, shop/payments.py)
    shop.pricing.apply_discount  (Function, shop/pricing.py)
  depth 2:
    shop.checkout.checkout  (Function, shop/checkout.py)
    shop.orders.create_order  (Function, shop/orders.py)
  depth 3:
    main.run  (Function, main.py)
```

## Use it from a coding agent (MCP)

```bash
python -m impactgraph.mcp_server --store examples/shop.rl
```

Any MCP client (stdio transport) can connect. Example client configuration:

```json
{
  "mcpServers": {
    "impactgraph": {
      "command": "python",
      "args": ["-m", "impactgraph.mcp_server", "--store", "examples/shop.rl"]
    }
  }
}
```

Tools exposed:

| Tool | Question it answers |
|---|---|
| `impact_of(symbol)` | Everything that transitively depends on this symbol, with minimum depth — the blast radius of a change |
| `path_between(a, b)` | The shortest dependency chain between two symbols, hop by hop, with edge types — *how* A reaches B |
| `search_symbols(query)` | Symbols matching a name/docstring, each enriched with its dependency degree — hubs vs. leaf helpers |

## How it works

```
Python source ──(ast)──▶ extractor ──▶ Relate store (single .rl file)
                                            │
                          CLI / MCP server ─┘  Cypher traversals
```

1. **Extract** — `impactgraph/extract.py` parses the codebase with Python's
   `ast` module and resolves imports, calls and inheritance into a graph.
   Deterministic and LLM-free: the same input always builds the same graph.
2. **Store** — the graph is written into Relate as a persistent,
   single-file store. The example store (`examples/shop.rl`) is committed
   to this repository, so you can inspect and query it before building
   anything yourself.
3. **Query** — impact analysis is a reverse graph traversal in Cypher:

```cypher
MATCH p = (t {qname: $q})<-[:CALLS|IMPORTS|INHERITS*1..10]-(other)
RETURN other.qname, min(length(p)) AS depth ORDER BY depth
```

```cypher
MATCH p = shortestPath((x {qname: $a})-[:CALLS|IMPORTS|INHERITS|CONTAINS*1..12]->(y {qname: $b}))
RETURN [n IN nodes(p) | n.qname], [r IN relationships(p) | type(r)]
```

### Graph schema

Nodes: `File`, `Module`, `Class`, `Function` — each with `name`, `qname`
(fully qualified name), `file`, `line`, and `doc` (first docstring line).

Edges: `DEFINES` (file → module), `CONTAINS` (module/class → member),
`IMPORTS` (module → module), `CALLS` (function → function/class),
`INHERITS` (class → class).

## How Relate is used, and why

- **Mode: single-file store.** A codebase graph is project state, like a
  lockfile. A single `.rl` file can be committed to git, diffed by rebuild,
  attached to a bug report, and opened by any judge or teammate with zero
  setup. Directory/in-memory modes would either scatter that state or throw
  it away when the process exits.
- **What the graph models:** the static structure of a Python codebase —
  which modules import which, which functions call which, which classes
  inherit from which — so that "depends on" becomes a traversable fact
  instead of something re-derived by grep on every question.
- **Where the data lives:** in the `.rl` file next to the code it
  describes (here: `examples/shop.rl`). Relate's write-ahead log makes it
  durable; reopening the file restores the graph exactly.
- **Why Relate and not a server database:** the consumer is an agent
  running locally, mid-edit. There is no deployment step, no port, no
  credentials — `relate.connect(path)` in the same process, Cypher out.
  The database is a tool the agent carries, not infrastructure it visits.
- **Why a graph at all:** impact is *transitive*. "Who calls this?" is one
  hop; "what eventually breaks?" is a variable-length path problem with
  shortest-path explanations — exactly what Cypher expresses in two lines
  and what flat indexes and text search cannot answer.

## The example codebase

`examples/shop/` is a tiny e-commerce package (models, pricing, inventory,
orders, payments, checkout, notifications) designed so that one pricing
function sits at the bottom of a four-level call chain — ideal for seeing
transitive impact. `examples/shop.rl` is its prebuilt store. Rebuild it and
the stats must match:

```bash
python -m impactgraph.cli build examples/shop --store /tmp/rebuilt.rl
python -m impactgraph.cli stats --store /tmp/rebuilt.rl   # 39 nodes, 57 edges
```

## Tests

```bash
python -m unittest discover -s tests   # 14 tests: extractor, queries, MCP protocol
```

## Limitations

Static analysis has honest limits: calls through instance attributes
(`order.total()`) and dynamic dispatch are not resolved, and only Python is
supported. ImpactGraph reports what it can prove from the AST — it never
invents edges.

## AI use disclosure

This project was built with the assistance of an AI coding agent (Claude),
as expressly permitted by the hackathon rules (§3, AI-assisted
development). All design decisions, the graph schema, and the verification
(test suite + fresh-environment reproduction) are documented in this
repository. ImpactGraph itself uses **no** LLM at runtime: extraction is
pure `ast`, and every answer comes from a Cypher traversal.

## License

MIT — see `LICENSE`.
