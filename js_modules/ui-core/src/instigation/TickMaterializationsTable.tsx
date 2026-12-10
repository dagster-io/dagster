import {
  Box,
  ButtonLink,
  Colors,
  Container,
  HeaderCell,
  HeaderRow,
  Heading,
  Icon,
  Inner,
  MiddleTruncate,
  Row,
  RowCell,
  Spinner,
  Text,
  TextInput,
} from '@dagster-io/ui-components';
import {useVirtualizer} from '@tanstack/react-virtual';
import {useMemo, useRef, useState} from 'react';
import {Link} from 'react-router-dom';

import {gql, useQuery} from '../apollo-client';
import styles from './css/TickMaterializationsTable.module.css';
import {
  TickOpenedFrom,
  TickRequest,
  TickRequestGroup,
  groupTickRequests,
} from './groupTickRequests';
import {
  AssetGroupAndLocationQuery,
  AssetGroupAndLocationQueryVariables,
} from './types/TickMaterializationsTable.types';
import {displayNameForAssetKey} from '../asset-graph/Utils';
import {AssetLink} from '../assets/AssetLink';
import {labelForAssetCheck} from '../assets/AssetListUtils';
import {AssetKeysDialogEmptyState} from '../assets/AutoMaterializePolicyPage/AssetKeysDialog';
import {EvaluationDetailDialog} from '../assets/AutoMaterializePolicyPage/EvaluationDetailDialog';
import {assetDetailsPathForAssetCheck} from '../assets/assetDetailsPathForKey';
import {AssetDaemonTickFragment} from '../assets/auto-materialization/types/AssetDaemonTicksQuery.types';
import {globalAssetGraphPathForGroup} from '../assets/globalAssetGraphPathToString';
import {getBackfillPath} from '../runs/RunsFeedUtils';
import {shortenId} from '../util/shortenId';
import {buildRepoAddress} from '../workspace/buildRepoAddress';

const TEMPLATE_COLUMNS = '30% 17% 53%';

type ListItem =
  | {kind: 'heading'; key: string; group: TickRequestGroup}
  | {kind: 'request'; key: string; request: TickRequest};

const getRequestLabel = (request: TickRequest) =>
  request.kind === 'check'
    ? labelForAssetCheck(request.check)
    : displayNameForAssetKey(request.assetKey);

const getRequestKey = (request: TickRequest) =>
  JSON.stringify([request.assetKey.path, request.kind === 'check' ? request.check.name : null]);

const getListItems = (groups: TickRequestGroup[], queryString: string): ListItem[] => {
  // A lone "other" group is the whole list, so a heading would add nothing.
  const showHeadings = groups.some(({kind}) => kind !== 'other');

  return groups.flatMap((group) => {
    const groupKey = group.kind === 'other' ? 'other' : group.id;
    const items = group.requests
      .filter((request) => getRequestLabel(request).includes(queryString))
      .map((request) => ({
        kind: 'request' as const,
        key: `${groupKey}:${getRequestKey(request)}`,
        request,
      }));
    return items.length > 0 && showHeadings
      ? [{kind: 'heading' as const, key: groupKey, group}, ...items]
      : items;
  });
};

type TickMaterializationsTableProps = {
  tick:
    | (Pick<
        AssetDaemonTickFragment,
        'requestedMaterializationsForAssets' | 'autoMaterializeAssetEvaluationId'
      > &
        Parameters<typeof groupTickRequests>[0])
    | null;
  openedFrom?: TickOpenedFrom;
};

export const TickMaterializationsTable = ({tick, openedFrom}: TickMaterializationsTableProps) => {
  const [queryString, setQueryString] = useState('');

  const groups = useMemo(
    () => (tick ? groupTickRequests(tick, openedFrom) : []),
    [tick, openedFrom],
  );
  const listItems = useMemo(() => getListItems(groups, queryString), [groups, queryString]);

  const parentRef = useRef<HTMLDivElement | null>(null);
  const rowVirtualizer = useVirtualizer({
    count: listItems.length,
    getScrollElement: () => parentRef.current,
    estimateSize: () => 34,
    getItemKey: (index) => listItems[index]?.key ?? index,
    overscan: 10,
  });
  const totalHeight = rowVirtualizer.getTotalSize();
  const items = rowVirtualizer.getVirtualItems();

  const content = () => {
    if (queryString && !listItems.length) {
      return (
        <AssetKeysDialogEmptyState
          title="No matching asset keys"
          description={
            <>
              No matching asset keys for <strong>{queryString}</strong>
            </>
          }
        />
      );
    }
    if (!tick || !listItems.length) {
      return (
        <Box padding={{vertical: 12, horizontal: 24}}>
          <Text size={12} color="textLight">
            None
          </Text>
        </Box>
      );
    }
    return (
      <Container ref={parentRef}>
        <HeaderRow templateColumns={TEMPLATE_COLUMNS} sticky>
          <HeaderCell>Asset</HeaderCell>
          <HeaderCell>Group</HeaderCell>
          <HeaderCell>Result</HeaderCell>
        </HeaderRow>
        <Inner totalHeight={totalHeight}>
          {items.map(({index, key, size, start}) => {
            const item = listItems[index];
            if (!item) {
              return null;
            }
            if (item.kind === 'heading') {
              return (
                <Row key={key} start={start} height={size}>
                  <Box className={styles.heading} border="bottom">
                    <GroupHeading group={item.group} />
                  </Box>
                </Row>
              );
            }
            return (
              <RequestRow
                key={key}
                height={size}
                start={start}
                request={item.request}
                // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
                evaluationId={tick.autoMaterializeAssetEvaluationId!}
              />
            );
          })}
        </Inner>
      </Container>
    );
  };

  return (
    <Box style={{height: '500px'}} flex={{direction: 'column'}}>
      <Box
        padding={{vertical: 12, horizontal: 24}}
        flex={{justifyContent: 'space-between', alignItems: 'center'}}
        border="bottom"
      >
        <Heading size={14} weight={600}>
          Requested materializations
        </Heading>
        <TextInput
          icon="search"
          value={queryString}
          onChange={(e) => setQueryString(e.target.value)}
          placeholder="Filter by asset key…"
          style={{width: '252px'}}
        />
      </Box>
      {content()}
    </Box>
  );
};

