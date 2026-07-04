from __future__ import annotations

from coreview_shared.git.comment_reply import (
    CommentReplyPublisher,
    UnsupportedCommentReplyPublisher,
)
from coreview_shared.git.comment_reply_parse import (
    CommentReplyParser,
    GitHubCommentReplyParser,
    UnsupportedCommentReplyParser,
)
from coreview_shared.git.runtime_config import ReviewRuntimeConfig

_REPLY_PUBLISHERS: dict[str, type] = {}
_REPLY_PARSERS: dict[str, CommentReplyParser] = {
    "github": GitHubCommentReplyParser(),
    "gitlab": UnsupportedCommentReplyParser("gitlab"),
    "azure-devops": UnsupportedCommentReplyParser("azure-devops"),
    "bitbucket": UnsupportedCommentReplyParser("bitbucket"),
    "bitbucket-dc": UnsupportedCommentReplyParser("bitbucket-dc"),
}


def register_comment_reply_publisher(
    git_provider: str,
    publisher_cls: type,
) -> None:
    _REPLY_PUBLISHERS[git_provider] = publisher_cls


def register_comment_reply_parser(
    git_provider: str,
    parser: CommentReplyParser,
) -> None:
    _REPLY_PARSERS[git_provider] = parser


def build_comment_reply_publisher(
    runtime: ReviewRuntimeConfig,
) -> CommentReplyPublisher:
    from coreview_shared.git.github_comment_reply import GitHubCommentReplyPublisher

    register_comment_reply_publisher("github", GitHubCommentReplyPublisher)
    publisher_cls = _REPLY_PUBLISHERS.get(runtime.git_provider)
    if publisher_cls is GitHubCommentReplyPublisher:
        return GitHubCommentReplyPublisher(token=runtime.github_token)
    if publisher_cls is not None:
        return publisher_cls(runtime)
    return UnsupportedCommentReplyPublisher(runtime.git_provider)


def get_comment_reply_parser(git_provider: str) -> CommentReplyParser:
    parser = _REPLY_PARSERS.get(git_provider)
    if parser is None:
        return UnsupportedCommentReplyParser(git_provider)
    return parser
