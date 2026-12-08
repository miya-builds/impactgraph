"""Extract a code dependency graph from a Python codebase using `ast`.

Nodes:  File, Module, Class, Function
Edges:  DEFINES (File->Module), CONTAINS (Module/Class -> Class/Function),
        IMPORTS (Module->Module), CALLS (Function->Function),
        INHERITS (Class->Class)

The extractor is deliberately deterministic and LLM-free: the same input
always produces the same graph, so judges can rebuild the bundled store and
diff it against the shipped one.
"""

from __future__ import annotations

import ast
import os
from dataclasses import dataclass, field


@dataclass
class Node:
    label: str  # File | Module | Class | Function
    qname: str  # unique qualified name, e.g. "shop.orders.create_order"
    name: str
    file: str = ""
    line: int = 0
    doc: str = ""  # first line of the docstring, if any


@dataclass
class Edge:
    kind: str  # DEFINES | CONTAINS | IMPORTS | CALLS | INHERITS
    src: str  # qname
    dst: str  # qname


@dataclass
class CodeGraph:
    nodes: dict[str, Node] = field(default_factory=dict)
    edges: list[Edge] = field(default_factory=list)

    def add_node(self, node: Node) -> None:
        self.nodes.setdefault(node.qname, node)

    def add_edge(self, kind: str, src: str, dst: str) -> None:
        if src == dst:
            return
        edge = Edge(kind, src, dst)
        if edge not in self.edges:
            self.edges.append(edge)

    def stats(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for node in self.nodes.values():
            out[node.label] = out.get(node.label, 0) + 1
        for edge in self.edges:
            out[edge.kind] = out.get(edge.kind, 0) + 1
        return out


def _module_name(root: str, path: str) -> str:
    rel = os.path.relpath(path, root)
    parts = rel[:-3].split(os.sep)  # strip ".py"
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts) if parts else os.path.basename(root)


def _doc_first_line(node: ast.AST) -> str:
    doc = ast.get_docstring(node) or ""
    return doc.strip().splitlines()[0] if doc.strip() else ""


class _ModuleInfo:
    """Per-file bookkeeping used while resolving calls and imports."""

    def __init__(self, module: str) -> None:
        self.module = module
        # name visible in this module -> qname of the symbol it refers to
        self.symbols: dict[str, str] = {}
        # module alias -> module qname ("import shop.pricing as pr")
        self.module_aliases: dict[str, str] = {}
        # imported module qnames (for IMPORTS edges)
        self.imports: set[str] = set()


def extract(root: str) -> CodeGraph:
    """Parse every .py file under *root* and return the dependency graph."""
    root = os.path.abspath(root)
    files: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith(".") and d != "__pycache__"]
        for name in sorted(filenames):
            if name.endswith(".py"):
                files.append(os.path.join(dirpath, name))

    graph = CodeGraph()
    infos: dict[str, _ModuleInfo] = {}
    trees: dict[str, ast.Module] = {}

    # Pass 1: collect modules, classes, functions and containment.
    for path in files:
        module = _module_name(root, path)
        rel = os.path.relpath(path, root)
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read(), filename=rel)
        trees[module] = tree
        info = _ModuleInfo(module)
        infos[module] = info

        graph.add_node(Node("File", f"file:{rel}", rel, file=rel))
        graph.add_node(Node("Module", module, module.split(".")[-1], file=rel))
        graph.add_edge("DEFINES", f"file:{rel}", module)
        info.module_aliases[module.split(".")[-1]] = module

        for item in tree.body:
            if isinstance(item, ast.ClassDef):
                _add_class(graph, info, module, item, rel)
            elif isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qname = f"{module}.{item.name}"
                graph.add_node(
                    Node("Function", qname, item.name, file=rel, line=item.lineno,
                         doc=_doc_first_line(item))
                )
                graph.add_edge("CONTAINS", module, qname)
                info.symbols[item.name] = qname

    # Pass 2: imports (needs the full module list to resolve relatives).
    known_modules = set(infos)
    for module, tree in trees.items():
        _collect_imports(graph, infos[module], tree, known_modules)

    # Pass 3: inheritance and calls.
    for module, tree in trees.items():
        info = infos[module]
        for item in ast.walk(tree):
            if isinstance(item, ast.ClassDef):
                class_qname = _find_class(graph, module, item.name)
                for base in item.bases:
                    target = _resolve_name(info, base, graph)
                    if target and graph.nodes[target].label == "Class":
                        graph.add_edge("INHERITS", class_qname, target)
        _collect_calls(graph, info, tree, module)

    return graph


