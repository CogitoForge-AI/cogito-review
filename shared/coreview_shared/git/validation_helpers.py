from coreview_shared.git.models import GitConfigValidationResult

_PROVIDER_LABELS: dict[str, str] = {
    "github": "GitHub",
    "gitlab": "GitLab",
    "azure-devops": "Azure DevOps",
    "bitbucket": "Bitbucket Cloud",
    "bitbucket-dc": "Bitbucket Data Center",
}


def provider_label(git_provider: str) -> str:
    return _PROVIDER_LABELS.get(git_provider, git_provider)


def validation_success(git_provider: str) -> GitConfigValidationResult:
    return GitConfigValidationResult(
        ok=True,
        message="Connection successful.",
        details={"provider": git_provider},
    )


def ensure_token_present(
    token: str,
    git_provider: str,
    *,
    token_label: str = "token",
) -> GitConfigValidationResult | None:
    if token.strip():
        return None
    label = provider_label(git_provider)
    return GitConfigValidationResult(
        ok=False,
        error_code="token_missing",
        message=f"{label} {token_label} is required for this integration.",
        details={"provider": git_provider},
    )


def result_from_http(
    status_code: int,
    *,
    git_provider: str,
    repo_full_name: str = "",
    context: str = "API",
) -> GitConfigValidationResult:
    label = provider_label(git_provider)
    details: dict[str, str] = {"provider": git_provider}
    if repo_full_name.strip():
        details["repo"] = repo_full_name.strip()

    if status_code == 401:
        if git_provider == "gitlab":
            message = (
                f"{label} token is expired or invalid. Create a new token with "
                "read_api (or api) scope and update this integration."
            )
        elif git_provider == "azure-devops":
            message = (
                f"{label} PAT is expired or invalid. Create a new PAT with "
                "Code (read) and Pull Request (read) permissions."
            )
        else:
            message = (
                f"{label} token is expired or invalid. Verify the token and "
                "update this integration."
            )
        return GitConfigValidationResult(
            ok=False,
            error_code="token_expired" if git_provider == "gitlab" else "auth_failed",
            message=message,
            details=details,
        )

    if status_code == 403:
        repo = repo_full_name.strip()
        if repo:
            message = (
                f"{label} token cannot access repository {repo}. "
                "Verify repository name and token permissions."
            )
        else:
            message = (
                f"{label} token is valid but lacks permission for {context}. "
                "Verify token scopes or permissions."
            )
        return GitConfigValidationResult(
            ok=False,
            error_code="insufficient_scope" if not repo else "repo_not_accessible",
            message=message,
            details=details,
        )

    if status_code == 404:
        repo = repo_full_name.strip()
        if repo:
            message = (
                f"{label} cannot find repository {repo}. "
                "Verify the repository name and that the token can access it."
            )
        else:
            message = f"{label} {context} was not found. Verify configuration."
        return GitConfigValidationResult(
            ok=False,
            error_code="repo_not_accessible" if repo else "invalid_config",
            message=message,
            details=details,
        )

    return GitConfigValidationResult(
        ok=False,
        error_code="auth_failed",
        message=(
            f"{label} credential check failed ({context}, HTTP {status_code}). "
            "Verify token permissions and try again."
        ),
        details=details,
    )
