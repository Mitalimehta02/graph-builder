#!/usr/bin/env python3
"""
graph-builder — Project Graph Generator
=========================================
Scans any project and produces a graph_build/ folder with:
  - AI-ready context brief
  - File summaries (fully offline, no API key needed)
  - Dependency graph
  - Symbol index
  - Tech stack detection

Usage:
    python cli.py ./my-project
    python cli.py .                     # Current directory
    python cli.py ./my-project --out ./my-project/graph_build
    python cli.py ./my-project --no-git
"""

import sys
import time
import argparse
from pathlib import Path

# Allow running from the graph_builder directory
sys.path.insert(0, str(Path(__file__).parent))

from scanner.file_walker import walk_project, get_file_language, read_file_safe
from scanner.symbol_parser import parse_file
from scanner.git_reader import get_git_info
from summarizer.algorithmic import summarize_file
from graph.builder import build_graph
from output.writer import write_graph_build


def print_progress(current: int, total: int, filepath: str, width: int = 30) -> None:
    filled = int(width * current / total) if total > 0 else 0
    bar = "█" * filled + "░" * (width - filled)
    name = Path(filepath).name[:40]
    print(f"\r  [{bar}] {current}/{total}  {name:<40}", end="", flush=True)


def run(project_path: str, output_path: str | None = None, skip_git: bool = False) -> None:
    root = Path(project_path).resolve()
    if not root.exists():
        print(f"❌ Path does not exist: {root}")
        sys.exit(1)
    if not root.is_dir():
        print(f"❌ Not a directory: {root}")
        sys.exit(1)

    project_name = root.name
    output_dir = Path(output_path).resolve() if output_path else root / "graph_build"

    print(f"\n🔍 Scanning: {root}")
    print(f"📁 Output:   {output_dir}\n")

    # ── Step 1: Walk files ─────────────────────────────────────────────────
    t0 = time.time()
    print("  Collecting files...")
    all_files = list(walk_project(root))
    print(f"  Found {len(all_files)} files in {time.time()-t0:.1f}s\n")

    if not all_files:
        print("⚠️  No supported files found.")
        sys.exit(0)

    # ── Step 2: Parse + summarize ──────────────────────────────────────────
    print("  Parsing & summarizing files...")
    analyses = []
    summaries = {}
    errors = 0

    for i, filepath in enumerate(all_files, 1):
        print_progress(i, len(all_files), str(filepath))
        try:
            lang = get_file_language(filepath)
            source = read_file_safe(filepath)
            if not source.strip():
                continue
            fa = parse_file(filepath, source, lang)
            fa.filepath = filepath
            analyses.append(fa)

            # Relative path as key
            try:
                rel = str(filepath.relative_to(root))
            except ValueError:
                rel = str(filepath)

            fs = summarize_file(fa)
            summaries[rel] = fs
        except Exception as e:
            errors += 1
            # Silently skip broken files

    print(f"\n  ✓ Parsed {len(analyses)} files ({errors} skipped)\n")

    # ── Step 3: Build graph ────────────────────────────────────────────────
    print("  Building dependency graph...")
    t1 = time.time()
    graph = build_graph(analyses, root)
    print(f"  ✓ {len(graph.edges)} dependency edges in {time.time()-t1:.1f}s\n")

    # ── Step 4: Git info ───────────────────────────────────────────────────
    if not skip_git:
        print("  Reading git history...")
        git_info = get_git_info(root)
        if git_info.is_git_repo:
            print(f"  ✓ Branch: {git_info.branch}, {len(git_info.commits)} commits\n")
        else:
            print("  (no git repository)\n")
    else:
        from scanner.git_reader import GitInfo
        git_info = GitInfo(branch="", commits=[], uncommitted_files=[], is_git_repo=False)

    # ── Step 5: Write output ───────────────────────────────────────────────
    print("  Writing graph_build/...")
    write_graph_build(
        output_dir=output_dir,
        project_root=root,
        summaries=summaries,
        graph=graph,
        git_info=git_info,
        project_name=project_name,
    )

    total_time = time.time() - t0
    print(f"\n⚡ Done in {total_time:.1f}s\n")
    print("📋 To brief any AI model, share this file:")
    print(f"   {output_dir / 'context_prompt.md'}\n")
    print("📊 For the full graph:")
    print(f"   {output_dir / 'project_map.json'}\n")


def main():
    parser = argparse.ArgumentParser(
        prog="graph-builder",
        description="Generate an AI-ready project graph without any API key.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python cli.py .                         # Scan current directory
  python cli.py ~/projects/myapp          # Scan a specific project
  python cli.py . --out ./docs/graph      # Custom output location
  python cli.py . --no-git                # Skip git history
        """,
    )
    parser.add_argument("path", nargs="?", default=".", help="Project root directory (default: .)")
    parser.add_argument("--out", "-o", default=None, help="Output directory (default: <project>/graph_build)")
    parser.add_argument("--no-git", action="store_true", help="Skip git history extraction")
    args = parser.parse_args()

    run(args.path, args.out, args.no_git)


if __name__ == "__main__":
    main()
