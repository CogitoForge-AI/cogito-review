from coreview_shared.ci.bitbucket_cloud import BitbucketCloudCIProvider
from coreview_shared.ci.bitbucket_dc import BitbucketDataCenterCIProvider
from coreview_shared.ci.github import GitHubCIProvider
from coreview_shared.ci.gitlab import GitLabCIProvider
from coreview_shared.ci.noop import NoOpCIProvider
from coreview_shared.git.azure_devops import AzureDevOpsProvider
from coreview_shared.git.bitbucket_cloud import BitbucketCloudProvider
from coreview_shared.git.bitbucket_dc import BitbucketDataCenterProvider
from coreview_shared.git.github import GitHubProvider
from coreview_shared.git.gitlab import GitLabProvider
from coreview_shared.git.runtime_config import ReviewRuntimeConfig
from coreview_shared.providers import ProviderBundle

_GIT_PROVIDERS: dict[str, type] = {
    "github": GitHubProvider,
    "azure-devops": AzureDevOpsProvider,
    "gitlab": GitLabProvider,
    "bitbucket": BitbucketCloudProvider,
    "bitbucket-dc": BitbucketDataCenterProvider,
}


def build_git_provider(runtime: ReviewRuntimeConfig):
    git_cls = _GIT_PROVIDERS.get(runtime.git_provider)
    if git_cls is None:
        msg = f"Unsupported git provider: {runtime.git_provider}"
        raise NotImplementedError(msg)

    if git_cls is GitHubProvider:
        return GitHubProvider(token=runtime.github_token)
    if git_cls is GitLabProvider:
        return GitLabProvider(
            token=runtime.gitlab_token,
            base_url=runtime.gitlab_base_url,
        )
    if git_cls is BitbucketCloudProvider:
        return BitbucketCloudProvider(token=runtime.bitbucket_token)
    if git_cls is BitbucketDataCenterProvider:
        return BitbucketDataCenterProvider(
            token=runtime.bitbucket_dc_token,
            base_url=runtime.bitbucket_dc_base_url,
        )
    return AzureDevOpsProvider(
        pat=runtime.ado_pat,
        organization=runtime.ado_organization,
        project=runtime.ado_project,
        use_bearer=runtime.ado_use_bearer,
    )


def build_ci_provider(runtime: ReviewRuntimeConfig):
    if runtime.git_provider == "github":
        return GitHubCIProvider(token=runtime.github_token)
    if runtime.git_provider == "gitlab":
        return GitLabCIProvider(
            token=runtime.gitlab_token,
            base_url=runtime.gitlab_base_url,
        )
    if runtime.git_provider == "bitbucket":
        return BitbucketCloudCIProvider(token=runtime.bitbucket_token)
    if runtime.git_provider == "bitbucket-dc":
        return BitbucketDataCenterCIProvider(
            token=runtime.bitbucket_dc_token,
            base_url=runtime.bitbucket_dc_base_url,
        )
    return NoOpCIProvider()


def build_git_ci_bundle(runtime: ReviewRuntimeConfig) -> ProviderBundle:
    return ProviderBundle(
        git=build_git_provider(runtime),
        ci=build_ci_provider(runtime),
    )
