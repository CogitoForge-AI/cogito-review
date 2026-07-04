from __future__ import annotations

import logging

from coreview_shared.git.comment_reply_factory import build_comment_reply_publisher

from app.repositories.reviews import ReviewRepository, ReviewRow
from app.services.git_credentials import resolve_git_credentials
from app.services.provider_resolution import resolve_llm_provider_for_repo
from app.services.review_job_prepare import resolve_repo_integration_for_review

logger = logging.getLogger(__name__)


async def enrich_followup_response_if_needed(
    conn,
    row: ReviewRow,
) -> ReviewRow:
    if row.review_type != "followup":
        return row
    if row.response_body and row.response_body.strip():
        return row
    if not row.response_remote_comment_id or row.comment_kind not in {
        "inline",
        "summary",
    }:
        return row
    if row.repo_integration_id is None:
        return row

    try:
        repo_integration = await resolve_repo_integration_for_review(
            conn,
            repo_integration_id=row.repo_integration_id,
            repo_full_name=row.repo_full_name,
        )
        git_credentials = await resolve_git_credentials(conn, repo_integration)
        llm_provider = await resolve_llm_provider_for_repo(conn, repo_integration)
        if llm_provider is None:
            return row
        from coreview_shared.git.runtime_config import ReviewRuntimeConfig

        runtime = ReviewRuntimeConfig(
            git_provider=repo_integration.git_provider,
            github_webhook_secret="",
            github_token=git_credentials.github_token,
            llm_provider_id=llm_provider.provider_id,
            llm_base_url=llm_provider.base_url,
            llm_api_token=llm_provider.api_token,
            llm_model=llm_provider.model,
            opencode_model=llm_provider.resolved_opencode_model,
            ado_organization=repo_integration.ado_organization,
            ado_project=repo_integration.ado_project,
            ado_pat=git_credentials.ado_pat,
            ado_use_bearer=git_credentials.ado_use_bearer,
            gitlab_base_url=repo_integration.gitlab_base_url
            or git_credentials.gitlab_base_url,
            gitlab_token=git_credentials.gitlab_token,
            bitbucket_token=git_credentials.bitbucket_token,
            bitbucket_dc_base_url=repo_integration.bitbucket_dc_base_url
            or git_credentials.bitbucket_dc_base_url,
            bitbucket_dc_token=git_credentials.bitbucket_dc_token,
        )
        publisher = build_comment_reply_publisher(runtime)
        if row.thread_root_remote_comment_id is None:
            return row
        messages = await publisher.fetch_thread_messages(
            row.repo_full_name,
            row.pr_number,
            thread_root_comment_id=row.thread_root_remote_comment_id,
            comment_kind=row.comment_kind,  # type: ignore[arg-type]
        )
        target_id = row.response_remote_comment_id.strip()
        body = next(
            (
                message.body
                for message in messages
                if message.remote_comment_id == target_id
            ),
            None,
        )
        if not body or not body.strip():
            return row
        await ReviewRepository(conn).update_followup_response(
            row.id,
            response_remote_comment_id=target_id,
            response_body=body.strip(),
        )
        return await ReviewRepository(conn).get(row.id) or row
    except Exception:
        logger.exception(
            "Failed to backfill follow-up response body for review %s",
            row.id,
        )
        return row
