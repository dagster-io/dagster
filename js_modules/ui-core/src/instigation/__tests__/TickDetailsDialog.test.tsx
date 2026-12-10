import {MockedProvider} from '@apollo/client/testing';
import {render, screen} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {MemoryRouter} from 'react-router-dom';

import {
  buildAsset,
  buildAssetCheckhandle,
  buildAssetKey,
  buildAssetNode,
  buildInstigationSelector,
  buildInstigationState,
  buildInstigationTick,
  buildPipelineTag,
  buildRepository,
  buildRepositoryLocation,
  buildRequestedMaterializationsForAsset,
  buildRun,
} from '../../graphql/builders';
import {InstigationTickStatus} from '../../graphql/types';
import {DagsterTag} from '../../runs/RunTag';
import {
  buildQueryMock,
  mockViewportClientRect,
  restoreViewportClientRect,
} from '../../testing/mocking';
import {
  JOB_SELECTED_TICK_QUERY,
  TickDetailSummary,
  TickDetailsDialog,
  TickRequestedJobRunsTable,
} from '../TickDetailsDialog';
import {ASSET_GROUP_QUERY} from '../TickMaterializationsTable';
import {SelectedTickQuery, SelectedTickQueryVariables} from '../types/TickDetailsDialog.types';
import {
  AssetGroupAndLocationQuery,
  AssetGroupAndLocationQueryVariables,
} from '../types/TickMaterializationsTable.types';

type EvaluationDetailDialogProps = {
  isOpen: boolean;
  assetKeyPath?: string[];
  assetCheckName?: string;
};

// The evaluation dialog loads its own data; these tests only check what it's asked to show.
jest.mock('../../assets/AutoMaterializePolicyPage/EvaluationDetailDialog', () => ({
  EvaluationDetailDialog: ({isOpen, assetKeyPath, assetCheckName}: EvaluationDetailDialogProps) =>
    isOpen ? (
      <div>
        Evaluation of {assetCheckName ?? 'asset'} on {assetKeyPath?.join('/')}
      </div>
    ) : null,
}));

describe('TickRequestedJobRunsTable', () => {
  it('renders one row per job with partition keys and job page links', () => {
    render(
      <MemoryRouter>
        <TickRequestedJobRunsTable
          requestedRunsForJobs={[
            {jobName: 'partitioned_job', partitionKeys: ['p1', 'p2']},
            {jobName: 'unpartitioned_job', partitionKeys: []},
          ]}
          instigationSelector={buildInstigationSelector({
            repositoryName: 'foo',
            repositoryLocationName: 'bar',
          })}
        />
      </MemoryRouter>,
    );

    const partitionedLink = screen.getByRole('link', {name: 'partitioned_job'});
    expect(partitionedLink).toHaveAttribute(
      'href',
      expect.stringContaining('/jobs/partitioned_job'),
    );
    expect(screen.getByText('p1, p2')).toBeVisible();

    const unpartitionedLink = screen.getByRole('link', {name: 'unpartitioned_job'});
    expect(unpartitionedLink).toHaveAttribute(
      'href',
      expect.stringContaining('/jobs/unpartitioned_job'),
    );
    expect(screen.getByText('—')).toBeVisible();
  });
});

describe('TickDetailSummary', () => {
  it('includes job runs in the requested count for automation ticks', () => {
    const tick = buildInstigationTick({
      status: InstigationTickStatus.SUCCESS,
      requestedAssetMaterializationCount: 2,
      requestedJobRunCount: 1,
      runIds: [],
      error: null,
    });

    render(
      <MemoryRouter>
        <TickDetailSummary tick={tick} tickResultType="materializations" />
      </MemoryRouter>,
    );

    expect(screen.getByText(/3 requested/)).toBeVisible();
  });
});

