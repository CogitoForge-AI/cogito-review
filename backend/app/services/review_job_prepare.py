import json
from uuid import UUID

from coreview_shared.runtime.specs import ReviewJobRequest
from coreview_shared.schemas.execution_contracts import (
    CallbackConfig,
    CredentialRefs,
    ExecutionConfig,
    FollowupContext,
    ReviewContext,
    ReviewExecutionRequest,
    RuntimeMetadata,
    SecretRef,
)

from app.config import CodeReviewSettings, get_code_review_settings
from app.repositories.repo_integrations import (
    RepoIntegrationRepository,
    RepoIntegrationRow,
)
from app.repositories.reviews import ReviewRepository, ReviewRow
from app.services.git_credentials import ResolvedGitCredentials, resolve_git_credentials
from app.services.provider_resolution import resolve_llm_provider_for_repo
from app.services.system_settings import (
    OrganizationSettingsRowProxy,
    ensure_organization_settings,
    resolve_combined_system_prompt,
)


async def resolve_repo_integration_for_review(
    conn,
    *,
    repo_integration_id: UUID | None,
    repo_full_name: str,
) -> RepoIntegrationRow:
    repo_repo = RepoIntegrationRepository(conn)
    if repo_integration_id is not None:
        row = await repo_repo.get(repo_integration_id)
        if row is not None:
            return row

    row = await repo_repo.resolve_for_repo(repo_full_name)
    if row is None:
        msg = f"No repository integration configured for {repo_full_name}"
        raise ValueError(msg)
    return row


def _callback_metadata(review: ReviewRow) -> str:
    metadata: dict[str, str] = {}
    if review.delivery_id:
        metadata["delivery_id"] = review.delivery_id
    if review.repo_integration_id is not None:
        metadata["repo_integration_id"] = str(review.repo_integration_id)
    metadata["review_type"] = review.review_type
    if review.comment_artifact_id is not None:
        metadata["comment_artifact_id"] = str(review.comment_artifact_id)
    if review.parent_review_id is not None:
        metadata["parent_review_id"] = str(review.parent_review_id)
    return json.dumps(metadata)


