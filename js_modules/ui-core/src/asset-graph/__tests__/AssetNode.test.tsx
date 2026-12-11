import {MockedProvider} from '@apollo/client/testing';
import {render, screen, waitFor} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';

import * as Flags from '../../app/Flags';
import {withMiddleTruncation} from '../../app/Util';
import {AssetBaseData} from '../../asset-data/AssetBaseDataProvider';
import {AssetHealthData} from '../../asset-data/AssetHealthDataProvider';
import {AssetLiveDataProvider} from '../../asset-data/AssetLiveDataProvider';
import {AssetStaleStatusData} from '../../asset-data/AssetStaleStatusDataProvider';
import {AssetHealthFragment} from '../../asset-data/types/AssetHealthDataProvider.types';
import {
  buildAsset,
  buildAssetHealth,
  buildAssetHealthFreshnessMeta,
  buildAssetKey,
  buildAssetNode,
  buildFreshnessStatusInfo,
  buildStaleCause,
} from '../../graphql/builders';
import {AssetHealthStatus} from '../../graphql/types';
import {AssetNode, AssetNodeWithLiveData} from '../AssetNode';
import {AllAssetNodeFacets} from '../AssetNodeFacets';
import {AssetNodeFacet} from '../AssetNodeFacetsUtil';
import {LiveDataForNodeWithStaleData, MISSING_LIVE_DATA, tokenForAssetKey} from '../Utils';
import {
  AssetNodeScenariosBase,
  AssetNodeScenariosPartitioned,
  AssetNodeScenariosSource,
} from '../__fixtures__/AssetNode.fixtures';
import {ASSET_NODE_NAME_MAX_LENGTH} from '../layout';
import {AssetNodeFragment} from '../types/AssetNode.types';

interface AssetNodeScenario {
  title: string;
  liveData: LiveDataForNodeWithStaleData | undefined;
  healthData?: AssetHealthFragment;
  definition: AssetNodeFragment;
  expectedText: string[];
}

const Scenarios = [
  ...AssetNodeScenariosBase,
  ...AssetNodeScenariosPartitioned,
  ...AssetNodeScenariosSource,
];

const mockAllAssetKeys = new Set(Scenarios.map((s) => tokenForAssetKey(scenarioAssetKey(s))));
jest.mock('../../assets/useAllAssets', () => ({
  useAllAssetsNodes: () => ({allAssetKeys: mockAllAssetKeys, loading: false}),
}));

jest.mock('@shared/app/assetHealthEnabled', () => ({
  assetHealthEnabled: jest.fn(() => true),
}));

/** The tests in this file mirror the stories in the storybook. If you've made
 * changes to the AssetNode rendering, consider opening the storybook and updating
 * the `expectedText` for each scenario to match what is rendered. Then these tests
 * should all pass.
 * */
