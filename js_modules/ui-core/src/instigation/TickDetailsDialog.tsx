import 'chartjs-adapter-date-fns';
import {
  Box,
  Button,
  ButtonLink,
  Dialog,
  DialogFooter,
  DialogHeader,
  Heading,
  MiddleTruncate,
  NonIdealState,
  SpinnerWithText,
  Table,
  Tag,
} from '@dagster-io/ui-components';
import {useMemo} from 'react';
import {Link} from 'react-router-dom';

import {RunList, TargetedRunList} from './InstigationTick';
import {HISTORY_TICK_FRAGMENT} from './InstigationUtils';
import {TickMaterializationsTable} from './TickMaterializationsTable';
import {TickOpenedFrom} from './groupTickRequests';
import {getTickResultType} from './util';
import {gql, useQuery} from '../apollo-client';
import {HistoryTickFragment} from './types/InstigationUtils.types';
import {SelectedTickQuery, SelectedTickQueryVariables} from './types/TickDetailsDialog.types';
import {showCustomAlert} from '../app/CustomAlertProvider';
import {PYTHON_ERROR_FRAGMENT} from '../app/PythonErrorFragment';
import {PythonErrorInfo} from '../app/PythonErrorInfo';
import {formatElapsedTimeWithoutMsec} from '../app/Util';
import {Timestamp} from '../app/time/Timestamp';
import {AssetDaemonTickFragment} from '../assets/auto-materialization/types/AssetDaemonTicksQuery.types';
import {
  DynamicPartitionsRequestType,
  InstigationSelector,
  InstigationTickStatus,
} from '../graphql/types';
import {TimestampDisplay} from '../schedules/TimestampDisplay';
import {TickResultType} from '../ticks/TickStatusTag';
import {buildRepoAddress} from '../workspace/buildRepoAddress';
import {workspacePathFromAddress} from '../workspace/workspacePath';
type DynamicPartitionsRequestResult = {
  partitionKeys: string[] | null;
  partitionsDefName: string;
  skippedPartitionKeys: string[];
  type: DynamicPartitionsRequestType;
};

interface DialogProps extends InnerProps {
  onClose: () => void;
  isOpen: boolean;
}

export const TickDetailsDialog = ({
  tickId,
  isOpen,
  instigationSelector,
  openedFrom,
  onClose,
}: DialogProps) => {
  return (
    <Dialog
      isOpen={isOpen}
      onClose={onClose}
      style={{width: '80vw', maxWidth: '1200px', minWidth: '600px'}}
    >
      <TickDetailsDialogImpl
        tickId={tickId}
        instigationSelector={instigationSelector}
        openedFrom={openedFrom}
      />
      <DialogFooter topBorder>
        <Button onClick={onClose}>Close</Button>
      </DialogFooter>
    </Dialog>
  );
};

interface InnerProps {
  tickId: string | undefined;
  instigationSelector: InstigationSelector;
  openedFrom?: TickOpenedFrom;
}

