"""
Graph Builder
=============
Constructs a dependency graph from parsed file analyses.

Nodes  = files
Edges  = import relationships (A imports B → A → B)

Also detects:
  - Circular dependencies
  - Orphaned files (no imports, not imported)
  - Hub files (highly connected)
  - Entry points
"""

from pathlib import Path
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple
from scanner.symbol_parser import FileAnalysis


@dataclass
class GraphNode:
    filepath: Path
    language: str
    relative_path: str     # Relative to project root
    in_degree: int = 0     # How many files import this
    out_degree: int = 0    # How many files this imports
    is_entry_point: bool = False
    is_hub: bool = False   # Highly connected (imported by many)
    archetypes: List[str] = field(default_factory=list)


@dataclass
class GraphEdge:
    source: Path       # File doing the importing
    target: Path       # File being imported
    items: List[str]   # Specific symbols imported


@dataclass
class ProjectGraph:
    nodes: Dict[str, GraphNode]       # relative_path → node
    edges: List[GraphEdge]
    circular_deps: List[Tuple[str, str]]
    entry_points: List[str]
    hub_files: List[str]
    orphans: List[str]
    language_breakdown: Dict[str, int]
    total_symbols: int


def _resolve_relative_import(
    importer: Path,
    module: str,
    root: Path,
    all_files: Set[Path],
) -> Optional[Path]:
    """
    Try to resolve a relative import to an actual file path.
    e.g. from .utils import X → project/utils.py
    """
    base = importer.parent
    parts = module.strip(".").replace(".", "/") if module else ""
    candidates = [
        base / f"{parts}.py",
        base / f"{parts}.ts",
        base / f"{parts}.js",
        base / f"{parts}/index.ts",
        base / f"{parts}/index.js",
        base / f"{parts}/__init__.py",
    ] if parts else [
        base / "__init__.py",
        base / "index.ts",
        base / "index.js",
    ]

    for c in candidates:
        resolved = c.resolve()
        if resolved in all_files:
            return resolved
    return None


def _resolve_absolute_import(
    module: str,
    root: Path,
    all_files: Set[Path],
) -> Optional[Path]:
    """
    Try to resolve an absolute import to an internal file.
    Handles: standard layout, src/ layout, and package-internal imports.
    e.g. from models.user import User → src/models/user.py
    """
    if not module:
        return None
    parts = module.replace(".", "/")

    # Build search roots: project root + every subdirectory that contains Python files
    # This handles `from models.user import X` when models/ lives inside src/
    search_roots = [root]
    for f in all_files:
        # Any directory containing .py files is a potential import root
        parent = f.parent
        while parent != root and parent != parent.parent:
            if parent not in search_roots:
                search_roots.append(parent)
            parent = parent.parent

    extensions = [".py", ".ts", ".js"]
    suffixes = ["", "/index.ts", "/index.js", "/__init__.py"]

    for search_root in search_roots:
        for ext in extensions:
            candidate = (search_root / f"{parts}{ext}").resolve()
            if candidate in all_files:
                return candidate
        for suffix in suffixes[1:]:  # index/init variants
            candidate = (search_root / f"{parts}{suffix}").resolve()
            if candidate in all_files:
                return candidate

    return None


