# Include Upstream Backfill: Change Summary

## Goal

Enable users to optionally include required upstream assets and upstream partitions when launching an asset backfill, and make that expanded scope visible in the backfill preview before launch.

## What Was Changed

### Core backfill targeting (Python)

- Added upstream target expansion logic in `python_modules/dagster/dagster/_core/execution/asset_backfill.py`.
  - New helper computes transitive upstream dependencies and exact required upstream partitions using partition mappings.
  - Expansion only includes materializable upstream assets.
  - Added support for `include_upstream` in:
    - `AssetBackfillData.from_asset_partitions(...)`
    - `AssetBackfillData.from_partitions_by_assets(...)`
    - `create_asset_backfill_data_from_asset_partitions(...)`

- Updated `python_modules/dagster/dagster/_core/execution/backfill.py`.
  - Added optional `include_upstream` argument to:
    - `PartitionBackfill.from_asset_partitions(...)`
    - `PartitionBackfill.from_partitions_by_assets(...)`

### GraphQL API and execution wiring

- Extended GraphQL input types in `python_modules/dagster-graphql/dagster_graphql/schema/inputs.py`.
  - Added `includeUpstream` to:
    - `AssetBackfillPreviewParams`
    - `LaunchBackfillParams`

- Updated backfill GraphQL implementation in `python_modules/dagster-graphql/dagster_graphql/implementation/execution/backfill.py`.
  - `assetBackfillPreview` now respects `includeUpstream`.
  - `launchPartitionBackfill` now forwards `includeUpstream` for pure asset backfills and `partitionsByAssets` backfills.

### UI changes

- Updated `js_modules/dagster-ui/packages/ui-core/src/assets/LaunchAssetChoosePartitionsDialog.tsx`.
  - Added an `Include required upstream assets and partitions` checkbox for pure asset backfill launches.
  - Sends `includeUpstream` with launch mutation params.
  - Passes `includeUpstream` to preview dialog.

- **Job-path visibility fix (Mar 2025):** The checkbox was originally only shown when `target.type !== 'job'` (pure asset backfills). When launching a single asset from the asset graph (e.g. `equity_issuer_momentum`), the flow uses the job path (`target.type === 'job'`), so the checkbox never appeared. Changes made:
  - Added the `Include required upstream assets and partitions` checkbox to the **job** Options section (alongside "Backfill only failed and missing partitions within selection").
  - When `includeUpstream` is checked for a job target, the launch params now use the **pure asset backfill path** (asset selection + partition names, no `selector`) instead of the job/partition-set path. This is required because the backend’s job/partition-set path does not support `includeUpstream`; only the pure asset backfill path does.

- **Single-partition launch path fix (Mar 2025):** When a user selected a single partition and checked "Include required upstream assets and partitions", the checkbox was ignored. The UI showed "Launch 1 run" (because `keysFiltered.length === 1`) and used `onLaunchAsSingleRun`, which launches a single run directly and never calls the backfill API. The single-run path does not support `includeUpstream`; only the backfill API does. Fix: when `includeUpstream` is checked for a job target, `launchAsBackfill` is now forced to `true`, so the UI shows "Launch backfill" and uses `onLaunchAsBackfill` even for single-partition selection. This ensures upstream assets are materialized before the target asset.

- Updated `js_modules/dagster-ui/packages/ui-core/src/assets/BackfillPreviewDialog.tsx`.
  - Added `includeUpstream` query variable.
  - Preview query now includes the flag.
  - Preview table now renders from the `assetBackfillPreview` result list so newly included upstream assets are shown.

- Updated UI fixture/story to match new prop and query variables:
  - `js_modules/dagster-ui/packages/ui-core/src/assets/__fixtures__/BackfillPreviewQuery.fixtures.tsx`
  - `js_modules/dagster-ui/packages/ui-core/src/assets/__stories__/BackfillPreviewDialog.stories.tsx`

### Tests

- Added core tests in:
  - `python_modules/dagster/dagster_tests/execution_tests/misc_execution_tests/test_asset_backfill.py`
  - Coverage includes:
    - partition-mapped upstream expansion
    - unpartitioned upstream inclusion

- Added GraphQL tests in:
  - `python_modules/dagster-graphql/dagster_graphql_tests/graphql/test_asset_backfill.py`
  - Coverage includes:
    - preview behavior with `includeUpstream: true`
    - launch behavior with `includeUpstream: true`

## Result

Users can now choose whether upstream dependencies should be included for asset backfills. When enabled, both the preview and launch paths use the same upstream expansion behavior, so users can inspect what will run before starting the backfill.
