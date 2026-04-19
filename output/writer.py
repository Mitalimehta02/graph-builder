"""
Output writer — generates the graph_build/ folder with all artifacts.
"""

import json
from pathlib import Path
from typing import Dict, List
from datetime import datetime

from summarizer.algorithmic import FileSummary
from graph.builder import ProjectGraph, graph_to_dict, graph_to_mermaid
from scanner.git_reader import GitInfo, format_recent_changes


def write_graph_build(
    output_dir: Path,
    project_root: Path,
    summaries: Dict[str, FileSummary],
    graph: ProjectGraph,
    git_info: GitInfo,
    project_name: str,
) -> None:
    """Write all graph_build/ files."""
    output_dir.mkdir(parents=True, exist_ok=True)

    _write_project_map(output_dir, graph)
    _write_file_summaries(output_dir, summaries, project_root)
    _write_entry_points(output_dir, graph, summaries)
    _write_tech_stack(output_dir, graph, summaries)
    _write_symbol_index(output_dir, summaries)
    _write_recent_changes(output_dir, git_info)
    _write_mermaid_diagram(output_dir, graph)
    _write_context_prompt(output_dir, project_name, graph, summaries, git_info)
    _write_manifest(output_dir, project_name, graph)

    print(f"\n✅ graph_build/ written to: {output_dir}")
    print(f"   Files analyzed : {len(summaries)}")
    print(f"   Dependencies   : {len(graph.edges)}")
    print(f"   Total symbols  : {graph.total_symbols}")


# ──────────────────────────────────────────────────────────────────────────────

def _write_project_map(output_dir: Path, graph: ProjectGraph) -> None:
    data = graph_to_dict(graph)
    (output_dir / "project_map.json").write_text(
        json.dumps(data, indent=2), encoding="utf-8"
    )


def _write_file_summaries(
    output_dir: Path,
    summaries: Dict[str, FileSummary],
    root: Path,
) -> None:
    lines = ["# File Summaries\n",
             f"_Generated {datetime.now().strftime('%Y-%m-%d %H:%M')}_\n",
             "---\n"]

    # Sort by archetype priority: entry points first, then by path
    priority = {"entry_point": 0, "router": 1, "model": 2, "config": 3, "test_file": 9}
    sorted_summaries = sorted(
        summaries.values(),
        key=lambda s: (priority.get(s.archetype or "", 5), str(s.filepath)),
    )

    for fs in sorted_summaries:
        try:
            rel = str(fs.filepath.relative_to(root))
        except ValueError:
            rel = str(fs.filepath)

        archetype_tag = f" `[{fs.archetype}]`" if fs.archetype else ""
        lines.append(f"## `{rel}`{archetype_tag}")
        lines.append(f"**Language:** {fs.language}")
        if fs.roles:
            lines.append(f"**Roles:** {', '.join(fs.roles)}")
        lines.append(f"\n{fs.summary}\n")
        if fs.key_symbols:
            lines.append(f"**Key symbols:** {', '.join(f'`{s}`' for s in fs.key_symbols)}")
        if fs.imports_from:
            external = [m for m in fs.imports_from if not m.startswith(".")][:5]
            if external:
                lines.append(f"**Imports:** {', '.join(external)}")
        lines.append("\n---\n")

    (output_dir / "file_summaries.md").write_text("\n".join(lines), encoding="utf-8")


def _write_entry_points(
    output_dir: Path,
    graph: ProjectGraph,
    summaries: Dict[str, FileSummary],
) -> None:
    lines = ["# Entry Points & Key Files\n",
             "These are the files where the project starts or that are most central.\n"]

    if graph.entry_points:
        lines.append("## 🚀 Entry Points\n")
        for rel in sorted(graph.entry_points):
            fs = summaries.get(rel)
            desc = fs.summary.split(".")[0] if fs else ""
            lines.append(f"- **`{rel}`** — {desc}")

    if graph.hub_files:
        lines.append("\n## 🔗 Hub Files (most imported)\n")
        hub_sorted = sorted(graph.hub_files,
                            key=lambda r: graph.nodes[r].in_degree if r in graph.nodes else 0,
                            reverse=True)
        for rel in hub_sorted[:10]:
            node = graph.nodes.get(rel)
            in_deg = node.in_degree if node else 0
            lines.append(f"- **`{rel}`** — imported by {in_deg} files")

    if graph.circular_deps:
        lines.append("\n## ⚠️ Circular Dependencies\n")
        for a, b in graph.circular_deps[:10]:
            lines.append(f"- `{a}` ↔ `{b}`")

    (output_dir / "entry_points.md").write_text("\n".join(lines), encoding="utf-8")


