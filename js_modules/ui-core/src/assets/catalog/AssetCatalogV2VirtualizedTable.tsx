import {
  Box,
  Button,
  Colors,
  Container,
  HorizontalControls,
  HoverButton,
  Icon,
  Inner,
  ListItem,
  Popover,
  Skeleton,
  Text,
  Tooltip,
} from '@dagster-io/ui-components';
import {useVirtualizer} from '@tanstack/react-virtual';
import React, {forwardRef, useMemo, useRef} from 'react';
import {Link} from 'react-router-dom';

import {usePrefixedCacheKey} from '../../app/usePrefixedCacheKey';
import {displayNameForAssetKey, tokenForAssetKey} from '../../asset-graph/Utils';
import {useStateWithStorage} from '../../hooks/useStateWithStorage';
import {TimeFromNow} from '../../ui/TimeFromNow';
import {buildRepoAddress} from '../../workspace/buildRepoAddress';
import {AssetActionMenu} from '../AssetActionMenu';
import {AssetHealthSummary} from '../AssetHealthSummary';
import {AssetRecentUpdatesTrend, EventPopover} from '../AssetRecentUpdatesTrend';
import {assetDetailsPathForKey} from '../assetDetailsPathForKey';
import {type LinkedAssetResult, findLinkedAssetResult} from '../overview/useLinkedAsset';
import {useAllAssets} from '../useAllAssets';
import {useAssetRecentUpdates} from '../useAssetRecentUpdates';
import type {SortBy} from './useAssetCatalogGroupAndSortBy';

const shimmer = {shimmer: true};
const shimmerRows = [shimmer, shimmer, shimmer, shimmer, shimmer];

export type Grouped<T extends string, TAsset extends {key: {path: string[]}}> = {
  assets: TAsset[];
  renderGroupHeader: (props: {
    group: T;
    open: boolean;
    assets: TAsset[];
    onToggleChecked: (checked: boolean) => void;
    checkedState: 'checked' | 'indeterminate' | 'unchecked';
    onToggleOpen: () => void;
  }) => React.ReactNode;
  isNone?: boolean;
};

export type AssetCatalogV2VirtualizedTableProps<
  T extends string,
  TAsset extends {key: {path: string[]}},
> = {
  id: string;
  allGroups: T[];
  grouped: Record<T, Grouped<T, TAsset>>;
  loading: boolean;
  healthDataLoading: boolean;
  checkedDisplayKeys: Set<string>;
  onToggleFactory: (id: string) => (values: {checked: boolean; shiftKey: boolean}) => void;
  onToggleGroup: (group: T) => (checked: boolean) => void;
  sortBy?: SortBy;
  connectionLocationNames?: Set<string>;
  hasMore?: boolean;
  paginationError?: boolean;
  loadMore?: () => Promise<void>;
};

const AssetCatalogV2VirtualizedTableImpl = <
  T extends string,
  TAsset extends {key: {path: string[]}},