const TickDetailsDialogImpl = ({tickId, instigationSelector, openedFrom}: InnerProps) => {
  const {data, loading} = useQuery<SelectedTickQuery, SelectedTickQueryVariables>(
    JOB_SELECTED_TICK_QUERY,
    {
      variables: {instigationSelector, tickId: tickId || ''},
      skip: !tickId,
    },
  );

  const tick =
    data?.instigationStateOrError.__typename === 'InstigationState'
      ? data?.instigationStateOrError.tick
      : undefined;

  const [addedPartitionRequests, deletedPartitionRequests] = useMemo(() => {
    const added = tick?.dynamicPartitionsRequestResults.filter(
      (request) =>
        request.type === DynamicPartitionsRequestType.ADD_PARTITIONS &&
        request.partitionKeys?.length,
    );
    const deleted = tick?.dynamicPartitionsRequestResults.filter(
      (request) =>
        request.type === DynamicPartitionsRequestType.DELETE_PARTITIONS &&
        request.partitionKeys?.length,
    );
    return [added, deleted];
  }, [tick?.dynamicPartitionsRequestResults]);

  if (loading) {
    return (
      <>
        <DialogHeader label={`Tick for ${instigationSelector.name}`} />
        <Box style={{padding: 64}} flex={{alignItems: 'center', justifyContent: 'center'}}>
          <SpinnerWithText label="Loading tick details…" />
        </Box>
      </>
    );
  }

  if (!tick) {
    return (
      <>
        <DialogHeader label={`Tick for ${instigationSelector.name}`} />
        <Box style={{padding: 64}} flex={{alignItems: 'center', justifyContent: 'center'}}>
          <NonIdealState
            icon="no-results"
            title="Tick details not found"
            description="Details for this tick could not be found."
          />
        </Box>
      </>
    );
  }

  const resultType = getTickResultType(tick);

  return (
    <>
      <DialogHeader
        label={
          <>
            <span>Tick for {instigationSelector.name}: </span>
            <TimestampDisplay
              timestamp={tick.timestamp}
              timeFormat={{showTimezone: false, showSeconds: true}}
            />
          </>
        }
      />
      <Box padding={{vertical: 12, horizontal: 24}} border="bottom">
        <TickDetailSummary tick={tick} tickResultType={resultType} />
      </Box>
      {resultType === 'materializations' && tick.requestedRunsForJobs.length > 0 ? (
        <TickRequestedJobRunsTable
          requestedRunsForJobs={tick.requestedRunsForJobs}
          instigationSelector={instigationSelector}
        />
      ) : null}
      {resultType === 'materializations' ? (
        <TickMaterializationsTable tick={tick} openedFrom={openedFrom} />
      ) : null}
      {resultType === 'runs' ? (
        <div style={{height: '500px', overflowY: 'auto'}}>
          {tick.runIds.length ? (
            <>
              <Box padding={{vertical: 16, horizontal: 24}} border="bottom">
                <Heading size={14} weight={600}>
                  Requested runs
                </Heading>
              </Box>
              <RunList runIds={tick.runIds} />
            </>
          ) : tick.originRunIds.length ? (
            <TargetedRunList originRunIds={tick.originRunIds} />
          ) : null}
          {addedPartitionRequests?.length ? (
            <>
              <Box padding={{vertical: 12, horizontal: 24}} border="bottom">
                <Heading size={14} weight={600}>
                  Added partitions
                </Heading>
              </Box>
              <PartitionsTable partitions={addedPartitionRequests} />
            </>
          ) : null}
          {deletedPartitionRequests?.length ? (
            <>
              <Box padding={{vertical: 12, horizontal: 24}} border="bottom">
                <Heading size={14} weight={600}>
                  Deleted partitions
                </Heading>
              </Box>
              <PartitionsTable partitions={deletedPartitionRequests} />
            </>
          ) : null}
          {tick.error ? (
            <Box padding={24}>
              <PythonErrorInfo error={tick.error} />
            </Box>
          ) : null}
          {tick.skipReason ? (
            <Box padding={24}>
              <strong>Skip reason:</strong> {tick.skipReason}
            </Box>
          ) : null}
        </div>
      ) : null}
    </>
  );
};

export const TickRequestedJobRunsTable = ({
  requestedRunsForJobs,
  instigationSelector,
}: {
  requestedRunsForJobs: {jobName: string; partitionKeys: string[]}[];
  instigationSelector: InstigationSelector;
}) => {
  const repoAddress = buildRepoAddress(
    instigationSelector.repositoryName,
    instigationSelector.repositoryLocationName,
  );
  return (
    <>
      <Box padding={{vertical: 16, horizontal: 24}} border="bottom">
        <Heading size={14} weight={600}>
          Requested job runs
        </Heading>
      </Box>
      <Table>
        <thead>
          <tr>
            <th>Job</th>
            <th>Partitions</th>
          </tr>
        </thead>
        <tbody>
          {requestedRunsForJobs.map(({jobName, partitionKeys}) => (
            <tr key={jobName}>
              <td>
                <Link to={workspacePathFromAddress(repoAddress, `/jobs/${jobName}`)}>
                  {jobName}
                </Link>
              </td>
              <td>{partitionKeys.length ? partitionKeys.join(', ') : '—'}</td>
            </tr>
          ))}
        </tbody>
      </Table>
    </>
  );
};

