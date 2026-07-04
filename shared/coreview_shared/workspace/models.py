from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class WorkspaceSpec:
    review_id: str
    repo_full_name: str
    pr_number: int
    head_sha: str
    head_ref: str = ""


def workspace_spec_with_metadata(
    spec: WorkspaceSpec,
    *,
    head_sha: str,
    head_ref: str = "",
) -> WorkspaceSpec:
    """Return a workspace spec enriched with provider PR metadata."""

    return WorkspaceSpec(
        review_id=spec.review_id,
        repo_full_name=spec.repo_full_name,
        pr_number=spec.pr_number,
        head_sha=head_sha or spec.head_sha,
        head_ref=head_ref,
    )


@dataclass(frozen=True, slots=True)
class Workspace:
    path: Path
    spec: WorkspaceSpec


@dataclass(frozen=True, slots=True)
class PreparedWorkspace:
    """Concrete local workspace artifacts produced by the git adapter."""

    repo_base: Path
    mirror_path: Path
    worktree_path: Path
    workspace: Workspace
