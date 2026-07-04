from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ReviewRuntimeConfig:
    """Per-repo review credentials loaded from Postgres, not from env."""

    git_provider: str
    github_webhook_secret: str
    github_token: str
    llm_provider_id: str
    llm_base_url: str
    llm_api_token: str
    llm_model: str
    opencode_model: str = ""
    ado_organization: str = ""
    ado_project: str = ""
    ado_pat: str = ""
    ado_use_bearer: bool = False
    ado_webhook_username: str = ""
    ado_webhook_password: str = ""
    gitlab_base_url: str = ""
    gitlab_token: str = ""
    gitlab_webhook_secret: str = ""
    bitbucket_token: str = ""
    bitbucket_webhook_secret: str = ""
    bitbucket_dc_base_url: str = ""
    bitbucket_dc_token: str = ""
    bitbucket_dc_webhook_username: str = ""
    bitbucket_dc_webhook_password: str = ""

    @property
    def resolved_opencode_model(self) -> str:
        if self.opencode_model.strip():
            return self.opencode_model.strip()
        return f"{self.llm_provider_id}/{self.llm_model}"
