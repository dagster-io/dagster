---
title: Dagster & Nodecode
sidebar_label: Nodecode
sidebar_position: 1
description: Call Nodecode Cyber v1, an OpenAI-compatible LLM API (abliterated DeepSeek V4.1 Flash, 1M context, zero data retention), from Dagster assets and ops with NodecodeResource.
tags: [community-supported, ai]
source: https://github.com/dagster-io/community-integrations/tree/main/libraries/dagster-nodecode
pypi: https://pypi.org/project/dagster-nodecode/
sidebar_custom_props:
  logo: images/integrations/nodecode.svg
  community: true
partnerlink: https://nodecode.ai/docs/cyber
---

import CommunityIntegration from '@site/docs/partials/\_CommunityIntegration.md';

<CommunityIntegration />

<p>{frontMatter.description}</p>

## Installation

<PackageInstallInstructions packageName="dagster-nodecode" />

## Example

```python
from dagster import Definitions, EnvVar, asset
from dagster_nodecode import NodecodeResource


@asset
def summary(nodecode: NodecodeResource) -> str:
    return nodecode.chat(
        [{"role": "user", "content": "Summarize this week's build failures."}]
    )


defs = Definitions(
    assets=[summary],
    resources={
        "nodecode": NodecodeResource(api_key=EnvVar("NODECODE_API_KEY")),
    },
)
```

## Configuration

| Option | Type | Default | Description |
| --- | --- | --- | --- |
| `api_key` | `str` | `""` | Nodecode API key from https://nodecode.ai/account/keys |
| `base_url` | `str` | `https://api.nodecode.ai/v1` | Base URL of the OpenAI-compatible API |
| `model` | `str` | `nodecode-cyber-v1` | Model id sent in requests |
| `timeout` | `float` | `60.0` | Request timeout in seconds |

## Methods

- `chat(messages, model=None, temperature=None, max_tokens=None)` sends a chat completion request and returns the assistant's text.
- `chat_completion(...)` returns the raw JSON response.

## About Nodecode

[Nodecode Cyber v1](https://nodecode.ai/cyber) is an OpenAI-compatible API running an abliterated DeepSeek V4.1 Flash model with a 1M-token context, hosted in Europe with memory-only zero data retention.