describe('AssetNode', function () {
  afterAll(() => {
    jest.unmock('@shared/app/assetHealthEnabled');
  });

  Scenarios.forEach((scenario: AssetNodeScenario) =>
    it(`renders ${scenario.expectedText.join(',')} when ${scenario.title}`, async () => {
      jest.spyOn(Flags, 'featureEnabled').mockImplementation(() => true);

      const definitionCopy = {
        ...scenario.definition,
        assetKey: scenarioAssetKey(scenario),
      };

      function SetCacheEntry() {
        const key = tokenForAssetKey(definitionCopy.assetKey);

        if (scenario.liveData) {
          const entry = {[key]: scenario.liveData};
          const {staleStatus, staleCauses} = scenario.liveData;
          const staleEntry = {
            [key]: buildAssetNode({
              assetKey: definitionCopy.assetKey,
              staleCauses: staleCauses.map((cause) => buildStaleCause(cause)),
              staleStatus,
            }),
          };
          AssetStaleStatusData.manager._updateCache(staleEntry);
          AssetBaseData.manager._updateCache(entry);
        }

        if (scenario.healthData) {
          const healthEntry = {
            [key]: {
              ...scenario.healthData,
              key: definitionCopy.assetKey,
            },
          };
          AssetHealthData.manager._updateCache(healthEntry);
        }
        return null;
      }

      render(
        <MemoryRouter>
          <MockedProvider>
            <AssetLiveDataProvider>
              <SetCacheEntry />
              <AssetNode
                facets={new Set(AllAssetNodeFacets)}
                definition={definitionCopy}
                selected={false}
              />
            </AssetLiveDataProvider>
          </MockedProvider>
        </MemoryRouter>,
      );

      await waitFor(() => {
        const assetKey = definitionCopy.assetKey;
        // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
        const displayName = assetKey.path[assetKey.path.length - 1]!;
        expect(
          screen.getByText(
            withMiddleTruncation(displayName, {
              maxLength: ASSET_NODE_NAME_MAX_LENGTH,
            }),
          ),
        ).toBeVisible();
        for (const text of scenario.expectedText) {
          expect(screen.getByText(new RegExp(text))).toBeVisible();
        }
      });
    }),
  );

  it('renders live freshness status without subscribing to health when health is disabled', async () => {
    const healthSubscription = jest.spyOn(AssetHealthData, 'useLiveDataSingle');
    const assetKey = buildAssetKey({path: ['freshnessStatusFacet']});
    mockAllAssetKeys.add(tokenForAssetKey(assetKey));
    const definition = buildAssetNode({assetKey});
    const liveData = {
      ...MISSING_LIVE_DATA,
      freshnessStatusInfo: buildFreshnessStatusInfo({
        freshnessStatus: AssetHealthStatus.DEGRADED,
        freshnessStatusMetadata: buildAssetHealthFreshnessMeta({
          lastMaterializedTimestamp: Date.now() / 1000 - 2 * 60 * 60,
        }),
      }),
    };

    render(
      <MemoryRouter>
        <AssetNodeWithLiveData
          facets={new Set([AssetNodeFacet.Freshness])}
          definition={definition}
          liveData={liveData}
          selected={false}
          assetHealthEnabled={false}
        />
      </MemoryRouter>,
    );

    expect(await screen.findByText('Failed')).toBeVisible();
    expect(screen.getByText('2 hours ago')).toBeVisible();
    expect(healthSubscription).not.toHaveBeenCalled();
    healthSubscription.mockRestore();
  });

  it('keeps legacy freshness warnings when health reports freshness as not applicable', async () => {
    const assetKey = buildAssetKey({path: ['legacyFreshnessFacet']});
    const key = tokenForAssetKey(assetKey);
    mockAllAssetKeys.add(key);
    const definition = buildAssetNode({assetKey});
    const liveData = {
      ...MISSING_LIVE_DATA,
      freshnessInfo: {__typename: 'AssetFreshnessInfo' as const, currentMinutesLate: 30},
      freshnessStatusInfo: null,
    };

    function SetHealthCacheEntry() {
      AssetHealthData.manager._updateCache({
        [key]: buildAsset({
          key: assetKey,
          assetHealth: buildAssetHealth({freshnessStatus: AssetHealthStatus.NOT_APPLICABLE}),
        }),
      });
      return null;
    }

    render(
      <MemoryRouter>
        <MockedProvider>
          <AssetLiveDataProvider>
            <SetHealthCacheEntry />
            <AssetNodeWithLiveData
              facets={new Set([AssetNodeFacet.Freshness])}
              definition={definition}
              liveData={liveData}
              selected={false}
              assetHealthEnabled
            />
          </AssetLiveDataProvider>
        </MockedProvider>
      </MemoryRouter>,
    );

    expect(await screen.findByText('30 minutes')).toBeVisible();
    expect(screen.queryByText('None set')).toBeNull();
  });
});

function scenarioAssetKey(scenario: AssetNodeScenario) {
  return buildAssetKey({
    path: scenario.liveData ? [scenario.liveData.stepKey] : JSON.parse(scenario.definition.id),
  });
}
