#!/usr/bin/env python3
"""One-off helper: compute upstream required partitions and launch an asset backfill.

This script uses your local Definitions object to compute partition-mapped upstream requirements,
then launches Dagster's GraphQL `launchPartitionBackfill` with `partitionsByAssets`.

Example:
  uv run python scripts/launch_upstream_asset_backfill.py \
    --module my_project.defs \
    --attribute defs \
    --graphql-url http://localhost:3000/graphql \
    --asset daily_asset \
    --partitions 2024-01-01,2024-01-02 \
    --title "One-time replay with upstream"

Notes:
  - This is intended for one-time operational backfills.
  - It computes exact upstream partitions using each edge's partition mapping.
  - It does not require any Dagster codebase fork.
"""

from __future__ import annotations

import argparse
import importlib
import json
from collections import deque
from collections.abc import Sequence
from datetime import datetime
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from dagster import AssetKey, Definitions
from dagster._core.definitions.partition import PartitionsDefinition
from dagster._core.definitions.partition_mapping import PartitionMapping
from dagster._core.definitions.partition_subset import PartitionsSubset

LAUNCH_PARTITION_BACKFILL_MUTATION = """
mutation($backfillParams: LaunchBackfillParams!) {
  launchPartitionBackfill(backfillParams: $backfillParams) {
    __typename
    ... on PythonError {
      message
      stack
    }
    ... on LaunchBackfillSuccess {
      backfillId
      launchedRunIds
    }
    ... on PartitionSetNotFoundError {
      message
    }
    ... on PartitionKeysNotFoundError {
      message
    }
  }
}
"""


def _parse_asset_key(value: str) -> AssetKey:
    path = [part for part in value.split("/") if part]
    if not path:
        raise ValueError(f"Invalid asset key: {value}")
    return AssetKey(path)


def _load_defs(module_name: str, attribute_name: str) -> Definitions:
    mod = importlib.import_module(module_name)
    defs = getattr(mod, attribute_name)
    if not isinstance(defs, Definitions):
        raise ValueError(f"{module_name}:{attribute_name} is not a dagster.Definitions object")
    return defs


def _subset_from_partition_keys(
    partitions_def: PartitionsDefinition, partition_keys: Sequence[str]
) -> PartitionsSubset:
    return partitions_def.empty_subset().with_partition_keys(list(partition_keys))


def _coalesce_partition_keys_to_ranges(
    partitions_def: PartitionsDefinition, partition_keys: set[str]
) -> list[dict[str, str]]:
    ordered = list(partitions_def.get_partition_keys())
    index_by_key = {key: idx for idx, key in enumerate(ordered)}
    selected_indices = sorted(index_by_key[k] for k in partition_keys if k in index_by_key)
    if not selected_indices:
        return []

    ranges: list[dict[str, str]] = []
    start = selected_indices[0]
    prev = start
    for idx in selected_indices[1:]:
        if idx == prev + 1:
            prev = idx
            continue
        ranges.append({"start": ordered[start], "end": ordered[prev]})
        start = idx
        prev = idx
    ranges.append({"start": ordered[start], "end": ordered[prev]})
    return ranges


def compute_expanded_upstream_partitions(
    defs: Definitions,
    selected_asset: AssetKey,
    selected_partition_keys: Sequence[str],
) -> dict[AssetKey, set[str] | None]:
    repo = defs.get_repository_def()
    asset_graph = repo.asset_graph
    selected_node = asset_graph.get(selected_asset)
    selected_partitions_def = selected_node.partitions_def
    if selected_partitions_def is None:
        raise ValueError("Selected asset is not partitioned; this script expects a partitioned anchor asset")

    targeted: dict[AssetKey, set[str] | None] = {selected_asset: set(selected_partition_keys)}
    queue: deque[AssetKey] = deque([selected_asset])
    evaluation_time = datetime.utcnow()

    while queue:
        child_key = queue.popleft()
        child_node = asset_graph.get(child_key)
        child_partitions_def = child_node.partitions_def
        child_target = targeted[child_key]

        for parent_key in sorted(child_node.parent_keys):
            if not asset_graph.has(parent_key):
                continue
            parent_node = asset_graph.get(parent_key)
            if not parent_node.is_materializable:
                continue

            parent_partitions_def = parent_node.partitions_def
            if parent_partitions_def is None:
                if parent_key not in targeted:
                    targeted[parent_key] = None
                    queue.append(parent_key)
                continue

            if child_partitions_def is None or child_target is None:
                # Unpartitioned child depending on partitioned parent is ambiguous for one-off replay.
                raise ValueError(
                    f"Cannot infer required partitions for partitioned parent {parent_key.to_user_string()} "
                    f"from unpartitioned child {child_key.to_user_string()}."
                )

            child_subset = _subset_from_partition_keys(child_partitions_def, sorted(child_target))
            mapping: PartitionMapping = asset_graph.get_partition_mapping(
                child_key, parent_key=parent_key
            )
            upstream_result = mapping.get_upstream_mapped_partitions_result_for_partitions(
                downstream_partitions_subset=child_subset,
                downstream_partitions_def=child_partitions_def,
                upstream_partitions_def=parent_partitions_def,
                current_time=evaluation_time,
                dynamic_partitions_store=None,
            )

            required_nonexistent = upstream_result.required_but_nonexistent_partition_keys
            if required_nonexistent:
                raise ValueError(
                    f"Edge {parent_key.to_user_string()} -> {child_key.to_user_string()} requires "
                    f"non-existent upstream partitions: {required_nonexistent}"
                )

            parent_required = set(upstream_result.partitions_subset.get_partition_keys())
            existing = targeted.get(parent_key)
            if existing is None:
                targeted[parent_key] = parent_required
                queue.append(parent_key)
            elif existing is not None:
                expanded = existing | parent_required
                if expanded != existing:
                    targeted[parent_key] = expanded
                    queue.append(parent_key)

    return targeted