def _add_class(graph: CodeGraph, info: _ModuleInfo, module: str,
               node: ast.ClassDef, rel: str) -> None:
    qname = f"{module}.{node.name}"
    graph.add_node(
        Node("Class", qname, node.name, file=rel, line=node.lineno,
             doc=_doc_first_line(node))
    )
    graph.add_edge("CONTAINS", module, qname)
    info.symbols[node.name] = qname
    for item in node.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            mqname = f"{qname}.{item.name}"
            graph.add_node(
                Node("Function", mqname, item.name, file=rel, line=item.lineno,
                     doc=_doc_first_line(item))
            )
            graph.add_edge("CONTAINS", qname, mqname)
            info.symbols[f"{node.name}.{item.name}"] = mqname


def _find_class(graph: CodeGraph, module: str, name: str) -> str:
    return f"{module}.{name}"


def _collect_imports(graph: CodeGraph, info: _ModuleInfo, tree: ast.Module,
                     known_modules: set[str]) -> None:
    package = info.module.rsplit(".", 1)[0] if "." in info.module else ""
    for item in ast.walk(tree):
        if isinstance(item, ast.Import):
            for alias in item.names:
                target = _match_module(alias.name, known_modules)
                if target:
                    info.imports.add(target)
                    info.module_aliases[alias.asname or alias.name.split(".")[0]] = target
        elif isinstance(item, ast.ImportFrom):
            base = item.module or ""
            if item.level:  # relative import: resolve against the package
                parts = package.split(".") if package else []
                keep = len(parts) - (item.level - 1)
                base = ".".join(parts[:keep] + ([base] if base else []))
            target = _match_module(base, known_modules)
            if target:
                info.imports.add(target)
                for alias in item.names:
                    # `from pkg import submodule` imports the submodule itself
                    submodule = f"{target}.{alias.name}"
                    if submodule in known_modules:
                        info.imports.add(submodule)
                        info.symbols[alias.asname or alias.name] = submodule
                    else:
                        info.symbols[alias.asname or alias.name] = \
                            f"{target}.{alias.name}"
    for target in info.imports:
        graph.add_edge("IMPORTS", info.module, target)


def _match_module(name: str, known_modules: set[str]) -> str | None:
    """Resolve an import to a module in the codebase (longest prefix wins)."""
    if name in known_modules:
        return name
    parts = name.split(".")
    for i in range(len(parts) - 1, 0, -1):
        candidate = ".".join(parts[:i])
        if candidate in known_modules:
            return candidate
    return None


def _resolve_name(info: _ModuleInfo, node: ast.AST, graph: CodeGraph) -> str | None:
    """Resolve a Name/Attribute expression to a graph qname, if possible."""
    if isinstance(node, ast.Name):
        return info.symbols.get(node.id)
    if isinstance(node, ast.Attribute):
        base = _expr_root(node)
        if base is None:
            return None
        if base in info.module_aliases:
            return f"{info.module_aliases[base]}.{node.attr}"
        if base == "self":
            return None  # handled by the call collector, which knows the class
        if base in info.symbols:
            return f"{info.symbols[base]}.{node.attr}"
    return None


def _expr_root(node: ast.Attribute) -> str | None:
    cur: ast.AST = node
    while isinstance(cur, ast.Attribute):
        cur = cur.value
    return cur.id if isinstance(cur, ast.Name) else None


def _collect_calls(graph: CodeGraph, info: _ModuleInfo, tree: ast.Module,
                   module: str) -> None:
    for item in tree.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            _scan_calls(graph, info, item, f"{module}.{item.name}", None)
        elif isinstance(item, ast.ClassDef):
            class_qname = f"{module}.{item.name}"
            for sub in item.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    _scan_calls(graph, info, sub, f"{class_qname}.{sub.name}", class_qname)


def _scan_calls(graph: CodeGraph, info: _ModuleInfo, func: ast.AST,
                caller_qname: str, enclosing_class: str | None) -> None:
    for node in ast.walk(func):
        if not isinstance(node, ast.Call):
            continue
        callee = node.func
        target: str | None = None
        if isinstance(callee, ast.Name):
            target = info.symbols.get(callee.id)
            if target is None and f"{info.module}.{callee.id}" in graph.nodes:
                target = f"{info.module}.{callee.id}"
        elif isinstance(callee, ast.Attribute):
            root = _expr_root(callee)
            if root == "self" and enclosing_class:
                target = f"{enclosing_class}.{callee.attr}"
            elif root in info.module_aliases:
                target = f"{info.module_aliases[root]}.{callee.attr}"
            elif root in info.symbols:
                target = f"{info.symbols[root]}.{callee.attr}"
        if target and target in graph.nodes and graph.nodes[target].label in ("Function", "Class"):
            graph.add_edge("CALLS", caller_qname, target)
