import {DagsterTag} from '../../runs/RunTag';
import {TickRequestGroup, groupTickRequests} from '../groupTickRequests';

const BACKFILL_ID = 'abcdefgh';

const key = (name: string) => ({path: [name]});

type RunOptions = {
  assets?: string[] | null;
  checks?: {name: string; asset: string}[];
  partition?: string;
};

const run = (id: string, {assets = [], checks = [], partition}: RunOptions = {}) => ({
  id,
  tags: partition ? [{key: DagsterTag.Partition, value: partition}] : [],
  assetSelection: assets && assets.map(key),
  assetCheckSelection: checks.map(({name, asset}) => ({name, assetKey: key(asset)})),
});

const requested = (assets: Record<string, string[]>) =>
  Object.entries(assets).map(([name, partitionKeys]) => ({assetKey: key(name), partitionKeys}));

// One readable line per group, so a test shows the whole list at a glance.
const describeGroups = (groups: TickRequestGroup[]) =>
  groups.map((group) => {
    const requests = group.requests
      .map((request) =>
        request.kind === 'check'
          ? `${request.check.name} on ${request.assetKey.path}`
          : `${request.assetKey.path}[${request.partitionKeys}]`,
      )
      .join(' ');
    switch (group.kind) {
      case 'run':
        return `${group.isOpenedFrom ? 'this run' : 'run'} ${group.id} (${group.partitionLabel}): ${requests}`;
      case 'backfill':
        return `backfill ${group.id}${group.hasDeletedRuns ? ' or deleted' : ''}: ${requests}`;
      case 'other':
        return `other: ${requests}`;
    }
  });

describe('groupTickRequests', () => {
  it('lists every asset in one group when the tick has no run data', () => {
    const groups = groupTickRequests({
      requestedMaterializationsForAssets: requested({orders: ['1', '2'], accounts: []}),
    });
    expect(describeGroups(groups)).toEqual(['other: accounts[] orders[1,2]']);
  });

  it('keeps the tick order of runs, and lists an asset under each run that includes it', () => {
    const groups = groupTickRequests({
      requestedMaterializationsForAssets: requested({orders: ['1', '2'], accounts: ['2']}),
      runIds: ['a', 'b'],
      runs: [
        run('a', {assets: ['orders'], partition: '1'}),
        run('b', {assets: ['orders', 'accounts'], partition: '2'}),
      ],
    });
    expect(describeGroups(groups)).toEqual([
      'run a (1): orders[]',
      'run b (2): accounts[] orders[]',
    ]);
  });

  it('puts the run the tick was opened from first', () => {
    const groups = groupTickRequests(
      {
        requestedMaterializationsForAssets: requested({orders: []}),
        runIds: ['a', 'b'],
        runs: [run('a', {assets: ['orders']}), run('b', {assets: ['orders']})],
      },
      {id: 'b', rootRunId: null, tags: []},
    );
    expect(describeGroups(groups)).toEqual([
      'this run b (null): orders[]',
      'run a (null): orders[]',
    ]);
  });

  it('puts the original run first when the tick was opened from its retry', () => {
    const groups = groupTickRequests(
      {
        requestedMaterializationsForAssets: requested({orders: []}),
        runIds: ['a', 'b'],
        runs: [run('a', {assets: ['orders']}), run('b', {assets: ['orders']})],
      },
      {id: 'retry-of-b', rootRunId: 'b', tags: []},
    );
    expect(describeGroups(groups)).toEqual(['run b (null): orders[]', 'run a (null): orders[]']);
  });

  it('lists a check only when its asset is not in the same run', () => {
    const groups = groupTickRequests({
      requestedMaterializationsForAssets: requested({
        orders: ['orders_valid'],
        users: ['users_valid'],
      }),
      runIds: ['a'],
      runs: [
        run('a', {
          assets: ['orders'],
          checks: [
            {name: 'orders_valid', asset: 'orders'},
            {name: 'users_valid', asset: 'users'},
          ],
        }),
      ],
    });
    expect(describeGroups(groups)).toEqual(['run a (null): orders[] users_valid on users']);
  });

  it.each([
    ['a run in the backfill', {id: 'x', tags: [{key: DagsterTag.Backfill, value: BACKFILL_ID}]}],
    ['the backfill itself', {id: BACKFILL_ID, tags: []}],
  ])('puts assets no run covers in the backfill, first when opened from %s', (_, openedFrom) => {
    const tick = {
      requestedMaterializationsForAssets: requested({orders: ['1', '2'], accounts: []}),
      runIds: ['a', BACKFILL_ID],
      runs: [run('a', {assets: ['accounts']})],
    };
    const runLine = 'run a (null): accounts[]';
    const backfillLine = `backfill ${BACKFILL_ID}: orders[1,2]`;
    expect(describeGroups(groupTickRequests(tick))).toEqual([runLine, backfillLine]);
    expect(describeGroups(groupTickRequests(tick, openedFrom))).toEqual([backfillLine, runLine]);
  });

  it('keeps a backfilled asset and its partitions in the backfill when a run only checks it', () => {
    const groups = groupTickRequests({
      requestedMaterializationsForAssets: requested({orders: ['1', '2', 'orders_valid']}),
      runIds: ['a', BACKFILL_ID],
      runs: [run('a', {checks: [{name: 'orders_valid', asset: 'orders'}]})],
    });
    expect(describeGroups(groups)).toEqual([
      'run a (null): orders_valid on orders',
      `backfill ${BACKFILL_ID}: orders[1,2]`,
    ]);
  });

  it('says the backfill group may include deleted runs when the tick has lost some', () => {
    const groups = groupTickRequests({
      requestedMaterializationsForAssets: requested({orders: [], accounts: []}),
      runIds: ['a', 'deleted', BACKFILL_ID],
      runs: [run('a', {assets: ['accounts']})],
    });
    expect(describeGroups(groups)).toEqual([
      'run a (null): accounts[]',
      `backfill ${BACKFILL_ID} or deleted: orders[]`,
    ]);
  });

  it('puts the assets of a deleted run last, and skips whole-job runs', () => {
    const groups = groupTickRequests({
      requestedMaterializationsForAssets: requested({orders: [], accounts: []}),
      runIds: ['job', 'a', 'deleted'],
      runs: [run('job', {assets: null}), run('a', {assets: ['orders']})],
    });
    expect(describeGroups(groups)).toEqual(['run a (null): orders[]', 'other: accounts[]']);
  });
});