>({
  id,
  allGroups,
  grouped,
  loading,
  healthDataLoading,
  checkedDisplayKeys,
  onToggleFactory,
  onToggleGroup,
  sortBy,
  connectionLocationNames,
  hasMore,
  paginationError,
  loadMore,
}: AssetCatalogV2VirtualizedTableProps<T, TAsset>) => {
  const containerRef = useRef<HTMLDivElement>(null);

  const [closedGroupsArray, setClosedGroups] = useStateWithStorage<T[]>(
    usePrefixedCacheKey(id),
    (json) => {
      if (json instanceof Array) {
        return json;
      }
      return [];
    },
  );

  const closedGroups = useMemo(() => new Set(closedGroupsArray), [closedGroupsArray]);

  const unGroupedRowItems = useMemo(() => {
    return allGroups.flatMap((group) => {
      if (!grouped[group]?.assets.length) {
        return [];
      }
      if (!closedGroups.has(group)) {
        return [
          {header: true, group},
          ...grouped[group].assets.map((asset) => ({
            ...asset,
            group,
          })),
        ];
      }
      return [{header: true, group}];
    });
  }, [allGroups, grouped, closedGroups]);

  const rowItems = useMemo(() => {
    if (loading) {
      return shimmerRows;
    }
    if (healthDataLoading) {
      return [...unGroupedRowItems, ...shimmerRows];
    }
    return unGroupedRowItems;
  }, [healthDataLoading, loading, unGroupedRowItems]);

  const rowVirtualizer = useVirtualizer({
    count: rowItems.length,
    getScrollElement: () => containerRef.current,
    estimateSize: () => 44,
    overscan: 5,
  });

  const rowsHeight = rowVirtualizer.getTotalSize();
  const totalHeight = rowsHeight + (hasMore ? 52 : 0);
  const items = rowVirtualizer.getVirtualItems();

  return (
    <Container
      ref={containerRef}
      onScroll={(event) => {
        const element = event.currentTarget;
        if (
          hasMore &&
          !paginationError &&
          loadMore &&
          element.scrollTop + element.clientHeight >= rowsHeight - 220
        ) {
          loadMore();
        }
      }}
    >
      <Inner totalHeight={totalHeight}>
        <div
          style={{
            position: 'absolute',
            top: 0,
            left: 0,
            width: '100%',
            transform: `translateY(${items[0]?.start ?? 0}px)`,
          }}
        >
          {items.map(({index}) => {
            const item = rowItems[index];

            if (!item) {
              return null;
            }

            if ('shimmer' in item) {
              return (
                <div key={index} data-index={index} ref={rowVirtualizer.measureElement}>
                  <Box padding={{top: 12, horizontal: 20}}>
                    <Skeleton $height={30} $width="100%" />
                  </Box>
                </div>
              );
            }

            if ('header' in item) {
              const checkedState = checkedStateForGroup(
                grouped[item.group]?.assets ?? [],
                checkedDisplayKeys,
              );

              const Klass = grouped[item.group]?.renderGroupHeader;

              return (
                <div key={item.group} data-index={index} ref={rowVirtualizer.measureElement}>
                  {Klass ? (
                    <Klass
                      group={item.group}
                      open={!closedGroups.has(item.group)}
                      assets={grouped[item.group].assets}
                      onToggleChecked={onToggleGroup(item.group)}
                      checkedState={checkedState}
                      onToggleOpen={() =>
                        setClosedGroups((prev) => {
                          if (prev.includes(item.group)) {
                            return prev.filter((group) => group !== item.group);
                          }
                          return [...prev, item.group];
                        })
                      }
                    />
                  ) : (
                    <div>{item.group}</div>
                  )}
                </div>
              );
            }

            return (
              <AssetRow
                ref={rowVirtualizer.measureElement}
                key={`${item.group}-${tokenForAssetKey(item.key)}`}
                asset={item}
                index={index}
                checked={checkedDisplayKeys.has(tokenForAssetKey(item.key))}
                onToggle={onToggleFactory(tokenForAssetKey(item.key))}
                sortBy={sortBy}
                connectionLocationNames={connectionLocationNames}
              />
            );
          })}
        </div>
        {hasMore ? (
          <Box style={{position: 'absolute', top: rowsHeight, left: 0}} padding={{horizontal: 20}}>
            <Button onClick={() => loadMore?.()}>
              {paginationError ? 'Retry loading assets' : 'Load more assets'}
            </Button>
          </Box>
        ) : null}
      </Inner>
    </Container>
  );
};

// Headers re-render on every scroll, so skip building the group's tokens when nothing is selected.
function checkedStateForGroup(
  assets: {key: {path: string[]}}[],
  checkedDisplayKeys: Set<string>,
): 'checked' | 'indeterminate' | 'unchecked' {
  if (checkedDisplayKeys.size === 0) {
    return 'unchecked';
  }
  const tokens = assets.map((asset) => tokenForAssetKey(asset.key));
  if (tokens.every((token) => checkedDisplayKeys.has(token))) {
    return 'checked';
  }
  return tokens.some((token) => checkedDisplayKeys.has(token)) ? 'indeterminate' : 'unchecked';
}

export const AssetCatalogV2VirtualizedTable = React.memo(
  AssetCatalogV2VirtualizedTableImpl,
) as typeof AssetCatalogV2VirtualizedTableImpl;

interface RowProps<TAsset> {
  asset: TAsset;
  index: number;
  checked: boolean;
  onToggle: (values: {checked: boolean; shiftKey: boolean}) => void;
  sortBy?: SortBy;
  connectionLocationNames?: Set<string>;
}

