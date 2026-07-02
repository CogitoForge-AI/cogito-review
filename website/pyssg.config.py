from __future__ import annotations

from pyssg.presets import docs
from pyssg.plugins import asset_copy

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
)

plugins = []
for plugin in site_config.plugins:
    if plugin.name == "asset_copy":
        plugins.append(asset_copy(mounts=[("static", "/")]))
        continue
    plugins.append(plugin)

site_config.plugins = plugins
config = site_config
