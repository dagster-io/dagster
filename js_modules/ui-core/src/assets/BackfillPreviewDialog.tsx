import {
  Alert,
  Box,
  Button,
  Colors,
  Container,
  Dialog,
  DialogFooter,
  HeaderCell,
  HeaderRow,
  Inner,
  Row,
  RowCell,
  Spinner,
} from '@dagster-io/ui-components';
import {useVirtualizer} from '@tanstack/react-virtual';
import {useMemo, useRef} from 'react';

import {AssetLink} from './AssetLink';
import {asAssetKeyInput} from './asInput';
import {AssetKey} from './types';
import {gql, useQuery} from '../apollo-client';
import styles from './css/BackfillPreviewDialog.module.css';
import {
  BackfillPreviewMetadataQuery,
  BackfillPreviewMetadataQueryVariables,
  BackfillPreviewQuery,
  BackfillPreviewQueryVariables,
} from './types/BackfillPreviewDialog.types';
import {
  BackfillPolicyForLaunchAssetFragment,
  PartitionDefinitionForLaunchAssetFragment,
} from './types/LaunchAssetExecutionButton.types';
import {tokenForAssetKey} from '../asset-graph/Utils';
import {TargetPartitionsDisplay} from '../instance/backfill/TargetPartitionsDisplay';
import {testId} from '../testing/testId';

interface BackfillPreviewDialogProps {
  isOpen: boolean;
  includeMissingUpstream: boolean;
  allPartitions?: boolean;
  assets: {
    assetKey: AssetKey;
    partitionDefinition: PartitionDefinitionForLaunchAssetFragment | null;
    backfillPolicy: BackfillPolicyForLaunchAssetFragment | null;
  }[];
  keysFiltered: string[];
  setOpen: (isOpen: boolean) => void;
}
const TEMPLATE_COLUMNS = '1fr 1fr 1fr 1fr';

