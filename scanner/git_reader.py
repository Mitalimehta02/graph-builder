"""
Git reader — extracts recent history and diff summaries.
Gracefully handles projects without git.
"""

import subprocess
from pathlib import Path
from typing import List, Optional
from dataclasses import dataclass


@dataclass
class GitCommit:
    hash: str
    author: str
    date: str
    message: str
    files_changed: List[str]


@dataclass
class GitInfo:
    branch: str
    commits: List[GitCommit]
    uncommitted_files: List[str]
    is_git_repo: bool


def _run_git(args: List[str], cwd: Path) -> Optional[str]:
    """Run a git command and return stdout, or None on failure."""
    try:
        result = subprocess.run(
            ["git"] + args,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode == 0:
            return result.stdout.strip()
        return None
    except Exception:
        return None


def get_git_info(root: Path, max_commits: int = 10) -> GitInfo:
    """Extract git history and status from a project directory."""
    # Check if it's a git repo
    is_git = _run_git(["rev-parse", "--git-dir"], root)
    if not is_git:
        return GitInfo(branch="", commits=[], uncommitted_files=[], is_git_repo=False)

    # Current branch
    branch = _run_git(["branch", "--show-current"], root) or "unknown"

    # Recent commits
    log_output = _run_git([
        "log", f"-{max_commits}",
        "--pretty=format:%H|%an|%ad|%s",
        "--date=short",
    ], root)

    commits = []
    if log_output:
        for line in log_output.splitlines():
            parts = line.split("|", 3)
            if len(parts) == 4:
                hash_, author, date, message = parts
                # Get files changed in this commit
                files_output = _run_git(
                    ["diff-tree", "--no-commit-id", "-r", "--name-only", hash_],
                    root,
                ) or ""
                files = [f for f in files_output.splitlines() if f][:10]
                commits.append(GitCommit(
                    hash=hash_[:8], author=author, date=date,
                    message=message, files_changed=files,
                ))

    # Uncommitted changes
    status_output = _run_git(["status", "--porcelain"], root) or ""
    uncommitted = []
    for line in status_output.splitlines():
        if len(line) > 3:
            uncommitted.append(line[3:].strip())

    return GitInfo(
        branch=branch,
        commits=commits,
        uncommitted_files=uncommitted[:20],
        is_git_repo=True,
    )


def format_recent_changes(git_info: GitInfo) -> str:
    """Format git info into a markdown section."""
    if not git_info.is_git_repo:
        return "_(No git repository detected)_\n"

    lines = [f"**Branch:** `{git_info.branch}`\n"]

    if git_info.uncommitted_files:
        lines.append("**Uncommitted changes:**")
        for f in git_info.uncommitted_files[:10]:
            lines.append(f"- `{f}`")
        lines.append("")

    if git_info.commits:
        lines.append("**Recent commits:**")
        for c in git_info.commits[:8]:
            files_hint = f" _(+{len(c.files_changed)} files)_" if c.files_changed else ""
            lines.append(f"- `{c.date}` **{c.hash}** {c.message}{files_hint}")
            for f in c.files_changed[:3]:
                lines.append(f"  - `{f}`")

    return "\n".join(lines)