export function TickDetailSummary({
  tick,
  tickResultType,
}: {
  tick: HistoryTickFragment | AssetDaemonTickFragment;
  tickResultType: TickResultType;
}) {
  const intent = useMemo(() => {
    switch (tick?.status) {
      case InstigationTickStatus.FAILURE:
        return 'danger';
      case InstigationTickStatus.STARTED:
        return 'primary';
      case InstigationTickStatus.SUCCESS:
        return 'success';
    }
    return undefined;
  }, [tick]);

  return (
    <>
      <div style={{display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: 12}}>
        <Box flex={{direction: 'column', gap: 4}}>
          <Heading size={14} weight={600}>
            Status
          </Heading>
          <Box flex={{direction: 'row', gap: 4, alignItems: 'center'}}>
            <Tag intent={intent}>
              {tick.status === InstigationTickStatus.STARTED ? (
                'Evaluating…'
              ) : (
                <>
                  {(tickResultType === 'materializations' || !('runIds' in tick)
                    ? tick.requestedAssetMaterializationCount + tick.requestedJobRunCount
                    : tick.runIds.length) ?? 0}{' '}
                  requested
                </>
              )}
            </Tag>
            {tick.error ? (
              <ButtonLink
                onClick={() => {
                  showCustomAlert({
                    title: 'Tick error',
                    // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
                    body: <PythonErrorInfo error={tick.error!} />,
                  });
                }}
              >
                View error
              </ButtonLink>
            ) : null}
          </Box>
        </Box>
        <Box flex={{direction: 'column', gap: 4}}>
          <Heading size={14} weight={600}>
            Timestamp
          </Heading>
          <div>
            {tick ? (
              <Timestamp timestamp={{unix: tick.timestamp}} timeFormat={{showTimezone: true}} />
            ) : (
              '–'
            )}
          </div>
        </Box>
        <Box flex={{direction: 'column', gap: 4}}>
          <Heading size={14} weight={600}>
            Duration
          </Heading>
          <div>
            {tick?.endTimestamp
              ? formatElapsedTimeWithoutMsec(tick.endTimestamp * 1000 - tick.timestamp * 1000)
              : '\u2013'}
          </div>
        </Box>
      </div>
    </>
  );
}

function PartitionsTable({partitions}: {partitions: DynamicPartitionsRequestResult[]}) {
  return (
    <Table>
      <thead>
        <tr>
          <th>Partition definition</th>
          <th>Partition</th>
        </tr>
      </thead>
      <tbody>
        {partitions.flatMap((partition) =>
          partition.partitionKeys?.map((key) => (
            <tr key={key}>
              <td>
                <MiddleTruncate text={partition.partitionsDefName} />
              </td>
              <td>
                <MiddleTruncate text={key} />
              </td>
            </tr>
          )),
        )}
      </tbody>
    </Table>
  );
}

export const JOB_SELECTED_TICK_QUERY = gql`
  query SelectedTickQuery($instigationSelector: InstigationSelector!, $tickId: ID!) {
    instigationStateOrError(instigationSelector: $instigationSelector) {
      ... on InstigationState {
        id
        tick(tickId: $tickId) {
          id
          ...HistoryTick
          requestedAssetMaterializationCount
          autoMaterializeAssetEvaluationId
          requestedMaterializationsForAssets {
            assetKey {
              path
            }
            partitionKeys
          }
          requestedRunsForJobs {
            jobName
            partitionKeys
          }
          runs {
            id
            tags {
              key
              value
            }
            assetSelection {
              path
            }
            assetCheckSelection {
              name
              assetKey {
                path
              }
            }
          }
        }
      }
    }
  }

  ${PYTHON_ERROR_FRAGMENT}
  ${HISTORY_TICK_FRAGMENT}
`;