describe('TickDetailsDialog', () => {
  const THIS_RUN_ID = 'aaaaaaaa-1111-2222-3333-444455556666';
  const OTHER_RUN_ID = 'bbbbbbbb-1111-2222-3333-444455556666';
  const BACKFILL_ID = 'qwertyui';

  const orders = buildAssetKey({path: ['orders']});
  const users = buildAssetKey({path: ['users']});
  const events = buildAssetKey({path: ['events']});
  const instigationSelector = {
    name: 'my_sensor',
    repositoryName: 'my_repo',
    repositoryLocationName: 'my_location',
  };

  const partitionTag = (value: string) => buildPipelineTag({key: DagsterTag.Partition, value});

  const tickMock = buildQueryMock<SelectedTickQuery, SelectedTickQueryVariables>({
    query: JOB_SELECTED_TICK_QUERY,
    variables: {instigationSelector, tickId: '1'},
    data: {
      instigationStateOrError: buildInstigationState({
        id: 'state',
        tick: buildInstigationTick({
          id: 'tick',
          tickId: '1',
          status: InstigationTickStatus.SUCCESS,
          requestedAssetMaterializationCount: 5,
          requestedJobRunCount: 0,
          autoMaterializeAssetEvaluationId: '42',
          error: null,
          runIds: [OTHER_RUN_ID, THIS_RUN_ID, BACKFILL_ID],
          runs: [
            buildRun({
              id: OTHER_RUN_ID,
              tags: [partitionTag('2026-11-15')],
              assetSelection: [orders],
              assetCheckSelection: [],
            }),
            buildRun({
              id: THIS_RUN_ID,
              tags: [partitionTag('2026-11-16')],
              assetSelection: [orders],
              assetCheckSelection: [buildAssetCheckhandle({name: 'users_valid', assetKey: users})],
            }),
          ],
          requestedMaterializationsForAssets: [
            buildRequestedMaterializationsForAsset({assetKey: orders, partitionKeys: ['1', '2']}),
            buildRequestedMaterializationsForAsset({
              assetKey: users,
              partitionKeys: ['users_valid'],
            }),
            buildRequestedMaterializationsForAsset({assetKey: events, partitionKeys: ['1', '2']}),
          ],
        }),
      }),
    },
  });

  const groupMocks = [orders, users, events].map(({path}) =>
    buildQueryMock<AssetGroupAndLocationQuery, AssetGroupAndLocationQueryVariables>({
      query: ASSET_GROUP_QUERY,
      variables: {assetKey: {path}},
      data: {
        assetOrError: buildAsset({
          id: path.join('.'),
          definition: buildAssetNode({
            id: path.join('.'),
            groupName: 'my_group',
            repository: buildRepository({
              id: 'repo',
              name: 'my_repo',
              location: buildRepositoryLocation({id: 'location', name: 'my_location'}),
            }),
          }),
        }),
      },
      maxUsageCount: Number.POSITIVE_INFINITY,
    }),
  );

  const renderDialog = () =>
    render(
      <MemoryRouter>
        <MockedProvider mocks={[tickMock, ...groupMocks]}>
          <TickDetailsDialog
            isOpen
            tickId="1"
            instigationSelector={instigationSelector}
            openedFrom={{id: THIS_RUN_ID, rootRunId: null, tags: []}}
            onClose={jest.fn()}
          />
        </MockedProvider>
      </MemoryRouter>,
    );

  beforeAll(() => {
    mockViewportClientRect();
  });

  afterAll(() => {
    restoreViewportClientRect();
  });

  it('groups requests by run and backfill', async () => {
    renderDialog();

    expect(await screen.findByText('Included in this run (aaaaaaaa) · 2026-11-16')).toBeVisible();

    const runLink = await screen.findByRole('link', {name: 'bbbbbbbb'});
    expect(runLink).toHaveAttribute('href', `/runs/${OTHER_RUN_ID}`);
    expect(runLink.parentElement).toHaveTextContent('Included in run bbbbbbbb · 2026-11-15');

    const backfillLink = await screen.findByRole('link', {name: BACKFILL_ID});
    expect(backfillLink).toHaveAttribute('href', `/runs/b/${BACKFILL_ID}`);

    // One per run for the partitioned asset, and the backfill's total.
    expect(
      await screen.findAllByRole('button', {name: '1 materialization requested'}),
    ).toHaveLength(2);
    expect(await screen.findByRole('button', {name: '2 materializations requested'})).toBeVisible();
  });

  it('filters within groups and opens the evaluation of a check', async () => {
    const user = userEvent.setup();
    renderDialog();

    await user.type(await screen.findByPlaceholderText('Filter by asset key…'), 'users_valid');
    expect(await screen.findByText(/Included in this run/)).toBeVisible();
    expect(screen.queryByRole('link', {name: 'bbbbbbbb'})).not.toBeInTheDocument();

    await user.click(await screen.findByRole('button', {name: 'Check requested'}));
    expect(await screen.findByText('Evaluation of users_valid on users')).toBeVisible();
  });
});
