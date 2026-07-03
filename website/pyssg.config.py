from __future__ import annotations

from pyssg.contrib.llms import llms
from pyssg.presets import docs
from pyssg.plugins import asset_copy

# Site-root publish files (CNAME, favicon, images, ...) live under website/static/
# and are mirrored into dist/ by the asset_copy mount below.
_STATIC_PUBLISH_MOUNTS = [
    ("static", "/"),
]


def _with_static_publish_mounts(plugins):
    configured = []
    for plugin in plugins:
        if plugin.name == "asset_copy":
            configured.append(asset_copy(mounts=_STATIC_PUBLISH_MOUNTS))
            continue
        configured.append(plugin)
    return configured


site_config = docs(
    site={
        "title": "Cogito Review",
        "description": (
            "Self-hosted AI-assisted code review for pull requests and merge "
            "requests."
        ),
        "repo_url": "https://github.com/CogitoForge-AI/cogito-review",
        "menu_order": [
            "",
            "getting-started",
            "deployment",
            "architecture",
            "security",
            "operations",
            "reference",
        ],
    },
    base_url="https://review.cogito-ai.org",
    layout="layout/theme",
    extra_plugins=[
        # /llms.txt, /llms-full.txt and per-page .md for AI/IDE agents.
        llms(markdown_pages=True),
    ],
)

site_config.plugins = _with_static_publish_mounts(site_config.plugins)
config = site_config
