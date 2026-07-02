---
title: Configure LLM providers
order: 3
---

# Configure LLM providers

Cogito Review uses reusable LLM provider profiles to supply the model endpoint configuration for review runs.

## Current model

The platform does not hard-code separate SDK integrations for every vendor. Instead, each provider is stored as an OpenAI-compatible endpoint profile that can be materialized into OpenCode configuration at runtime.

Each provider record includes:

- name
- provider id
- base URL
- API token
- model
- optional explicit OpenCode model name
- enabled flag
- default flag

## Supported endpoint presets

The UI ships with presets for common OpenAI-compatible providers. You can also add a custom OpenAI-compatible endpoint.

<div class="logo-grid">
<div class="logo-card"><img src="/images/logos/llm/openai.svg" alt="" /><span>OpenAI</span></div>
<div class="logo-card"><img src="/images/logos/llm/anthropic.svg" alt="" /><span>Anthropic</span></div>
<div class="logo-card"><img src="/images/logos/llm/google-gemini.svg" alt="" /><span>Google Gemini</span></div>
<div class="logo-card"><img src="/images/logos/llm/deepseek.svg" alt="" /><span>DeepSeek</span></div>
<div class="logo-card"><img src="/images/logos/llm/mistral.svg" alt="" /><span>Mistral AI</span></div>
<div class="logo-card"><img src="/images/logos/llm/openrouter.svg" alt="" /><span>OpenRouter</span></div>
<div class="logo-card"><img src="/images/logos/llm/groq.svg" alt="" /><span>Groq</span></div>
<div class="logo-card"><img src="/images/logos/llm/openai-compat.svg" alt="" /><span>Custom OpenAI-compatible</span></div>
</div>

<figure class="figure-shot">
<img src="/images/screenshots/llm-providers.png" alt="LLM provider settings with provider picker and profile form" />
<figcaption>Settings → LLM Providers: pick a preset, set the model, and mark one profile as the organization default.</figcaption>
</figure>

## Resolution rules

When a review is prepared, the backend resolves the active provider in this order:

1. use the repository integration's `llm_provider_id` if it belongs to the same organization and is enabled
2. otherwise fall back to the organization's default enabled provider
3. fail review preparation if no valid provider can be resolved

This makes repository-level override optional while still allowing a global default.

## How to add a provider

Open **Settings -> LLM Providers** and create a new record with:

- a human-readable name
- a logical provider id
- the provider base URL
- an API token
- the model name to use
- an optional explicit OpenCode model path

Mark one provider as the organization default unless every repository is expected to set an override manually.

## `provider_id` versus `opencode_model`

These fields are related but not identical:

- `provider_id` is the logical provider namespace used in generated OpenCode config
- `opencode_model` is an optional explicit model reference for OpenCode

If `opencode_model` is left empty, the resolved OpenCode model is:

```text
<provider_id>/<model>
```

## Security model

LLM API tokens are treated as operational secrets:

- stored in PostgreSQL
- surfaced back to the UI only as configured booleans, not as raw token values
- injected into the agent only for the relevant review run

## What this design enables

- multiple providers per deployment
- one default provider per organization
- repository-level override when a repository needs a different model
- support for many vendors through one OpenAI-compatible shape

## Current limitations

- advanced vendor-specific features are not modeled directly
- compatibility depends on the endpoint behaving like the expected OpenAI-style API
- review execution is coupled to the current OpenCode-oriented runtime contract, not arbitrary vendor-specific tooling

## Practical recommendations

- Start with one default provider and validate end-to-end review execution before adding more.
- Use repository overrides only when different repositories need meaningfully different models or endpoints.
- Keep provider ids stable because they also affect generated runtime configuration.