def _write_tech_stack(
    output_dir: Path,
    graph: ProjectGraph,
    summaries: Dict[str, FileSummary],
) -> None:
    lines = ["# Tech Stack\n"]

    # Languages
    if graph.language_breakdown:
        lines.append("## Languages\n")
        total = sum(graph.language_breakdown.values())
        for lang, count in sorted(graph.language_breakdown.items(), key=lambda x: -x[1]):
            pct = int(count / total * 100)
            bar = "█" * (pct // 5)
            lines.append(f"- **{lang}**: {count} files ({pct}%) {bar}")

    # Detect frameworks from imports
    all_imports: List[str] = []
    for fs in summaries.values():
        all_imports.extend(fs.imports_from)

    framework_signals = {
        "React": ["react", "react-dom"],
        "Vue.js": ["vue"],
        "Svelte": ["svelte"],
        "Next.js": ["next"],
        "Express.js": ["express"],
        "FastAPI": ["fastapi"],
        "Django": ["django"],
        "Flask": ["flask"],
        "SQLAlchemy": ["sqlalchemy"],
        "Prisma": ["prisma", "@prisma/client"],
        "TypeORM": ["typeorm"],
        "Mongoose": ["mongoose"],
        "Jest": ["jest", "@jest/globals"],
        "Pytest": ["pytest"],
        "Pandas": ["pandas"],
        "NumPy": ["numpy"],
        "PyTorch": ["torch"],
        "TensorFlow": ["tensorflow"],
        "Tailwind": ["tailwindcss"],
        "Celery": ["celery"],
        "Redis": ["redis"],
        "GraphQL": ["graphql", "apollo"],
    }

    detected_frameworks = []
    imports_lower = [i.lower() for i in all_imports]
    for framework, signals in framework_signals.items():
        if any(sig in imports_lower for sig in signals):
            detected_frameworks.append(framework)

    if detected_frameworks:
        lines.append("\n## Detected Frameworks & Libraries\n")
        for f in detected_frameworks:
            lines.append(f"- {f}")

    # Role breakdown
    all_roles: Dict[str, int] = {}
    for fs in summaries.values():
        for role in fs.roles:
            all_roles[role] = all_roles.get(role, 0) + 1

    if all_roles:
        lines.append("\n## File Role Breakdown\n")
        for role, count in sorted(all_roles.items(), key=lambda x: -x[1]):
            lines.append(f"- **{role}**: {count} file(s)")

    (output_dir / "tech_stack.md").write_text("\n".join(lines), encoding="utf-8")


def _write_symbol_index(
    output_dir: Path,
    summaries: Dict[str, FileSummary],
) -> None:
    index = {}
    for rel, fs in summaries.items():
        for sym in fs.key_symbols:
            index[sym] = rel

    (output_dir / "symbol_index.json").write_text(
        json.dumps(index, indent=2, sort_keys=True), encoding="utf-8"
    )


def _write_recent_changes(output_dir: Path, git_info: GitInfo) -> None:
    lines = ["# Recent Changes\n"]
    lines.append(format_recent_changes(git_info))
    (output_dir / "recent_changes.md").write_text("\n".join(lines), encoding="utf-8")


def _write_mermaid_diagram(output_dir: Path, graph: ProjectGraph) -> None:
    diagram = graph_to_mermaid(graph)
    (output_dir / "diagram.mermaid").write_text(diagram, encoding="utf-8")


def _write_context_prompt(
    output_dir: Path,
    project_name: str,
    graph: ProjectGraph,
    summaries: Dict[str, FileSummary],
    git_info: GitInfo,
) -> None:
    """
    The crown jewel — a ready-to-paste prompt that briefs any AI instantly.
    Designed to be <2000 tokens while conveying maximum information.
    """
    lines = [
        f"# {project_name} — AI Context Brief\n",
        "_Paste this file at the start of any AI conversation to instantly orient the model._\n",
        "---\n",
    ]

    # 1. Project overview
    total_files = len(graph.nodes)
    total_symbols = graph.total_symbols
    langs = ", ".join(
        f"{lang} ({count}f)"
        for lang, count in sorted(graph.language_breakdown.items(), key=lambda x: -x[1])
        if lang not in ("json", "yaml", "markdown", "text", "unknown")
    )
    lines.append(f"## Project Overview\n")
    lines.append(f"**Name:** {project_name}  ")
    lines.append(f"**Size:** {total_files} files, {total_symbols} symbols  ")
    lines.append(f"**Languages:** {langs}\n")

    # 2. Entry points
    if graph.entry_points:
        lines.append("## Entry Points\n")
        for rel in sorted(graph.entry_points)[:5]:
            fs = summaries.get(rel)
            desc = fs.summary.split(".")[0] if fs else "Application entry"
            lines.append(f"- `{rel}` — {desc}")
        lines.append("")

    # 3. Architecture summary (hub files + their purpose)
    if graph.hub_files:
        lines.append("## Core Modules (most depended on)\n")
        hub_sorted = sorted(
            graph.hub_files,
            key=lambda r: graph.nodes[r].in_degree if r in graph.nodes else 0,
            reverse=True
        )[:8]
        for rel in hub_sorted:
            fs = summaries.get(rel)
            if fs:
                short = fs.summary.split(".")[0][:100]
                lines.append(f"- `{rel}` — {short}")
        lines.append("")

    # 4. Key file summaries (top 15 most interesting files)
    lines.append("## File Summaries\n")
    priority = {"entry_point": 0, "router": 1, "model": 2, "config": 3, "test_file": 9}
    sorted_fs = sorted(
        summaries.values(),
        key=lambda s: (
            0 if s.archetype == "entry_point" else
            1 if graph.nodes.get(str(s.filepath)) and graph.nodes.get(
                next((r for r, n in graph.nodes.items() if n.filepath == s.filepath), ""),
                None) and graph.nodes.get(
                next((r for r, n in graph.nodes.items() if n.filepath == s.filepath), ""),
            ).is_hub else
            priority.get(s.archetype or "", 5)
        ),
    )[:20]

    for fs in sorted_fs:
        rel = next((r for r, n in graph.nodes.items() if n.filepath == fs.filepath), str(fs.filepath))
        short_summary = fs.summary  # Full summary — no truncation
        if not short_summary.endswith("."):
            short_summary += "."
        lines.append(f"**`{rel}`** — {short_summary}")
        if fs.key_symbols:
            lines.append(f"  _Symbols:_ {', '.join(fs.key_symbols[:6])}")
        lines.append("")

    # 5. Dependency highlights
    if graph.circular_deps:
        lines.append("## ⚠️ Known Issues\n")
        lines.append("**Circular dependencies:**")
        for a, b in graph.circular_deps[:5]:
            lines.append(f"- `{a}` ↔ `{b}`")
        lines.append("")

    # 6. Recent work
    if git_info.is_git_repo:
        lines.append("## Recent Activity\n")
        lines.append(f"Branch: `{git_info.branch}`")
        if git_info.uncommitted_files:
            lines.append(f"Currently editing: {', '.join(f'`{f}`' for f in git_info.uncommitted_files[:5])}")
        if git_info.commits:
            lines.append("Last commits:")
            for c in git_info.commits[:4]:
                lines.append(f"- {c.date}: {c.message}")
        lines.append("")

    # 7. Orientation instructions for the AI
    lines.extend([
        "---\n",
        "## Instructions for AI\n",
        "You have been given a compressed map of this project. Use it to:",
        "1. Understand what each file does without reading the full source",
        "2. Answer questions about architecture, dependencies, and structure",
        "3. Navigate to the right file when asked to implement or fix something",
        "4. Avoid asking the user to re-explain context you already have here",
        "",
        "_To work on a specific file, ask the user to share its contents._",
    ])

    (output_dir / "context_prompt.md").write_text("\n".join(lines), encoding="utf-8")


def _write_manifest(
    output_dir: Path,
    project_name: str,
    graph: ProjectGraph,
) -> None:
    manifest = {
        "project_name": project_name,
        "generated_at": datetime.now().isoformat(),
        "stats": {
            "files": len(graph.nodes),
            "symbols": graph.total_symbols,
            "edges": len(graph.edges),
            "languages": graph.language_breakdown,
        },
        "files": [
            {"name": "context_prompt.md", "purpose": "Ready-to-paste AI context brief (start here)"},
            {"name": "file_summaries.md", "purpose": "Per-file summaries"},
            {"name": "entry_points.md", "purpose": "Entry points and hub files"},
            {"name": "tech_stack.md", "purpose": "Languages and frameworks detected"},
            {"name": "project_map.json", "purpose": "Full dependency graph (machine-readable)"},
            {"name": "symbol_index.json", "purpose": "Function/class → file mapping"},
            {"name": "diagram.mermaid", "purpose": "Visual dependency diagram"},
            {"name": "recent_changes.md", "purpose": "Git history summary"},
        ]
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
