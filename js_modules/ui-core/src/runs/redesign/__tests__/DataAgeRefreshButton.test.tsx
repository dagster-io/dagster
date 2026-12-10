import {render, screen} from '@testing-library/react';

import {NetworkStatus} from '../../../apollo-client';
import {DataAgeRefreshButton} from '../DataAgeRefreshButton';

const buildRefreshState = (networkStatus: NetworkStatus) => ({
  networkStatus,
  nextFireMs: null,
  nextFireDelay: 0,
  refetch: jest.fn(),
});

describe('DataAgeRefreshButton', () => {
  it('reads Refresh for an error that arrives without a load', async () => {
    const {rerender} = render(
      <DataAgeRefreshButton
        refreshState={buildRefreshState(NetworkStatus.loading)}
        hasError={false}
      />,
    );
    rerender(
      <DataAgeRefreshButton
        refreshState={buildRefreshState(NetworkStatus.ready)}
        hasError={false}
      />,
    );
    expect(await screen.findByRole('button', {name: 'Data 0s old'})).toBeVisible();

    rerender(
      <DataAgeRefreshButton refreshState={buildRefreshState(NetworkStatus.error)} hasError />,
    );
    expect(await screen.findByRole('button', {name: 'Refresh'})).toBeVisible();
  });
});
