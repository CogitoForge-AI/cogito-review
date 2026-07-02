# Website

This directory contains the public documentation site for Cogito Review.

## Why the site is not a workspace dependency

Cogito Publish currently documents Python 3.13+ as its runtime requirement.
The main monorepo currently targets Python 3.11+, and local environments in
this repository may be older than that.

To avoid forcing a Python upgrade on every contributor, the website build uses
an explicit external tool invocation instead of adding Cogito Publish to the
workspace dependencies.

## Prerequisites

- `uv`
- Python 3.13+ available to `uv`

## Build locally

```bash
uvx --python 3.13 --from git+https://github.com/CogitoForge-AI/cogito-publish \
  cogito-publish --site website build
```

## Serve locally

```bash
uvx --python 3.13 --from git+https://github.com/CogitoForge-AI/cogito-publish \
  cogito-publish --site website serve
```

The generated output is written to `website/dist/`.

## Static publish files

Files that must exist at the site root after build, such as `CNAME`, live in
`website/static/` and are copied into `website/dist/` by the `asset_copy`
plugin configured in `pyssg.config.py`.

The GitHub Pages workflow also writes `website/dist/CNAME` after the build,
matching the deploy pattern used by
[Cogito Publish](https://github.com/CogitoForge-AI/cogito-publish/blob/main/.github/workflows/deploy-docs.yml).