const GroupHeading = ({group}: {group: TickRequestGroup}) => {
  switch (group.kind) {
    case 'run':
      return (
        <>
          {group.isOpenedFrom ? (
            <>Included in this run ({shortenId(group.id)})</>
          ) : (
            <>
              Included in run <Link to={`/runs/${group.id}`}>{shortenId(group.id)}</Link>
            </>
          )}
          {group.partitionLabel ? ` · ${group.partitionLabel}` : null}
        </>
      );
    case 'backfill':
      return (
        <>
          Included in backfill <Link to={getBackfillPath(group.id)}>{group.id}</Link>
          {group.hasDeletedRuns ? ' or a deleted run' : null}
        </>
      );
    case 'other':
      return <>Other requested assets</>;
  }
};

const getResultText = (request: TickRequest) => {
  if (request.kind === 'check') {
    return 'Check requested';
  }
  const count = request.partitionKeys.length || 1;
  return count === 1 ? '1 materialization requested' : `${count} materializations requested`;
};

type RequestRowProps = {
  start: number;
  height: number;
  request: TickRequest;
  evaluationId: string;
};

const RequestRow = ({start, height, request, evaluationId}: RequestRowProps) => {
  const [isOpen, setIsOpen] = useState(false);
  const {assetKey} = request;
  const queryResult = useQuery<AssetGroupAndLocationQuery, AssetGroupAndLocationQueryVariables>(
    ASSET_GROUP_QUERY,
    {
      fetchPolicy: 'cache-and-network',
      variables: {
        assetKey: {path: assetKey.path},
      },
    },
  );
  const {data} = queryResult;

  const asset = data?.assetOrError.__typename === 'Asset' ? data.assetOrError : null;
  const definition = asset?.definition;
  const repoAddress = definition
    ? buildRepoAddress(definition.repository.name, definition.repository.location.name)
    : null;

  return (
    <Row start={start} height={height}>
      <Box className={styles.rowGrid} border="bottom">
        <RowCell>
          {request.kind === 'check' ? (
            <Box flex={{gap: 8, alignItems: 'center'}}>
              <Icon name="asset_check" color={Colors.accentGray()} />
              <Link to={assetDetailsPathForAssetCheck(request.check)} className={styles.checkLink}>
                <MiddleTruncate text={labelForAssetCheck(request.check)} />
              </Link>
            </Box>
          ) : (
            <AssetLink path={assetKey.path} icon="asset" textStyle="middle-truncate" />
          )}
        </RowCell>
        <RowCell>
          {data ? (
            definition && definition.groupName && repoAddress ? (
              <Link to={globalAssetGraphPathForGroup(definition.groupName, assetKey)}>
                <Box flex={{direction: 'row', gap: 8, alignItems: 'center'}}>
                  <Icon color={Colors.textLight()} name="asset_group" />
                  {definition.groupName}
                </Box>
              </Link>
            ) : (
              <Text size={12} color="textLight">
                Asset not found
              </Text>
            )
          ) : (
            <Spinner purpose="body-text" />
          )}
        </RowCell>
        <RowCell>
          {definition ? (
            <>
              <ButtonLink onClick={() => setIsOpen(true)}>{getResultText(request)}</ButtonLink>
              <EvaluationDetailDialog
                isOpen={isOpen}
                onClose={() => setIsOpen(false)}
                evaluationID={evaluationId}
                assetKeyPath={assetKey.path}
                assetCheckName={request.kind === 'check' ? request.check.name : undefined}
              />
            </>
          ) : null}
        </RowCell>
      </Box>
    </Row>
  );
};

export const ASSET_GROUP_QUERY = gql`
  query AssetGroupAndLocationQuery($assetKey: AssetKeyInput!) {
    assetOrError(assetKey: $assetKey) {
      ... on Asset {
        id
        definition {
          id
          groupName
          repository {
            id
            name
            location {
              id
              name
            }
          }
        }
      }
    }
  }
`;
