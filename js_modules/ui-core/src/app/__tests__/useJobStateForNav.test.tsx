import {MockedProvider, MockedResponse} from '@apollo/client/testing';
import {render, screen} from '@testing-library/react';
import {useContext} from 'react';

import {buildPythonError, buildWorkspaceLocationEntry} from '../../graphql/builders';
import {RepositoryLocationLoadStatus} from '../../graphql/types';
import {
  WorkspaceContext,
  WorkspaceProvider,
} from '../../workspace/WorkspaceContext/WorkspaceContext';
import {LOCATION_WORKSPACE_QUERY} from '../../workspace/WorkspaceContext/WorkspaceQueries';
import {buildWorkspaceMocks} from '../../workspace/WorkspaceContext/__fixtures__/Workspace.fixtures';
import {DEFAULT_JOB_STATE_STORAGE_KEY, useJobStateForNav} from '../AppTopNav/useJobStateForNav';
import {
  locationWithJob,
  locationWithoutJob,
  workspaceWithDunderJob,
  workspaceWithJob,
  workspaceWithNoJobs,
} from '../__fixtures__/useJobStateForNav.fixtures';

const STORAGE_KEY = 'test.job-state-for-nav';

// Fetches in flight are deduped across tests by location name, so a stalled location needs a name
// that no other test loads.
const stalledLocation = {...locationWithoutJob, name: 'stalled_workspace'};

const overrideLocationQuery = (
  mocks: MockedResponse[],
  locationName: string,
  override: Partial<MockedResponse>,
) =>
  mocks.map((mock) =>
    mock.request.query === LOCATION_WORKSPACE_QUERY && mock.request.variables?.name === locationName
      ? {...mock, ...override}
      : mock,
  );

const stallLocationQuery = (mocks: MockedResponse[], locationName: string) =>
  overrideLocationQuery(mocks, locationName, {delay: 100000});