def build_agent_environment(
    *,
    review_id: str,
    review: ReviewRow,
    repo_integration: RepoIntegrationRow,
    llm_provider,
    git_credentials: ResolvedGitCredentials,
    infra: CodeReviewSettings,
    org_settings: OrganizationSettingsRowProxy,
) -> dict[str, str]:
    if not infra.agent_callback_url.strip():
        msg = "COGITO_REVIEW_AGENT_CALLBACK_URL is not configured"
        raise ValueError(msg)
    if not infra.agent_callback_secret.strip():
        msg = "COGITO_REVIEW_AGENT_CALLBACK_SECRET is not configured"
        raise ValueError(msg)

    gitlab_base_url = repo_integration.gitlab_base_url.strip()
    if not gitlab_base_url:
        gitlab_base_url = git_credentials.gitlab_base_url
    bitbucket_dc_base_url = repo_integration.bitbucket_dc_base_url.strip()
    if not bitbucket_dc_base_url:
        bitbucket_dc_base_url = git_credentials.bitbucket_dc_base_url

    system_prompt = resolve_combined_system_prompt(
        org_settings.default_system_prompt,
        repo_integration.system_prompt,
    )

    env: dict[str, str] = {
        "COGITO_REVIEW_REPO_FULL_NAME": review.repo_full_name,
        "COGITO_REVIEW_PR_NUMBER": str(review.pr_number),
        "COGITO_REVIEW_HEAD_SHA": review.head_sha,
        "COGITO_REVIEW_GIT_PROVIDER": repo_integration.git_provider,
        "COGITO_REVIEW_GITHUB_TOKEN": git_credentials.github_token,
        "COGITO_REVIEW_LLM_PROVIDER_ID": llm_provider.provider_id,
        "COGITO_REVIEW_LLM_BASE_URL": llm_provider.base_url,
        "COGITO_REVIEW_LLM_API_TOKEN": llm_provider.api_token,
        "COGITO_REVIEW_LLM_MODEL": llm_provider.model,
        "COGITO_REVIEW_OPENCODE_MODEL": llm_provider.resolved_opencode_model,
        "COGITO_REVIEW_OPENCODE_AGENT": org_settings.opencode_agent,
        "COGITO_REVIEW_REVIEW_TIMEOUT_SECONDS": str(
            org_settings.review_timeout_seconds
        ),
        "COGITO_REVIEW_OPENCODE_LOG_LEVEL": org_settings.opencode_log_level,
        "COGITO_REVIEW_WORKSPACE_ROOT": infra.workspace_root,
        "COGITO_REVIEW_REVIEW_ID": review_id,
        "COGITO_REVIEW_CALLBACK_URL": infra.agent_callback_url,
        "COGITO_REVIEW_CALLBACK_SECRET": infra.agent_callback_secret,
        "COGITO_REVIEW_CALLBACK_METADATA": _callback_metadata(review),
        "PYTHONUNBUFFERED": "1",
    }
    if system_prompt:
        env["COGITO_REVIEW_SYSTEM_PROMPT"] = system_prompt
    if review.review_type == "followup":
        env["COGITO_REVIEW_REVIEW_TYPE"] = "followup"
        if review.parent_review_id is not None:
            env["COGITO_REVIEW_PARENT_REVIEW_ID"] = str(review.parent_review_id)
        if review.comment_artifact_id is not None:
            env["COGITO_REVIEW_COMMENT_ARTIFACT_ID"] = str(review.comment_artifact_id)
        if review.thread_root_remote_comment_id:
            env["COGITO_REVIEW_THREAD_ROOT_REMOTE_COMMENT_ID"] = (
                review.thread_root_remote_comment_id
            )
        if review.trigger_body:
            env["COGITO_REVIEW_TRIGGER_BODY"] = review.trigger_body
        if review.comment_kind:
            env["COGITO_REVIEW_COMMENT_KIND"] = review.comment_kind
        env["COGITO_REVIEW_OPENCODE_AGENT"] = "comment-responder"
        env["COGITO_REVIEW_FOLLOWUP_CONTEXT"] = json.dumps(
            {
                **_followup_context_payload(review),
                "finding_title": "",
                "finding_body": "",
                "file_path": None,
                "line_start": None,
            }
        )
    if repo_integration.git_provider == "azure-devops":
        env["COGITO_REVIEW_ADO_ORGANIZATION"] = repo_integration.ado_organization
        env["COGITO_REVIEW_ADO_PROJECT"] = repo_integration.ado_project
        env["COGITO_REVIEW_ADO_PAT"] = git_credentials.ado_pat
        if git_credentials.ado_use_bearer:
            env["COGITO_REVIEW_ADO_USE_BEARER"] = "true"
    if repo_integration.git_provider == "gitlab":
        env["COGITO_REVIEW_GITLAB_BASE_URL"] = gitlab_base_url
        env["COGITO_REVIEW_GITLAB_TOKEN"] = git_credentials.gitlab_token
    if repo_integration.git_provider == "bitbucket":
        env["COGITO_REVIEW_BITBUCKET_TOKEN"] = git_credentials.bitbucket_token
    if repo_integration.git_provider == "bitbucket-dc":
        env["COGITO_REVIEW_BITBUCKET_DC_BASE_URL"] = bitbucket_dc_base_url
        env["COGITO_REVIEW_BITBUCKET_DC_TOKEN"] = git_credentials.bitbucket_dc_token
    return env


def _followup_context_payload(review: ReviewRow) -> dict[str, object]:
    return {
        "trigger_remote_comment_id": review.trigger_remote_comment_id,
        "trigger_actor_login": review.trigger_actor_login,
        "review_finding_id": (
            str(review.review_finding_id) if review.review_finding_id else None
        ),
    }


