from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from coreview_shared.git.capabilities import CredentialMethod

from app.repositories.git_provider_connections import GitProviderConnectionRow
from app.repositories.repo_integrations import RepoIntegrationRow
from app.services.ado_webhook_provisioning import (
    AdoWebhookProvisionError,
    ado_oauth_webhook_auto_provision_enabled,
    provision_ado_service_hooks,
)
from app.services.bitbucket_webhook_provisioning import (
    BitbucketWebhookProvisionError,
    bitbucket_oauth_webhook_auto_provision_enabled,
    provision_bitbucket_repo_webhook,
)
from app.services.github_webhook_provisioning import (
    GitHubWebhookProvisionError,
    github_oauth_webhook_auto_provision_enabled,
    provision_github_repo_webhook,
)
from app.services.gitlab_webhook_provisioning import (
    GitLabWebhookProvisionError,
    gitlab_oauth_webhook_auto_provision_enabled,
    provision_gitlab_project_webhook,
)


@dataclass(frozen=True, slots=True)
class WebhookCreatePlan:
    auto_provision: bool = False
    github_webhook_secret: str = ""
    gitlab_webhook_secret: str = ""
    ado_webhook_username: str = ""
    ado_webhook_password: str = ""
    bitbucket_webhook_secret: str = ""
    bitbucket_dc_webhook_username: str = ""
    bitbucket_dc_webhook_password: str = ""


class WebhookStrategy(Protocol):
    def build_url(
        self,
        integration: RepoIntegrationRow,
        *,
        connection: GitProviderConnectionRow | None = None,
    ) -> str: ...

    def plan_on_create(
        self,
        *,
        git_provider: str,
        credential_method: str,
        connection: GitProviderConnectionRow | None,
        repo_full_name: str,
        github_webhook_secret: str,
        gitlab_webhook_secret: str,
        ado_webhook_username: str,
        ado_webhook_password: str,
        bitbucket_webhook_secret: str,
        bitbucket_dc_webhook_username: str,
        bitbucket_dc_webhook_password: str,
    ) -> WebhookCreatePlan: ...

    async def auto_provision(
        self,
        conn,
        *,
        integration: RepoIntegrationRow,
        connection: GitProviderConnectionRow,
        gitlab_base_url: str,
    ) -> dict[str, object]: ...


def build_webhook_url(
    integration: RepoIntegrationRow,
    *,
    connection: GitProviderConnectionRow | None = None,
) -> str:
    if (
        integration.credential_method == CredentialMethod.CONNECTION
        and integration.git_provider == "github"
        and connection is not None
        and connection.auth_type == "app"
    ):
        return "/api/v1/webhooks/github/app"
    provider_paths = {
        "azure-devops": "azure-devops",
        "gitlab": "gitlab",
        "bitbucket": "bitbucket",
        "bitbucket-dc": "bitbucket-dc",
    }
    provider_path = provider_paths.get(integration.git_provider, "github")
    return f"/api/v1/webhooks/{provider_path}/{integration.id}"


