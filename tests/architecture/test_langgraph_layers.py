"""AST-enforced 5-Layer DAG & Cycle Guard for `deeptutor/agent/`.

Validates:
- Layer 0: states, schemas (0 internal agent imports)
- Layer 1: curriculum (may import Layer 0 only)
- Layer 2: tools, events, prompts, memory, skills (may import Layers 0-1 only)
- Layer 3: nodes (may import Layers 0-2 only)
- Layer 4: runtime, graph_routes, graph, agent_factory (unidirectional internal DAG)
- Root entrypoints only at `deeptutor/agent/` root
- Zero package-level import cycles (Tarjan SCC)
- Zero upward imports into `deeptutor.api` or `deeptutor.app`
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import ClassVar

AGENT_DIR = Path(__file__).resolve().parents[2] / "deeptutor" / "agent"


def _extract_imports(file_path: Path) -> list[tuple[int, str]]:
    """Return all imported module paths (absolute or resolved relative) in a Python file."""
    rel = file_path.relative_to(AGENT_DIR)
    parts = list(rel.with_suffix("").parts)
    is_pkg = parts[-1] == "__init__"
    if is_pkg:
        parts.pop()
    module_prefix = ["deeptutor", "agent", *parts]

    tree = ast.parse(file_path.read_text(encoding="utf-8"), filename=str(file_path))
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.append((node.lineno, alias.name))
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                found.append((node.lineno, node.module))
            elif node.level > 0:
                pkg = module_prefix if is_pkg else module_prefix[:-1]
                ascend = node.level - 1
                base = pkg[: max(0, len(pkg) - ascend)]
                if node.module:
                    found.append((node.lineno, ".".join([*base, node.module])))
                else:
                    for alias in node.names:
                        found.append((node.lineno, ".".join([*base, alias.name])))
    return found


def _agent_subpackage(module_path: str) -> str | None:
    if not module_path.startswith("deeptutor.agent."):
        return None
    parts = module_path.split(".")
    return parts[2] if len(parts) > 2 else None


def _strongly_connected_cycles(adj: dict[str, set[str]]) -> list[list[str]]:
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    cycles: list[list[str]] = []

    def visit(v: str) -> None:
        index[v] = low[v] = len(index)
        stack.append(v)
        on_stack.add(v)
        for w in adj.get(v, ()):
            if w not in index:
                visit(w)
                low[v] = min(low[v], low[w])
            elif w in on_stack:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            comp: list[str] = []
            while True:
                w = stack.pop()
                on_stack.discard(w)
                comp.append(w)
                if w == v:
                    break
            if len(comp) > 1:
                cycles.append(sorted(comp))

    for node in sorted(adj):
        if node not in index:
            visit(node)
    return cycles


class TestLangGraphArchitecturalLayers:
    LAYER_0: ClassVar[set[str]] = {"states", "schemas"}
    LAYER_1: ClassVar[set[str]] = {"curriculum"}
    LAYER_2: ClassVar[set[str]] = {"tools", "events", "prompts", "memory", "skills"}
    LAYER_3: ClassVar[set[str]] = {"nodes"}
    LAYER_4: ClassVar[set[str]] = {"runtime", "graph_routes", "graph", "agent_factory"}
    ALLOWED_ROOT_FILES: ClassVar[set[str]] = {
        "__init__.py",
        "agent_factory.py",
        "graph.py",
        "graph_routes.py",
    }

    def test_root_contains_only_canonical_entrypoints(self) -> None:
        root_py = {p.name for p in AGENT_DIR.glob("*.py")}
        assert root_py == self.ALLOWED_ROOT_FILES, (
            f"Unexpected root modules in deeptutor/agent/: {sorted(root_py - self.ALLOWED_ROOT_FILES)}"
        )

    def test_strict_downward_layer_boundaries(self) -> None:
        disallowed: dict[str, set[str]] = {
            **{pkg: self.LAYER_1 | self.LAYER_2 | self.LAYER_3 | self.LAYER_4 for pkg in self.LAYER_0},
            **{pkg: self.LAYER_2 | self.LAYER_3 | self.LAYER_4 for pkg in self.LAYER_1},
            **{pkg: self.LAYER_3 | self.LAYER_4 for pkg in self.LAYER_2},
            **{pkg: self.LAYER_4 for pkg in self.LAYER_3},
            # Layer 4 internal unidirectional DAG: agent_factory -> graph -> graph_routes -> runtime
            "runtime": {"graph_routes", "graph", "agent_factory"},
            "graph_routes": {"graph", "agent_factory"},
            "graph": {"agent_factory"},
        }

        violations: list[str] = []
        for py_file in sorted(AGENT_DIR.rglob("*.py")):
            if "__pycache__" in py_file.parts:
                continue
            rel = py_file.relative_to(AGENT_DIR)
            src_pkg = rel.parts[0] if len(rel.parts) > 1 else rel.stem
            forbidden = disallowed.get(src_pkg, set())
            for lineno, imported in _extract_imports(py_file):
                if imported.startswith("deeptutor.api") or imported.startswith("deeptutor.app"):
                    violations.append(f"{rel}:{lineno} upward import forbidden: {imported}")
                target_pkg = _agent_subpackage(imported)
                if target_pkg and target_pkg != src_pkg and target_pkg in forbidden:
                    violations.append(
                        f"{rel}:{lineno} layer violation ({src_pkg} -> {target_pkg}): {imported}"
                    )

        assert not violations, "5-Layer DAG violations:\n" + "\n".join(violations)

    def test_no_package_level_dependency_cycles(self) -> None:
        adj: dict[str, set[str]] = {}
        for py_file in sorted(AGENT_DIR.rglob("*.py")):
            if "__pycache__" in py_file.parts:
                continue
            rel = py_file.relative_to(AGENT_DIR)
            src = rel.parts[0] if len(rel.parts) > 1 else rel.stem
            if src == "__init__":
                continue
            for _, imported in _extract_imports(py_file):
                target = _agent_subpackage(imported)
                if target and target != src:
                    adj.setdefault(src, set()).add(target)

        cycles = _strongly_connected_cycles(adj)
        assert not cycles, f"Circular package dependencies detected in deeptutor/agent/: {cycles}"
