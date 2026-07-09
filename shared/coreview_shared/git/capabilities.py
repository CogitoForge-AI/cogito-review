from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class AuthType(StrEnum):
    APP = "app"
    OAUTH = "oauth"


class CredentialMethod(StrEnum):
    CONNECTION = "connection"
    PAT = "pat"


class InstanceUrlKind(StrEnum):
    NONE = "none"
    URL = "url"
    ORG = "org"
    WORKSPACE = "workspace"


@dataclass(frozen=True, slots=True)
class GitProviderCapabilities:
    git_provider: str
    connection_methods: frozenset[AuthType]
    repo_methods: frozenset[CredentialMethod]
    instance_url_kind: InstanceUrlKind
    pat_repo_only: bool = False
    connection_method_stubs: frozenset[AuthType] = frozenset()


_CAPABILITIES: dict[str, GitProviderCapabilities] = {
    "github": GitProviderCapabilities(
        git_provider="github",
        connection_methods=frozenset({AuthType.APP, AuthType.OAUTH}),
        repo_methods=frozenset({CredentialMethod.CONNECTION, CredentialMethod.PAT}),
        instance_url_kind=InstanceUrlKind.NONE,
        connection_method_stubs=frozenset(),
    ),
    "gitlab": GitProviderCapabilities(
        git_provider="gitlab",
        connection_methods=frozenset({AuthType.OAUTH}),
        repo_methods=frozenset({CredentialMethod.CONNECTION, CredentialMethod.PAT}),
        instance_url_kind=InstanceUrlKind.URL,
    ),
    "azure-devops": GitProviderCapabilities(
        git_provider="azure-devops",
        connection_methods=frozenset({AuthType.OAUTH}),
        repo_methods=frozenset({CredentialMethod.CONNECTION, CredentialMethod.PAT}),
        instance_url_kind=InstanceUrlKind.ORG,
        connection_method_stubs=frozenset({AuthType.APP}),
    ),
    "bitbucket": GitProviderCapabilities(
        git_provider="bitbucket",
        connection_methods=frozenset({AuthType.OAUTH}),
        repo_methods=frozenset({CredentialMethod.CONNECTION, CredentialMethod.PAT}),
        instance_url_kind=InstanceUrlKind.WORKSPACE,
        connection_method_stubs=frozenset({AuthType.APP}),
    ),
    "bitbucket-dc": GitProviderCapabilities(
        git_provider="bitbucket-dc",
        connection_methods=frozenset(),
        repo_methods=frozenset({CredentialMethod.PAT}),
        instance_url_kind=InstanceUrlKind.URL,
        pat_repo_only=True,
    ),
}


def list_all_capabilities() -> list[GitProviderCapabilities]:
    return list(_CAPABILITIES.values())


def get_capabilities(git_provider: str) -> GitProviderCapabilities:
    caps = _CAPABILITIES.get(git_provider)
    if caps is None:
        msg = f"Unsupported git provider: {git_provider}"
        raise ValueError(msg)
    return caps


def assert_connection_auth_type(git_provider: str, auth_type: str) -> None:
    caps = get_capabilities(git_provider)
    try:
        parsed = AuthType(auth_type)
    except ValueError as exc:
        msg = f"Unsupported connection auth_type: {auth_type}"
        raise ValueError(msg) from exc
    if parsed not in caps.connection_methods:
        msg = (
            f"Git provider {git_provider} does not support connection auth_type "
            f"{auth_type}"
        )
        raise ValueError(msg)


def assert_repo_credential_method(git_provider: str, method: str) -> None:
    caps = get_capabilities(git_provider)
    try:
        parsed = CredentialMethod(method)
    except ValueError as exc:
        msg = f"Unsupported repo credential_method: {method}"
        raise ValueError(msg) from exc
    if parsed not in caps.repo_methods:
        msg = (
            f"Git provider {git_provider} does not support repo credential_method "
            f"{method}"
        )
        raise ValueError(msg)


def is_connection_auth_type_implemented(git_provider: str, auth_type: AuthType) -> bool:
    caps = get_capabilities(git_provider)
    return auth_type in caps.connection_methods
