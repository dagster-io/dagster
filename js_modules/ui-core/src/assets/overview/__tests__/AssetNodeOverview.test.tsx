import {render, screen} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {MemoryRouter} from 'react-router-dom';

import {AssetBaseData} from '../../../asset-data/AssetBaseDataProvider';
import {AssetStaleStatusData} from '../../../asset-data/AssetStaleStatusDataProvider';
import {tokenForAssetKey} from '../../../asset-graph/Utils';
import {buildAssetKey, buildAssetNode} from '../../../graphql/builders';
import {WorkspaceAssetNode} from '../../useAllAssets';
import {AssetNodeOverview} from '../AssetNodeOverview';

jest.mock('../../useLatestEvents', () => ({
  useLatestEvents: () => ({materialization: undefined, observation: undefined, loading: false}),
}));
jest.mock('../DefinitionSection', () => ({DefinitionSection: () => null}));

const buildNode = (name: string): WorkspaceAssetNode =>
  buildAssetNode({
    assetKey: buildAssetKey({path: [name]}),
    description: null,
    internalFreshnessPolicy: null,
    isExecutable: false,
  });

const buildNodes = (prefix: string, count: number) =>
  Array.from({length: count}, (_, i) => buildNode(`${prefix}_${String(i).padStart(2, '0')}`));

const tokens = (nodes: WorkspaceAssetNode[]) => nodes.map((n) => tokenForAssetKey(n.assetKey));

// Counts open subscriptions per key, so a row that unmounts without unsubscribing stays listed.
const trackBaseDataSubscriptions = () => {
  const open = new Map<string, number>();
  jest.spyOn(AssetBaseData.manager, 'subscribe').mockImplementation((key) => {
    open.set(key, (open.get(key) ?? 0) + 1);
    let closed = false;
    return () => {
      if (closed) {
        return;
      }
      closed = true;
      const count = (open.get(key) ?? 0) - 1;
      if (count > 0) {
        open.set(key, count);
      } else {
        open.delete(key);
      }
    };
  });
  return () => Array.from(open.keys()).sort();
};

describe('AssetNodeOverview', () => {
  let subscribedKeys: () => string[];
  let staleSubscribe: jest.SpyInstance;

  beforeEach(() => {
    subscribedKeys = trackBaseDataSubscriptions();
    staleSubscribe = jest
      .spyOn(AssetStaleStatusData.manager, 'subscribe')
      .mockReturnValue(() => {});
  });

  afterEach(() => {
    jest.restoreAllMocks();
  });

  it('subscribes to live data only for the neighbors that are displayed', async () => {
    const node = buildNode('current');
    const upstream = buildNodes('up', 25);
    const downstream = buildNodes('down', 22);

    render(
      <MemoryRouter>
        <AssetNodeOverview
          assetKey={node.assetKey}
          assetNode={null}
          cachedAssetNode={node}
          upstream={upstream}
          downstream={downstream}
          liveData={undefined}
          dependsOnSelf={false}
        />
      </MemoryRouter>,
    );

    const firstTwenty = [
      ...tokens(downstream.slice(0, 20)),
      ...tokens(upstream.slice(0, 20)),
    ].sort();

    const showMoreUpstream = await screen.findByRole('button', {name: 'Show 5 more'});
    expect(subscribedKeys()).toEqual(firstTwenty);

    await userEvent.click(showMoreUpstream);
    expect(subscribedKeys()).toEqual(
      [...tokens(downstream.slice(0, 20)), ...tokens(upstream)].sort(),
    );

    await userEvent.click(screen.getByRole('button', {name: 'Show less'}));
    expect(subscribedKeys()).toEqual(firstTwenty);

    expect(staleSubscribe).not.toHaveBeenCalled();
  });
});