describe('useJobStateForNav', () => {
  const Test = ({storageKey}: {storageKey?: string}) => {
    const value = useJobStateForNav(storageKey);
    const {allRepos, loadingNonAssets} = useContext(WorkspaceContext);
    return (
      <div>
        <div>{value}</div>
        <div>{loadingNonAssets ? 'workspace-loading' : 'workspace-loaded'}</div>
        <div>repos: {allRepos.length}</div>
      </div>
    );
  };

  afterEach(() => {
    jest.restoreAllMocks();
    window.localStorage.clear();
  });

  it('returns `unknown` if still loading, then finds jobs and returns `has-jobs`', async () => {
    render(
      <MockedProvider mocks={workspaceWithJob}>
        <WorkspaceProvider>
          <Test />
        </WorkspaceProvider>
      </MockedProvider>,
    );

    expect(screen.getByText(/unknown/i)).toBeVisible();

    const found = await screen.findByText(/has-jobs/i);
    expect(found).toBeVisible();
  });

  it('returns `no-jobs` if no jobs found after loading', async () => {
    render(
      <MockedProvider mocks={workspaceWithNoJobs}>
        <WorkspaceProvider>
          <Test />
        </WorkspaceProvider>
      </MockedProvider>,
    );

    expect(screen.getByText(/unknown/i)).toBeVisible();

    const found = await screen.findByText(/no-jobs/i);
    expect(found).toBeVisible();
  });

  it('returns `no-jobs` if only dunder job found', async () => {
    render(
      <MockedProvider mocks={workspaceWithDunderJob}>
        <WorkspaceProvider>
          <Test />
        </WorkspaceProvider>
      </MockedProvider>,
    );

    expect(screen.getByText(/unknown/i)).toBeVisible();

    const found = await screen.findByText(/no-jobs/i);
    expect(found).toBeVisible();
  });

  it('returns `has-jobs` once any location has a job, before the rest finish loading', async () => {
    const mocks = stallLocationQuery(
      buildWorkspaceMocks([locationWithJob, stalledLocation]),
      stalledLocation.name,
    );
    render(
      <MockedProvider mocks={mocks}>
        <WorkspaceProvider>
          <Test />
        </WorkspaceProvider>
      </MockedProvider>,
    );

    expect(await screen.findByText(/has-jobs/i)).toBeVisible();
    expect(screen.getByText('workspace-loading')).toBeVisible();
  });

  it('returns the stored value while loading, then the loaded value, and stores it', async () => {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify('has-jobs'));
    render(
      <MockedProvider mocks={workspaceWithNoJobs}>
        <WorkspaceProvider>
          <Test storageKey={STORAGE_KEY} />
        </WorkspaceProvider>
      </MockedProvider>,
    );

    expect(screen.getByText(/has-jobs/i)).toBeVisible();
    expect(await screen.findByText(/no-jobs/i)).toBeVisible();
    expect(JSON.parse(window.localStorage.getItem(STORAGE_KEY) ?? 'null')).toBe('no-jobs');
  });

  it('ignores invalid stored values', async () => {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify('garbage'));
    render(
      <MockedProvider mocks={workspaceWithJob}>
        <WorkspaceProvider>
          <Test storageKey={STORAGE_KEY} />
        </WorkspaceProvider>
      </MockedProvider>,
    );

    expect(screen.getByText(/unknown/i)).toBeVisible();
    expect(await screen.findByText(/has-jobs/i)).toBeVisible();
  });

  it('does not conclude `no-jobs` while a location is still being fetched', async () => {
    const mocks = stallLocationQuery(
      buildWorkspaceMocks([locationWithoutJob, stalledLocation]),
      stalledLocation.name,
    );
    render(
      <MockedProvider mocks={mocks}>
        <WorkspaceProvider>
          <Test storageKey={STORAGE_KEY} />
        </WorkspaceProvider>
      </MockedProvider>,
    );

    expect(await screen.findByText('repos: 1')).toBeVisible();
    expect(screen.getByText('workspace-loading')).toBeVisible();
    expect(screen.getByText('unknown')).toBeVisible();
    expect(window.localStorage.getItem(STORAGE_KEY)).toBeNull();
  });

  const erroredLocation = buildWorkspaceLocationEntry({
    name: 'errored_workspace',
    locationOrLoadError: buildPythonError(),
  });
  const startingLocation = buildWorkspaceLocationEntry({
    name: 'starting_workspace',
    loadStatus: RepositoryLocationLoadStatus.LOADING,
    locationOrLoadError: null,
  });
  const inconclusiveWorkspaces: [string, MockedResponse[]][] = [
    ['is empty', buildWorkspaceMocks([])],
    ['has an errored location', buildWorkspaceMocks([locationWithoutJob, erroredLocation])],
    ['has a starting location', buildWorkspaceMocks([locationWithoutJob, startingLocation])],
    [
      'has a location whose entry is an error',
      overrideLocationQuery(
        buildWorkspaceMocks([locationWithoutJob, {...erroredLocation, name: 'error_entry'}]),
        'error_entry',
        {result: {data: {__typename: 'Query', workspaceLocationEntryOrError: buildPythonError()}}},
      ),
    ],
    [
      'has a location whose entry is null',
      overrideLocationQuery(
        buildWorkspaceMocks([locationWithoutJob, {...erroredLocation, name: 'null_entry'}]),
        'null_entry',
        {result: {data: {__typename: 'Query', workspaceLocationEntryOrError: null}}},
      ),
    ],
  ];

  it.each(inconclusiveWorkspaces)(
    'returns `unknown` and stores nothing if the loaded workspace %s',
    async (_, mocks) => {
      render(
        <MockedProvider mocks={mocks}>
          <WorkspaceProvider>
            <Test storageKey={STORAGE_KEY} />
          </WorkspaceProvider>
        </MockedProvider>,
      );

      expect(await screen.findByText('workspace-loaded')).toBeVisible();
      expect(screen.getByText('unknown')).toBeVisible();
      expect(window.localStorage.getItem(STORAGE_KEY)).toBeNull();
    },
  );

  it.each(inconclusiveWorkspaces)(
    'keeps the stored value if the loaded workspace %s',
    async (_, mocks) => {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify('has-jobs'));
      render(
        <MockedProvider mocks={mocks}>
          <WorkspaceProvider>
            <Test storageKey={STORAGE_KEY} />
          </WorkspaceProvider>
        </MockedProvider>,
      );

      expect(await screen.findByText('workspace-loaded')).toBeVisible();
      expect(screen.getByText('has-jobs')).toBeVisible();
      expect(window.localStorage.getItem(STORAGE_KEY)).toBe(JSON.stringify('has-jobs'));
    },
  );

  it('returns and stores `no-jobs` if every location loaded without jobs', async () => {
    const mocks = buildWorkspaceMocks([
      locationWithoutJob,
      {...locationWithoutJob, name: 'another_workspace'},
    ]);
    render(
      <MockedProvider mocks={mocks}>
        <WorkspaceProvider>
          <Test storageKey={STORAGE_KEY} />
        </WorkspaceProvider>
      </MockedProvider>,
    );

    expect(await screen.findByText('no-jobs')).toBeVisible();
    expect(window.localStorage.getItem(STORAGE_KEY)).toBe(JSON.stringify('no-jobs'));
  });

  it('uses the default key for the stored value when no key is given', async () => {
    window.localStorage.setItem(DEFAULT_JOB_STATE_STORAGE_KEY, JSON.stringify('no-jobs'));
    render(
      <MockedProvider mocks={workspaceWithJob}>
        <WorkspaceProvider>
          <Test />
        </WorkspaceProvider>
      </MockedProvider>,
    );

    expect(screen.getByText('no-jobs')).toBeVisible();
    expect(await screen.findByText('has-jobs')).toBeVisible();
    expect(window.localStorage.getItem(DEFAULT_JOB_STATE_STORAGE_KEY)).toBe(
      JSON.stringify('has-jobs'),
    );
  });

  it('still returns the loaded value if writing to storage throws', async () => {
    const setItem = jest.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new DOMException('Quota exceeded', 'QuotaExceededError');
    });
    render(
      <MockedProvider mocks={workspaceWithJob}>
        <WorkspaceProvider>
          <Test storageKey={STORAGE_KEY} />
        </WorkspaceProvider>
      </MockedProvider>,
    );

    expect(await screen.findByText('workspace-loaded')).toBeVisible();
    expect(setItem).toHaveBeenCalledWith(STORAGE_KEY, JSON.stringify('has-jobs'));
    expect(screen.getByText('has-jobs')).toBeVisible();
  });
});
