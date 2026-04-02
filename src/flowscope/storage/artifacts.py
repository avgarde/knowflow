"""Artifact directory management for FlowScope runs."""

from __future__ import annotations

from pathlib import Path


class ArtifactManager:
    """Manages deterministic artifact directories and writes."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def ensure_run_root(self, run_id: str) -> Path:
        """Ensure the artifact directory for a run exists."""

        run_root = self.root / run_id
        run_root.mkdir(parents=True, exist_ok=True)
        return run_root

    def ensure_category_dir(self, run_id: str, category: str) -> Path:
        """Ensure a category directory exists within a run."""

        category_dir = self.ensure_run_root(run_id) / category
        category_dir.mkdir(parents=True, exist_ok=True)
        return category_dir

    def write_text(self, run_id: str, category: str, name: str, content: str) -> str:
        """Write text content and return a stable relative artifact reference."""

        artifact_path = self.ensure_category_dir(run_id, category) / name
        artifact_path.write_text(content, encoding="utf-8")
        return str(artifact_path.relative_to(self.root))

    def write_bytes(self, run_id: str, category: str, name: str, content: bytes) -> str:
        """Write binary content and return a stable relative artifact reference."""

        artifact_path = self.ensure_category_dir(run_id, category) / name
        artifact_path.write_bytes(content)
        return str(artifact_path.relative_to(self.root))

    def resolve(self, artifact_ref: str) -> Path:
        """Resolve a relative artifact reference to an absolute path."""

        return self.root / artifact_ref