def build_partitions_by_assets_payload(
    defs: Definitions, targeted: dict[AssetKey, set[str] | None]
) -> list[dict[str, Any]]:
    repo = defs.get_repository_def()
    asset_graph = repo.asset_graph
    payload: list[dict[str, Any]] = []
    for asset_key in sorted(targeted.keys(), key=lambda k: k.to_user_string()):
        node = asset_graph.get(asset_key)
        partitions_def = node.partitions_def
        selected = targeted[asset_key]
        if partitions_def is None or selected is None:
            payload.append({"assetKey": {"path": list(asset_key.path)}})
            continue

        ranges = _coalesce_partition_keys_to_ranges(partitions_def, selected)
        payload.append(
            {
                "assetKey": {"path": list(asset_key.path)},
                "partitions": {"ranges": ranges},
            }
        )
    return payload


def launch_backfill(
    graphql_url: str,
    partitions_by_assets: list[dict[str, Any]],
    title: str | None,
    description: str | None,
    tags: dict[str, str],
    dry_run: bool,
) -> dict[str, Any]:
    backfill_params: dict[str, Any] = {
        "partitionsByAssets": partitions_by_assets,
        "fromFailure": False,
        "tags": [{"key": k, "value": v} for k, v in tags.items()],
    }
    if title:
        backfill_params["title"] = title
    if description:
        backfill_params["description"] = description

    body = {
        "query": LAUNCH_PARTITION_BACKFILL_MUTATION,
        "variables": {"backfillParams": backfill_params},
    }
    if dry_run:
        print(json.dumps(body, indent=2))
        return {"dryRun": True}

    request = Request(
        graphql_url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=120) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        payload = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GraphQL request failed ({error.code}): {payload}") from error
    except URLError as error:
        raise RuntimeError(f"Failed to reach GraphQL endpoint: {error}") from error


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--module", required=True, help="Python module containing Definitions")
    parser.add_argument("--attribute", required=True, help="Attribute name of Definitions object")
    parser.add_argument("--graphql-url", required=True, help="Dagster GraphQL endpoint URL")
    parser.add_argument("--asset", required=True, help="Anchor asset key path, e.g. foo/bar")
    parser.add_argument(
        "--partitions",
        required=True,
        help="Comma-separated partition keys for the anchor asset",
    )
    parser.add_argument("--title", default=None, help="Optional backfill title")
    parser.add_argument("--description", default=None, help="Optional backfill description")
    parser.add_argument(
        "--tag",
        action="append",
        default=[],
        help="Optional tag key=value (can be repeated)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print GraphQL payload without launching",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    defs = _load_defs(args.module, args.attribute)
    asset_key = _parse_asset_key(args.asset)
    partition_keys = [k.strip() for k in args.partitions.split(",") if k.strip()]
    if not partition_keys:
        raise ValueError("No partition keys provided")

    tags: dict[str, str] = {}
    for tag in args.tag:
        if "=" not in tag:
            raise ValueError(f"Invalid tag format: {tag}. Expected key=value")
        key, value = tag.split("=", 1)
        tags[key] = value

    targeted = compute_expanded_upstream_partitions(defs, asset_key, partition_keys)
    partitions_by_assets = build_partitions_by_assets_payload(defs, targeted)

    result = launch_backfill(
        graphql_url=args.graphql_url,
        partitions_by_assets=partitions_by_assets,
        title=args.title,
        description=args.description,
        tags=tags,
        dry_run=args.dry_run,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
