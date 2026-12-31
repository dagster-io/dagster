---
title: Dagster & Paymos
sidebar_label: Paymos
sidebar_position: 1
description: Integrate Paymos custodial stablecoin (USDT, USDC, USD1, DAI) and tokenized gold (XAUT) payments, Payment Channels, refunds, balances, and payouts with Dagster.
tags: [community-supported]
source: https://github.com/Paymos-labs/dagster-paymos
pypi: https://pypi.org/project/dagster-paymos/
sidebar_custom_props:
  logo: images/integrations/paymos.svg
  community: true
partnerlink: https://paymos.io
---

import CommunityIntegration from '@site/docs/partials/\_CommunityIntegration.md';

<CommunityIntegration />

<p>{frontMatter.description}</p>

## Installation

<PackageInstallInstructions packageName="dagster-paymos" />

## Example

Configure `PaymosResource` with `dg.EnvVar` credentials (separating Payment keys `pk_*` from optional Payout keys `rk_*`) and materialize invoices or treasury balances as Dagster assets:

```python
from decimal import Decimal
import dagster as dg
from dagster_paymos import PaymosResource

paymos_resource = PaymosResource(
    api_key=dg.EnvVar("PAYMOS_API_KEY"),
    api_secret=dg.EnvVar("PAYMOS_API_SECRET"),
    project_id=dg.EnvVar("PAYMOS_PROJECT_ID"),
    payout_api_key=dg.EnvVar("PAYMOS_PAYOUT_API_KEY"),
    payout_api_secret=dg.EnvVar("PAYMOS_PAYOUT_SECRET"),
)


@dg.asset(description="Fetch paid Paymos invoices for settlement reconciliation.")
def paymos_paid_invoices(
    context: dg.AssetExecutionContext,
    paymos: PaymosResource,
) -> list[dict]:
    with paymos.get_client() as client:
        page = client.list_invoices(
            project_id=paymos.project_id,
            status=["paid", "paid_over"],
            limit=100,
        )
    items = page.get("items", [])
    context.add_output_metadata({"invoice_count": len(items)})
    return items


@dg.asset(
    deps=[paymos_paid_invoices],
    description="Snapshot unified available Paymos balances per asset.",
)
def paymos_treasury_balances(
    context: dg.AssetExecutionContext,
    paymos: PaymosResource,
) -> list[dict]:
    with paymos.get_payout_client() as payout_client:
        balances = payout_client.get_balances()
    context.add_output_metadata({"asset_count": len(balances)})
    return balances


defs = dg.Definitions(
    assets=[paymos_paid_invoices, paymos_treasury_balances],
    resources={"paymos": paymos_resource},
)
```

## About Paymos

[Paymos](https://paymos.io) is a custodial crypto payment processor for stablecoins (`USDT`, `USDC`, `USD1`, `DAI`) and tokenized gold (`XAUT`) across 13 deposit networks and 11 withdrawal networks. See the [Paymos Server SDKs documentation](https://paymos.io/docs/server-sdks) and the [dagster-paymos repository](https://github.com/Paymos-labs/dagster-paymos) for Payment Channel sensor examples, server-calculated refunds, and webhook signature verification.
