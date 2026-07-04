from coreview_shared.git.capabilities import (
    AuthType,
    CredentialMethod,
    get_capabilities,
    list_all_capabilities,
)


def test_list_all_capabilities_includes_supported_providers() -> None:
    providers = {caps.git_provider for caps in list_all_capabilities()}
    assert providers == {
        "github",
        "gitlab",
        "azure-devops",
        "bitbucket",
        "bitbucket-dc",
    }


def test_github_supports_app_connection_and_pat_repo() -> None:
    caps = get_capabilities("github")
    assert AuthType.APP in caps.connection_methods
    assert CredentialMethod.CONNECTION in caps.repo_methods
    assert CredentialMethod.PAT in caps.repo_methods
    assert caps.pat_repo_only is False


def test_bitbucket_dc_is_pat_repo_only() -> None:
    caps = get_capabilities("bitbucket-dc")
    assert caps.connection_methods == frozenset()
    assert caps.repo_methods == frozenset({CredentialMethod.PAT})
    assert caps.pat_repo_only is True