def build_graph(
    analyses: List[FileAnalysis],
    root: Path,
) -> ProjectGraph:
    """
    Build the full project dependency graph.
    """
    root = root.resolve()
    all_file_paths: Set[Path] = {fa.filepath.resolve() for fa in analyses}
    path_to_analysis: Dict[Path, FileAnalysis] = {
        fa.filepath.resolve(): fa for fa in analyses
    }

    nodes: Dict[str, GraphNode] = {}
    edges: List[GraphEdge] = []
    lang_count: Dict[str, int] = {}
    total_symbols = 0

    # Create nodes
    for fa in analyses:
        rel = str(fa.filepath.resolve().relative_to(root))
        lang_count[fa.language] = lang_count.get(fa.language, 0) + 1
        total_symbols += len(fa.symbols)
        nodes[rel] = GraphNode(
            filepath=fa.filepath.resolve(),
            language=fa.language,
            relative_path=rel,
        )

    # Create edges by resolving imports
    for fa in analyses:
        importer_rel = str(fa.filepath.resolve().relative_to(root))

        for imp in fa.imports:
            # Try relative first
            if imp.is_relative:
                target = _resolve_relative_import(
                    fa.filepath.resolve(), imp.module, root, all_file_paths
                )
            else:
                target = _resolve_absolute_import(imp.module, root, all_file_paths)

            if target and target != fa.filepath.resolve():
                target_rel = str(target.relative_to(root))
                if target_rel in nodes:
                    edges.append(GraphEdge(
                        source=fa.filepath.resolve(),
                        target=target,
                        items=imp.items,
                    ))
                    nodes[importer_rel].out_degree += 1
                    nodes[target_rel].in_degree += 1

    # Detect entry points - only true app starters, not every unimported file
    import re as _re
    strong_entry_patterns = [
        r'^(main|index|app|server|entry|__main__)\.(py|js|ts|go|rs|mjs)$',
    ]
    entry_points = []
    for rel, node in nodes.items():
        fname = Path(rel).name.lower()
        depth = len(Path(rel).parts)
        if any(_re.search(p, fname) for p in strong_entry_patterns):
            node.is_entry_point = True
            entry_points.append(rel)
        # Only shallow files (root level) with multiple imports
        elif node.in_degree == 0 and node.out_degree >= 2 and depth <= 2:
            node.is_entry_point = True
            entry_points.append(rel)

    # Detect hubs (top 10% by in-degree, min 3)
    in_degrees = [n.in_degree for n in nodes.values()]
    if in_degrees:
        threshold = max(3, sorted(in_degrees, reverse=True)[max(0, len(in_degrees) // 10)])
        hub_files = []
        for rel, node in nodes.items():
            if node.in_degree >= threshold:
                node.is_hub = True
                hub_files.append(rel)
    else:
        hub_files = []

    # Detect orphans (no in-degree, no out-degree, not an entry point)
    orphans = [
        rel for rel, node in nodes.items()
        if node.in_degree == 0 and node.out_degree == 0 and not node.is_entry_point
    ]

    # Detect circular dependencies (simple DFS)
    circular_deps = _find_cycles(nodes, edges)

    return ProjectGraph(
        nodes=nodes,
        edges=edges,
        circular_deps=circular_deps,
        entry_points=entry_points,
        hub_files=hub_files,
        orphans=orphans,
        language_breakdown=lang_count,
        total_symbols=total_symbols,
    )


def _find_cycles(
    nodes: Dict[str, GraphNode],
    edges: List[GraphEdge],
) -> List[Tuple[str, str]]:
    """Find circular dependencies using DFS."""
    # Build adjacency: relative_path → set of relative_paths it depends on
    adj: Dict[str, List[str]] = {rel: [] for rel in nodes}
    path_to_rel: Dict[Path, str] = {n.filepath: rel for rel, n in nodes.items()}

    for edge in edges:
        src_rel = path_to_rel.get(edge.source)
        tgt_rel = path_to_rel.get(edge.target)
        if src_rel and tgt_rel:
            adj[src_rel].append(tgt_rel)

    cycles = []
    visited: Set[str] = set()
    rec_stack: Set[str] = set()

    def dfs(node: str, path: list) -> bool:
        visited.add(node)
        rec_stack.add(node)
        for neighbor in adj.get(node, []):
            if neighbor not in visited:
                if dfs(neighbor, path + [neighbor]):
                    return True
            elif neighbor in rec_stack:
                # Found a cycle — report the pair
                cycles.append((node, neighbor))
                return False  # Continue looking
        rec_stack.discard(node)
        return False

    for node in list(nodes.keys()):
        if node not in visited:
            dfs(node, [node])

    return cycles[:20]  # Cap at 20 to avoid noise


def graph_to_dict(graph: ProjectGraph) -> dict:
    """Serialize graph to a plain dict (for JSON export)."""
    return {
        "nodes": {
            rel: {
                "language": n.language,
                "in_degree": n.in_degree,
                "out_degree": n.out_degree,
                "is_entry_point": n.is_entry_point,
                "is_hub": n.is_hub,
            }
            for rel, n in graph.nodes.items()
        },
        "edges": [
            {
                "source": str(e.source),
                "target": str(e.target),
                "imports": e.items[:10],
            }
            for e in graph.edges
        ],
        "stats": {
            "total_files": len(graph.nodes),
            "total_edges": len(graph.edges),
            "total_symbols": graph.total_symbols,
            "languages": graph.language_breakdown,
            "entry_points": graph.entry_points,
            "hub_files": graph.hub_files,
            "circular_deps": [f"{a} ↔ {b}" for a, b in graph.circular_deps],
            "orphans": graph.orphans,
        }
    }


def graph_to_mermaid(graph: ProjectGraph, max_nodes: int = 40) -> str:
    """Generate a Mermaid diagram of the dependency graph."""
    lines = ["graph TD"]

    # Limit to most connected nodes for readability
    sorted_nodes = sorted(
        graph.nodes.items(),
        key=lambda x: x[1].in_degree + x[1].out_degree,
        reverse=True,
    )[:max_nodes]

    shown = {rel for rel, _ in sorted_nodes}

    for rel, node in sorted_nodes:
        name = Path(rel).stem
        safe_id = rel.replace("/", "_").replace(".", "_").replace("-", "_")
        label = f"{name}"
        if node.is_entry_point:
            lines.append(f'    {safe_id}[["🚀 {label}"]]')
        elif node.is_hub:
            lines.append(f'    {safe_id}(("{label}"))')
        else:
            lines.append(f'    {safe_id}["{label}"]')

    # Add edges between shown nodes
    path_to_rel = {n.filepath: rel for rel, n in graph.nodes.items()}
    for edge in graph.edges:
        src_rel = path_to_rel.get(edge.source)
        tgt_rel = path_to_rel.get(edge.target)
        if src_rel in shown and tgt_rel in shown:
            src_id = src_rel.replace("/", "_").replace(".", "_").replace("-", "_")
            tgt_id = tgt_rel.replace("/", "_").replace(".", "_").replace("-", "_")
            if edge.items:
                label = ", ".join(edge.items[:2])
                lines.append(f'    {src_id} -->|"{label}"| {tgt_id}')
            else:
                lines.append(f'    {src_id} --> {tgt_id}')

    return "\n".join(lines)
