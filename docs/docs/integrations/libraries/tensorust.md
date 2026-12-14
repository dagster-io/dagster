---
title: Dagster & Tensorust
sidebar_label: Tensorust
sidebar_position: 1
description: The Tensorust resource screens vendor and customer lists against US restricted-party lists and reads current LLM API prices inside Dagster assets.
tags: [community-supported, compliance]
source: https://github.com/Mattbusel/tensorust-py
pypi: https://pypi.org/project/tensorust
sidebar_custom_props:
  logo: images/integrations/tensorust.png
  community: true
partnerlink: https://tensorust.com
---

import CommunityIntegration from '@site/docs/partials/\_CommunityIntegration.md';

<CommunityIntegration />

<p>{frontMatter.description}</p>

## Installation

<PackageInstallInstructions packageName="tensorust[dagster]" />

## Example

```python
import dagster as dg
from tensorust.dagster import TensorustResource


@dg.asset
def vendors() -> list[dict]:
    return [{"name": "Acme Supply LLC", "country": "US"}, {"name": "Huawei Technologies", "country": "CN"}]


@dg.asset
def screened_vendors(context: dg.AssetExecutionContext, tensorust: TensorustResource, vendors: list[dict]) -> list[dict]:
    results = tensorust.screen_names(vendors)
    hits = [r["query"]["name"] for r in results if r["decision"] != "clear"]
    context.add_output_metadata({"needs_review": len(hits), "names": ", ".join(hits)})
    return results


@dg.asset
def gpt4o_price(tensorust: TensorustResource) -> dict:
    return tensorust.llm_price("openai", "gpt-4o")


defs = dg.Definitions(
    assets=[vendors, screened_vendors, gpt4o_price],
    resources={
        "tensorust": TensorustResource(
            feed_api_key=dg.EnvVar("TENSORUST_FEED_API_KEY"),
            prices_api_key=dg.EnvVar("TENSORUST_PRICES_API_KEY"),
        )
    },
)
```

`screen_names` returns one result per name with a `decision` (`hit`, `review` or `clear`) and its `reasons`, screening 25 names per call.

## About Tensorust

[Tensorust](https://tensorust.com) screens businesses against US restricted-party lists (DoD 1260H, Section 889, FCC Covered List, UFLPA, BIOSECURE, OFAC SDN and Consolidated) and the companies those parties own or control, and publishes hourly LLM API prices.