def plan_webhook_on_create(
    *,
    git_provider: str,
    credential_method: str,
    connection: GitProviderConnectionRow | None,
    repo_full_name: str,
    github_webhook_secret: str = "",
    gitlab_webhook_secret: str = "",
    ado_webhook_username: str = "",
    ado_webhook_password: str = "",
    bitbucket_webhook_secret: str = "",
    bitbucket_dc_webhook_username: str = "",
    bitbucket_dc_webhook_password: str = "",
) -> WebhookCreatePlan:
    if credential_method == CredentialMethod.PAT:
        if git_provider == "github" and not github_webhook_secret.strip():
            msg = "Webhook secret is required for GitHub PAT repository integrations."
            raise ValueError(msg)
        if git_provider == "gitlab" and not gitlab_webhook_secret.strip():
            msg = (
                "Webhook signing token is required for GitLab PAT "
                "repository integrations."
            )
            raise ValueError(msg)
        if git_provider == "azure-devops" and (
            not ado_webhook_username.strip() or not ado_webhook_password.strip()
        ):
            msg = (
                "Webhook username and password are required for Azure DevOps PAT "
                "repository integrations."
            )
            raise ValueError(msg)
        if git_provider == "bitbucket" and not bitbucket_webhook_secret.strip():
            msg = (
                "Webhook secret is required for Bitbucket App Password repository "
                "integrations."
            )
            raise ValueError(msg)
        if git_provider == "bitbucket-dc" and (
            not bitbucket_dc_webhook_username.strip()
            or not bitbucket_dc_webhook_password.strip()
        ):
            msg = (
                "Webhook username and password are required for Bitbucket DC PAT "
                "repository integrations."
            )
            raise ValueError(msg)
        return WebhookCreatePlan(
            github_webhook_secret=github_webhook_secret.strip(),
            gitlab_webhook_secret=gitlab_webhook_secret.strip(),
            ado_webhook_username=ado_webhook_username.strip(),
            ado_webhook_password=ado_webhook_password.strip(),
            bitbucket_webhook_secret=bitbucket_webhook_secret.strip(),
            bitbucket_dc_webhook_username=bitbucket_dc_webhook_username.strip(),
            bitbucket_dc_webhook_password=bitbucket_dc_webhook_password.strip(),
        )

    if connection is None:
        msg = "Git connection is required for connection-based repository integrations"
        raise ValueError(msg)

    if git_provider == "gitlab":
        auto = gitlab_oauth_webhook_auto_provision_enabled(connection)
        if connection.auth_type == "oauth" and auto:
            if not repo_full_name.strip():
                msg = (
                    "Repository path is required to configure a GitLab project webhook."
                )
                raise ValueError(msg)
            return WebhookCreatePlan(auto_provision=True)
        if not gitlab_webhook_secret.strip():
            msg = (
                "Webhook signing token is required for GitLab repository integrations."
            )
            raise ValueError(msg)
        return WebhookCreatePlan(gitlab_webhook_secret=gitlab_webhook_secret.strip())

    if git_provider == "azure-devops":
        auto = ado_oauth_webhook_auto_provision_enabled(connection)
        if connection.auth_type == "oauth" and auto:
            if not repo_full_name.strip():
                msg = (
                    "Repository path is required to configure Azure DevOps "
                    "service hooks."
                )
                raise ValueError(msg)
            return WebhookCreatePlan(auto_provision=True)
        if not ado_webhook_username.strip() or not ado_webhook_password.strip():
            msg = (
                "Webhook username and password are required for Azure DevOps "
                "repository integrations."
            )
            raise ValueError(msg)
        return WebhookCreatePlan(
            ado_webhook_username=ado_webhook_username.strip(),
            ado_webhook_password=ado_webhook_password.strip(),
        )

    if git_provider == "bitbucket":
        auto = bitbucket_oauth_webhook_auto_provision_enabled(connection)
        if connection.auth_type == "oauth" and auto:
            if not repo_full_name.strip():
                msg = (
                    "Repository path is required to configure a Bitbucket "
                    "repository webhook."
                )
                raise ValueError(msg)
            return WebhookCreatePlan(auto_provision=True)
        if not bitbucket_webhook_secret.strip():
            msg = "Webhook secret is required for Bitbucket repository integrations."
            raise ValueError(msg)
        return WebhookCreatePlan(
            bitbucket_webhook_secret=bitbucket_webhook_secret.strip()
        )

    if git_provider == "github" and connection.auth_type == "oauth":
        auto = github_oauth_webhook_auto_provision_enabled(connection)
        if auto:
            if not repo_full_name.strip():
                msg = (
                    "Repository path is required to configure a GitHub "
                    "repository webhook."
                )
                raise ValueError(msg)
            return WebhookCreatePlan(auto_provision=True)
        if not github_webhook_secret.strip():
            msg = "Webhook secret is required for GitHub repository integrations."
            raise ValueError(msg)
        return WebhookCreatePlan(github_webhook_secret=github_webhook_secret.strip())

    if git_provider == "github" and connection.auth_type == "app":
        return WebhookCreatePlan()

    if git_provider == "github" and not github_webhook_secret.strip():
        msg = "Webhook secret is required for GitHub PAT repository integrations."
        raise ValueError(msg)

    return WebhookCreatePlan(github_webhook_secret=github_webhook_secret.strip())


async def apply_webhook_auto_provision(
    conn,
    *,
    integration: RepoIntegrationRow,
    connection: GitProviderConnectionRow,
    gitlab_base_url: str,
    plan: WebhookCreatePlan,
) -> dict[str, object]:
    if not plan.auto_provision:
        return {}

    provider = integration.git_provider
    if provider == "gitlab":
        signing_token = await provision_gitlab_project_webhook(
            conn,
            connection=connection,
            instance_url=gitlab_base_url,
            repo_full_name=integration.repo_full_name,
            integration_id=integration.id,
        )
        return {"gitlab_webhook_secret": signing_token}

    if provider == "azure-devops":
        username, password, subscription_ids = await provision_ado_service_hooks(
            conn,
            connection=connection,
            repo_full_name=integration.repo_full_name,
            integration_id=integration.id,
        )
        return {
            "ado_webhook_username": username,
            "ado_webhook_password": password,
            "ado_service_hook_ids": subscription_ids,
        }

    if provider == "bitbucket":
        webhook_secret = await provision_bitbucket_repo_webhook(
            conn,
            connection=connection,
            repo_full_name=integration.repo_full_name,
            integration_id=integration.id,
        )
        return {"bitbucket_webhook_secret": webhook_secret}

    if provider == "github":
        webhook_secret = await provision_github_repo_webhook(
            conn,
            connection=connection,
            repo_full_name=integration.repo_full_name,
            integration_id=integration.id,
        )
        return {"github_webhook_secret": webhook_secret}

    return {}


__all__ = [
    "AdoWebhookProvisionError",
    "BitbucketWebhookProvisionError",
    "GitHubWebhookProvisionError",
    "GitLabWebhookProvisionError",
    "WebhookCreatePlan",
    "apply_webhook_auto_provision",
    "build_webhook_url",
    "plan_webhook_on_create",
]