def _build_followup_context(
    review: ReviewRow,
    *,
    finding_title: str = "",
    finding_body: str = "",
    file_path: str | None = None,
    line_start: int | None = None,
) -> FollowupContext:
    if review.parent_review_id is None or review.comment_artifact_id is None:
        msg = f"Follow-up review {review.id} is missing linkage metadata"
        raise ValueError(msg)
    if not review.thread_root_remote_comment_id:
        msg = f"Follow-up review {review.id} is missing thread root comment id"
        raise ValueError(msg)
    if not review.trigger_remote_comment_id or review.trigger_body is None:
        msg = f"Follow-up review {review.id} is missing trigger metadata"
        raise ValueError(msg)
    if review.comment_kind not in {"inline", "summary"}:
        msg = f"Follow-up review {review.id} has invalid comment_kind"
        raise ValueError(msg)
    return FollowupContext(
        parent_review_id=str(review.parent_review_id),
        comment_artifact_id=str(review.comment_artifact_id),
        review_finding_id=(
            str(review.review_finding_id) if review.review_finding_id else None
        ),
        thread_root_remote_comment_id=review.thread_root_remote_comment_id,
        trigger_remote_comment_id=review.trigger_remote_comment_id,
        trigger_body=review.trigger_body,
        trigger_actor_login=review.trigger_actor_login or "",
        comment_kind=review.comment_kind,  # type: ignore[arg-type]
        finding_title=finding_title,
        finding_body=finding_body,
        file_path=file_path,
        line_start=line_start,
    )


def _secret_env_from_integration(
    *,
    review: ReviewRow,
    repo_integration: RepoIntegrationRow,
    llm_provider,
    git_credentials: ResolvedGitCredentials,
    infra: CodeReviewSettings,
    org_settings: OrganizationSettingsRowProxy,
) -> dict[str, str]:
    env = build_agent_environment(
        review_id=str(review.id),
        review=review,
        repo_integration=repo_integration,
        llm_provider=llm_provider,
        git_credentials=git_credentials,
        infra=infra,
        org_settings=org_settings,
    )
    secret_keys = {
        "COGITO_REVIEW_GITHUB_TOKEN",
        "COGITO_REVIEW_GITLAB_TOKEN",
        "COGITO_REVIEW_GITLAB_BASE_URL",
        "COGITO_REVIEW_BITBUCKET_TOKEN",
        "COGITO_REVIEW_BITBUCKET_DC_TOKEN",
        "COGITO_REVIEW_BITBUCKET_DC_BASE_URL",
        "COGITO_REVIEW_ADO_PAT",
        "COGITO_REVIEW_ADO_ORGANIZATION",
        "COGITO_REVIEW_ADO_PROJECT",
        "COGITO_REVIEW_LLM_API_TOKEN",
        "COGITO_REVIEW_CALLBACK_SECRET",
    }
    return {k: v for k, v in env.items() if k in secret_keys and v}


def build_review_execution_request(
    *,
    review_id: str,
    review: ReviewRow,
    repo_integration: RepoIntegrationRow,
    llm_provider,
    git_credentials: ResolvedGitCredentials,
    infra: CodeReviewSettings,
    org_settings: OrganizationSettingsRowProxy,
    followup: FollowupContext | None = None,
) -> ReviewExecutionRequest:
    namespace = infra.k8s_run_namespace or infra.k8s_namespace
    git_secret = SecretRef(
        name=f"review-{review_id}-git",
        key="credentials",
        namespace=namespace,
    )
    llm_secret = SecretRef(
        name=f"review-{review_id}-llm",
        key="credentials",
        namespace=namespace,
    )
    system_prompt = resolve_combined_system_prompt(
        org_settings.default_system_prompt,
        repo_integration.system_prompt,
    )
    opencode_agent = org_settings.opencode_agent
    if review.review_type == "followup":
        opencode_agent = "comment-responder"
    return ReviewExecutionRequest(
        review_id=review_id,
        review_type=review.review_type,  # type: ignore[arg-type]
        followup=followup,
        review=ReviewContext(
            repo_full_name=review.repo_full_name,
            pr_number=review.pr_number,
            head_sha=review.head_sha,
            git_provider=repo_integration.git_provider,
        ),
        callback=CallbackConfig(
            url=infra.agent_callback_url,
            secret_ref=SecretRef(
                name="review-callback",
                key="secret",
                namespace=namespace,
            ),
            metadata=json.loads(_callback_metadata(review) or "{}"),
        ),
        config=ExecutionConfig(
            workspace_root=infra.workspace_root,
            opencode_agent=opencode_agent,
            opencode_log_level=org_settings.opencode_log_level,
            review_timeout_seconds=org_settings.review_timeout_seconds,
            system_prompt=system_prompt,
            llm_provider_id=llm_provider.provider_id,
            llm_base_url=llm_provider.base_url,
            llm_model=llm_provider.model,
            opencode_model=llm_provider.resolved_opencode_model,
        ),
        credentials=CredentialRefs(
            git_credential_ref=git_secret,
            llm_credential_ref=llm_secret,
        ),
        runtime_metadata=RuntimeMetadata(
            installation_ref=infra.k8s_installation_ref,
            runtime_policy_ref=infra.k8s_runtime_policy_ref,
            scaling_policy_ref=infra.k8s_scaling_policy_ref,
            namespace=namespace,
        ),
        resolved_secret_env=_secret_env_from_integration(
            review=review,
            repo_integration=repo_integration,
            llm_provider=llm_provider,
            git_credentials=git_credentials,
            infra=infra,
            org_settings=org_settings,
        ),
    )


