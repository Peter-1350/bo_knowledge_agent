"""Read-only workspace inspection tool."""

from __future__ import annotations

from pathlib import Path

from smolagents import tool

from tools.project_initialization import SUPPORTED_SUFFIXES


def create_list_workspace_files_tool(workspace_root: str | Path):
    """Create the read-only list_workspace_files Tool."""

    workspace = Path(workspace_root).expanduser().resolve()
    project_root = (workspace / "project").resolve()

    @tool
    def list_workspace_files() -> str:
        """List the source files available under the workspace.

        Call this before initialize_project when the exact file names are unknown,
        and use the returned relative paths as source_files instead of guessing.
        """
        entries = sorted(
            f"- {path.relative_to(workspace)} ({path.stat().st_size} bytes)"
            for path in workspace.rglob("*")
            if path.is_file()
            and path.suffix.lower() in SUPPORTED_SUFFIXES
            and project_root not in path.resolve().parents
        )
        if not entries:
            return f"No .md/.txt/.xlsx source files found under {workspace}"
        return "Source files under the workspace:\n" + "\n".join(entries)

    return list_workspace_files