export const BackfillPreviewDialog = ({
  isOpen,
  allPartitions = false,
  includeMissingUpstream,
  setOpen,
  assets,
  keysFiltered,
}: BackfillPreviewDialogProps) => {
  const assetKeys = useMemo(() => assets.map(asAssetKeyInput), [assets]);
  const parentRef = useRef<HTMLDivElement | null>(null);

  const queryResult = useQuery<BackfillPreviewQuery, BackfillPreviewQueryVariables>(
    BACKFILL_PREVIEW_QUERY,
    {
      variables: {
        partitionNames: allPartitions ? undefined : keysFiltered,
        assetKeys,
        includeMissingUpstream,
        allPartitions,
      },
      skip: !isOpen,
      fetchPolicy: includeMissingUpstream ? 'network-only' : 'cache-first',
    },
  );
  const {data, loading, error} = queryResult;

  const selectedAssets = useMemo(
    () => new Map(assets.map((asset) => [tokenForAssetKey(asset.assetKey), asset])),
    [assets],
  );
  const addedAssetKeys = useMemo(
    () =>
      (data?.assetBackfillPreview || [])
        .filter(({assetKey}) => !selectedAssets.has(tokenForAssetKey(assetKey)))
        .map(asAssetKeyInput),
    [data, selectedAssets],
  );
  const metadataResult = useQuery<
    BackfillPreviewMetadataQuery,
    BackfillPreviewMetadataQueryVariables
  >(BACKFILL_PREVIEW_METADATA_QUERY, {
    variables: {assetKeys: addedAssetKeys},
    skip: !isOpen || addedAssetKeys.length === 0,
  });

  const previewRows = useMemo(() => {
    const preview = data?.assetBackfillPreview || [];
    if (loading && !data) {
      return assets.map((asset) => ({...asset, partitions: null}));
    }

    const addedAssets = new Map(
      metadataResult.data?.assetNodes.map((asset) => [tokenForAssetKey(asset.assetKey), asset]),
    );
    return preview.map((item) => {
      const token = tokenForAssetKey(item.assetKey);
      const metadata = selectedAssets.get(token) ?? addedAssets.get(token);
      return {
        assetKey: item.assetKey,
        partitions: item.partitions,
        partitionDefinition: metadata?.partitionDefinition || null,
        backfillPolicy: metadata?.backfillPolicy || null,
      };
    });
  }, [assets, selectedAssets, metadataResult.data, data, loading]);

  const rowVirtualizer = useVirtualizer({
    count: previewRows.length,
    getScrollElement: () => parentRef.current,
    estimateSize: () => 60,
    overscan: 10,
  });
  const totalHeight = rowVirtualizer.getTotalSize();
  const items = rowVirtualizer.getVirtualItems();

  return (
    <Dialog
      title="Backfill preview"
      isOpen={isOpen}
      onClose={() => setOpen(false)}
      style={{width: '90vw', maxWidth: 1100}}
    >
      <Container
        ref={parentRef}
        style={{maxHeight: '50vh'}}
        data-testid={testId('backfill-preview-modal-content')}
      >
        {(error || metadataResult.error) && (
          <Box padding={{vertical: 12, horizontal: 20}} role="alert">
            <Alert
              intent="error"
              title={error ? 'Unable to preview backfill' : 'Unable to load upstream asset details'}
              description={error?.message ?? metadataResult.error?.message}
            />
          </Box>
        )}
        {(!error || previewRows.length > 0) && <BackfillPreviewTableHeader />}
        <Inner totalHeight={totalHeight}>
          {items.map(({index, size, start}) => {
            // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
            const {assetKey, partitionDefinition, backfillPolicy, partitions} = previewRows[index]!;
            const token = tokenForAssetKey(assetKey);

            return (
              <Row
                key={token}
                height={size}
                start={start}
                data-testid={testId(`preview-row-${token}`)}
              >
                <Box
                  className={styles.rowGrid}
                  border={index < previewRows.length - 1 ? 'bottom' : undefined}
                >
                  <RowCell>
                    <AssetLink path={assetKey.path} textStyle="middle-truncate" icon="asset" />
                  </RowCell>
                  {backfillPolicy ? (
                    <RowCell style={{color: Colors.textDefault()}}>
                      {backfillPolicy?.description}
                    </RowCell>
                  ) : (
                    <RowCell>{'\u2013'}</RowCell>
                  )}
                  {partitionDefinition ? (
                    <RowCell style={{color: Colors.textDefault()}}>
                      {partitionDefinition?.description}
                    </RowCell>
                  ) : (
                    <RowCell>{'\u2013'}</RowCell>
                  )}
                  <RowCell style={{color: Colors.textDefault(), alignItems: 'flex-start'}}>
                    {partitions ? (
                      <TargetPartitionsDisplay targetPartitions={partitions} />
                    ) : loading && !data ? (
                      <Spinner purpose="body-text" />
                    ) : (
                      'Unpartitioned · will materialize once'
                    )}
                  </RowCell>
                </Box>
              </Row>
            );
          })}
        </Inner>
      </Container>
      <DialogFooter topBorder>
        <Button intent="primary" autoFocus={true} onClick={() => setOpen(false)}>
          OK
        </Button>
      </DialogFooter>
    </Dialog>
  );
};

export const BackfillPreviewTableHeader = () => {
  return (
    <HeaderRow templateColumns={TEMPLATE_COLUMNS} sticky>
      <HeaderCell>Asset key</HeaderCell>
      <HeaderCell>Backfill policy</HeaderCell>
      <HeaderCell>Partition definition</HeaderCell>
      <HeaderCell>Partitions to launch</HeaderCell>
    </HeaderRow>
  );
};

export const BACKFILL_PREVIEW_QUERY = gql`
  query BackfillPreviewQuery(
    $partitionNames: [String!]
    $assetKeys: [AssetKeyInput!]!
    $allPartitions: Boolean
    $includeMissingUpstream: Boolean
  ) {
    assetBackfillPreview(
      params: {
        partitionNames: $partitionNames
        assetSelection: $assetKeys
        allPartitions: $allPartitions
        includeMissingUpstream: $includeMissingUpstream
      }
    ) {
      assetKey {
        path
      }
      partitions {
        partitionKeys
        ranges {
          start
          end
        }
      }
    }
  }
`;

export const BACKFILL_PREVIEW_METADATA_QUERY = gql`
  query BackfillPreviewMetadataQuery($assetKeys: [AssetKeyInput!]!) {
    assetNodes(assetKeys: $assetKeys) {
      id
      assetKey {
        path
      }
      partitionDefinition {
        description
      }
      backfillPolicy {
        description
      }
    }
  }
`;