async def prepare_review_execution(
    conn,
    review_id: str,
    *,
    infra: CodeReviewSettings | None = None,
) -> ReviewExecutionRequest:
    infra = infra or get_code_review_settings()
    org_settings = await ensure_organization_settings(conn)

    repo = ReviewRepository(conn)
    review = await repo.get(UUID(review_id))
    if review is None:
        msg = f"Review not found: {review_id}"
        raise ValueError(msg)

    repo_integration = await resolve_repo_integration_for_review(
        conn,
        repo_integration_id=review.repo_integration_id,
        repo_full_name=review.repo_full_name,
    )
    llm_provider = await resolve_llm_provider_for_repo(conn, repo_integration)
    if llm_provider is None:
        msg = "No LLM provider configured"
        raise ValueError(msg)

    git_credentials = await resolve_git_credentials(conn, repo_integration)

    followup: FollowupContext | None = None
    if review.review_type == "followup":
        finding_title = ""
        finding_body = ""
        file_path = None
        line_start = None
        if review.review_finding_id is not None and review.parent_review_id is not None:
            findings = await repo.list_findings(review.parent_review_id)
            for finding in findings:
                if finding.id == review.review_finding_id:
                    finding_title = finding.title
                    finding_body = finding.body
                    file_path = finding.file_path
                    line_start = finding.line_start
                    break
        followup = _build_followup_context(
            review,
            finding_title=finding_title,
            finding_body=finding_body,
            file_path=file_path,
            line_start=line_start,
        )

    return build_review_execution_request(
        review_id=review_id,
        review=review,
        repo_integration=repo_integration,
        llm_provider=llm_provider,
        git_credentials=git_credentials,
        infra=infra,
        org_settings=org_settings,
        followup=followup,
    )


async def prepare_review_job(
    conn,
    review_id: str,
    *,
    infra: CodeReviewSettings | None = None,
) -> ReviewJobRequest:
    infra = infra or get_code_review_settings()
    org_settings = await ensure_organization_settings(conn)

    repo = ReviewRepository(conn)
    review = await repo.get(UUID(review_id))
    if review is None:
        msg = f"Review not found: {review_id}"
        raise ValueError(msg)

    repo_integration = await resolve_repo_integration_for_review(
        conn,
        repo_integration_id=review.repo_integration_id,
        repo_full_name=review.repo_full_name,
    )
    llm_provider = await resolve_llm_provider_for_repo(conn, repo_integration)
    if llm_provider is None:
        msg = "No LLM provider configured"
        raise ValueError(msg)

    git_credentials = await resolve_git_credentials(conn, repo_integration)

    environment = build_agent_environment(
        review_id=review_id,
        review=review,
        repo_integration=repo_integration,
        llm_provider=llm_provider,
        git_credentials=git_credentials,
        infra=infra,
        org_settings=org_settings,
    )
    if review.review_type == "followup":
        finding_title = ""
        finding_body = ""
        file_path = None
        line_start = None
        if review.review_finding_id is not None and review.parent_review_id is not None:
            findings = await repo.list_findings(review.parent_review_id)
            for finding in findings:
                if finding.id == review.review_finding_id:
                    finding_title = finding.title
                    finding_body = finding.body
                    file_path = finding.file_path
                    line_start = finding.line_start
                    break
        followup = _build_followup_context(
            review,
            finding_title=finding_title,
            finding_body=finding_body,
            file_path=file_path,
            line_start=line_start,
        )
        environment["COGITO_REVIEW_FOLLOWUP_CONTEXT"] = json.dumps(
            followup.model_dump(mode="json")
        )
    return ReviewJobRequest(review_id=review_id, environment=environment)
