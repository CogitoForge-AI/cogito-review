from __future__ import annotations

import json
import logging

from coreview_shared.agent.factory import build_review_agent
from coreview_shared.agent.models import LlmCallUsage
from coreview_shared.git.comment_reply_factory import build_comment_reply_publisher
from coreview_shared.git.runtime_config import ReviewRuntimeConfig
from coreview_shared.schemas.review_callback import (
    ReviewCallbackLlmCallUsage,
    ReviewCallbackTokenUsage,
)

from app.config import AgentSettings, get_agent_settings
from app.services.review_context import build_review_context, cleanup_review_context
from app.services.review_reporter import ReviewReporter

logger = logging.getLogger(__name__)

COGITO_REVIEW_REPO_URL = "https://github.com/CogitoForge-AI/cogito-review"
_REPLY_FOOTER = f"\n\n---\n\n*Reply from [Cogito Review]({COGITO_REVIEW_REPO_URL}).*"


def _build_token_usage(
    context,
    llm_calls: tuple[LlmCallUsage, ...],
) -> ReviewCallbackTokenUsage | None:
    if not llm_calls:
        return None
    config = context.agent_config
    return ReviewCallbackTokenUsage(
        llm_provider_id=str(getattr(config, "llm_provider_id", "")),
        model=str(getattr(config, "model", "")),
        calls=[
            ReviewCallbackLlmCallUsage(
                call_index=call.call_index,
                input_tokens=call.input_tokens,
                output_tokens=call.output_tokens,
                total_tokens=call.total_tokens,
                reason=call.reason,
            )
            for call in llm_calls
        ],
    )


def _parse_followup_context(settings: AgentSettings) -> dict:
    try:
        parsed = json.loads(settings.followup_context or "{}")
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _runtime_from_settings(settings: AgentSettings) -> ReviewRuntimeConfig:
    return ReviewRuntimeConfig(
        git_provider=settings.git_provider,
        github_webhook_secret="",
        github_token=settings.github_token,
        llm_provider_id=settings.llm_provider_id,
        llm_base_url=settings.llm_base_url,
        llm_api_token=settings.llm_api_token,
        llm_model=settings.llm_model,
        opencode_model=settings.resolved_opencode_model,
        ado_organization=settings.ado_organization,
        ado_project=settings.ado_project,
        ado_pat=settings.ado_pat,
        ado_use_bearer=settings.ado_use_bearer,
        gitlab_base_url=settings.gitlab_base_url,
        gitlab_token=settings.gitlab_token,
        bitbucket_token=settings.bitbucket_token,
        bitbucket_dc_base_url=settings.bitbucket_dc_base_url,
        bitbucket_dc_token=settings.bitbucket_dc_token,
    )


async def execute_followup_logic(review_id: str) -> None:
    settings = get_agent_settings()
    if settings.review_id.strip() != review_id:
        settings = settings.model_copy(update={"review_id": review_id})
    context = None
    review_agent = None
    reporter = ReviewReporter()
    try:
        context = await build_review_context(review_id, settings)
        if context.prepared_review is None:
            msg = "Prepared review was not created"
            raise RuntimeError(msg)
        followup_context = _parse_followup_context(settings)
        review_agent = build_review_agent(context.agent_kind, context.agent_config)
        await reporter.send_callback("review.started", context)
        await review_agent.setup()
        publisher = build_comment_reply_publisher(_runtime_from_settings(settings))
        thread_messages = await publisher.fetch_thread_messages(
            settings.repo_full_name,
            settings.pr_number,
            thread_root_comment_id=settings.thread_root_remote_comment_id,
            comment_kind=settings.comment_kind or "inline",  # type: ignore[arg-type]
        )
        serialized_thread = [
            {
                "actor_login": message.actor_login,
                "body": message.body,
            }
            for message in thread_messages
        ]
        reply_text, llm_calls = await review_agent.run_comment_followup(
            context.prepared_review.workspace.workspace,
            finding_title=str(followup_context.get("finding_title") or ""),
            finding_body=str(followup_context.get("finding_body") or ""),
            trigger_body=settings.trigger_body,
            thread_messages=serialized_thread,
            file_path=followup_context.get("file_path"),
            line_start=followup_context.get("line_start"),
        )
        body = reply_text.strip()
        if _REPLY_FOOTER.strip() not in body:
            body = f"{body}{_REPLY_FOOTER}"
        comment_kind = settings.comment_kind or "inline"
        if comment_kind == "summary":
            artifact = await publisher.post_summary_thread_reply(
                settings.repo_full_name,
                settings.pr_number,
                thread_root_comment_id=settings.thread_root_remote_comment_id,
                body=body,
            )
        else:
            artifact = await publisher.post_inline_thread_reply(
                settings.repo_full_name,
                settings.pr_number,
                thread_root_comment_id=settings.thread_root_remote_comment_id,
                body=body,
            )
        token_usage = _build_token_usage(context, llm_calls)
        await reporter.send_callback(
            "review.completed",
            context,
            token_usage=token_usage,
            followup_response_remote_comment_id=artifact.remote_comment_id,
            followup_response_body=body,
        )
        logger.info(
            "Follow-up review %s posted reply %s",
            review_id,
            artifact.remote_comment_id,
        )
    except Exception as exc:
        logger.exception("Follow-up review %s failed", review_id)
        if context is not None:
            try:
                token_usage = None
                if review_agent is not None and hasattr(review_agent, "_llm_calls"):
                    calls = getattr(review_agent, "_llm_calls", [])
                    token_usage = _build_token_usage(context, tuple(calls))
                await reporter.send_callback(
                    "review.failed",
                    context,
                    error=exc,
                    token_usage=token_usage,
                )
            except Exception:
                logger.exception("Failed to send review.failed callback")
        raise
    finally:
        if review_agent is not None:
            try:
                await review_agent.teardown()
            except Exception:
                logger.exception("Failed to teardown follow-up agent")
        if context is not None and context.prepared_review is not None:
            try:
                await cleanup_review_context(context)
            except Exception:
                logger.exception(
                    "Failed to cleanup worktree %s",
                    context.prepared_review.workspace.worktree_path,
                )
