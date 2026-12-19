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

## Schedule a public watch

With `tensorust[dagster]>=0.7.2`, define a separate code location that samples public listings on weekdays.

```python
from tensorust.dagster import public_watch

defs = public_watch(
    "berlin_data_roles",
    "0 8 * * 1-5",
    timezone="Europe/Berlin",
    keywords="data analyst",
    location="Berlin",
)
```

Materialize the asset once to inspect the sample. Enable the stopped schedule to run at 08:00 Berlin time. To monitor a public Instagram account instead, replace `keywords` and `location` with `username="nasa"` and choose a different asset name. Each materialization sends the public inputs to Tensorust without an API key.

The first nonempty sample establishes a baseline. On subsequent runs, use `new_rows` for downstream notifications and inspect `warnings` for source availability. Use persistent Dagster storage and avoid overlapping runs. The asset remembers up to 250 identifiers in materialization metadata. Items can appear again after their identifiers age out.

## About Tensorust

[Tensorust](https://tensorust.com) screens businesses against US restricted-party lists (DoD 1260H, Section 889, FCC Covered List, UFLPA, BIOSECURE, OFAC SDN and Consolidated) and the companies those parties own or control, and publishes hourly LLM API prices.