const LinkResultIcon = ({linkResult}: {linkResult: LinkedAssetResult}) => {
  if (linkResult.type === 'linked') {
    return (
      <Popover
        interactionKind="hover"
        placement="top"
        content={
          <Box padding={{vertical: 8, horizontal: 16}} style={{maxWidth: 300}}>
            <Text size={12}>
              This asset is linked to{' '}
              <Link to={assetDetailsPathForKey(linkResult.linkedAssetKey)}>
                {displayNameForAssetKey(linkResult.linkedAssetKey)}
              </Link>{' '}
              because it shares an underlying storage location.
            </Text>
          </Box>
        }
      >
        <Icon name="folder_match" color={Colors.accentGray()} />
      </Popover>
    );
  }
  if (linkResult.type === 'ambiguous') {
    return (
      <Tooltip
        content="Dagster found multiple software-defined assets that may represent the same underlying table as this connection-generated asset. To help Dagster identify the correct match, define storage_kind on any software defined assets that share this asset's key."
        placement="top"
      >
        <Icon name="info" color={Colors.accentYellow()} />
      </Tooltip>
    );
  }
  return null;
};

const AssetRow = forwardRef(
  <TAsset extends {key: {path: string[]}}>(
    {asset, index, checked, onToggle, sortBy: _sortBy, connectionLocationNames}: RowProps<TAsset>,
    ref: React.ForwardedRef<HTMLDivElement>,
  ) => {
    const linkUrl = assetDetailsPathForKey({path: asset.key.path});
    const {recentEvents, latestInfo, loading} = useAssetRecentUpdates({asset});
    const finalRecentEvents = recentEvents.filter(
      (event) =>
        event.__typename === 'MaterializationEvent' ||
        event.__typename === 'ObservationEvent' ||
        event.__typename === 'FailedToMaterializeEvent',
    );
    const lastEvent = finalRecentEvents[0] ? finalRecentEvents[0] : undefined;

    const showTimestamp = lastEvent?.__typename !== 'ObservationEvent';
    const latestInfoItem =
      latestInfo?.inProgressRunIds.length || latestInfo?.unstartedRunIds.length
        ? latestInfo
        : undefined;

    const {assets, assetsByAssetKey} = useAllAssets();
    const definition = useMemo(
      () => assetsByAssetKey.get(tokenForAssetKey(asset.key))?.definition,
      [assetsByAssetKey, asset.key],
    );

    const repoAddress = definition?.repository
      ? buildRepoAddress(definition.repository.name, definition.repository.location.name)
      : null;

    const isConnectionDerived =
      connectionLocationNames &&
      definition?.repository &&
      connectionLocationNames.has(definition.repository.location.name);

    const linkResult = useMemo(() => {
      if (!isConnectionDerived || !definition?.storageAddress || !assets) {
        return {type: 'none' as const};
      }
      return findLinkedAssetResult(asset.key, definition.storageAddress, assets);
    }, [isConnectionDerived, definition, assets, asset.key]);

    return (
      <ListItem
        ref={ref}
        href={linkUrl}
        checked={checked}
        onToggle={onToggle}
        renderLink={({href, ...props}) => <Link to={href || '#'} {...props} />}
        index={index}
        left={
          <Box flex={{direction: 'row', gap: 4, alignItems: 'center'}}>
            <Icon name="asset" />
            {displayNameForAssetKey(asset.key)}
            <LinkResultIcon linkResult={linkResult} />
          </Box>
        }
        right={
          <HorizontalControls
            controls={[
              {
                key: 'recent-updates',
                control:
                  loading && !lastEvent ? (
                    <Skeleton $width={100} $height={21} />
                  ) : (
                    <>
                      <EventPopover event={lastEvent}>
                        {lastEvent && showTimestamp ? (
                          <HoverButton>
                            <TimeFromNow
                              unixTimestamp={Number(lastEvent.timestamp) / 1000}
                              showTooltip={false}
                            />
                          </HoverButton>
                        ) : (
                          ' - '
                        )}
                      </EventPopover>
                    </>
                  ),
              },
              {
                key: 'recent-events',
                control: (
                  <Box padding={{horizontal: 8}}>
                    <AssetRecentUpdatesTrend
                      events={finalRecentEvents}
                      latestInfo={latestInfoItem}
                    />
                  </Box>
                ),
              },
              {
                key: 'asset-health',
                control: <AssetHealthSummary assetKey={asset.key} iconOnly />,
              },
              {
                key: 'action-menu',
                control: (
                  <AssetActionMenu
                    unstyledButton
                    path={asset.key.path}
                    definition={definition || null}
                    repoAddress={repoAddress}
                  />
                ),
              },
            ]}
          />
        }
      />
    );
  },
);

AssetRow.displayName = 'AssetRow';
