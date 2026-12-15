import {render, screen} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';

import {buildAssetKey, buildExternalRunLaunchedEvent} from '../../graphql/builders';
import {DagsterEventType} from '../../graphql/types';
import {LogsRowStructuredContent} from '../LogsRowStructuredContent';
import {EMPTY_RUN_METADATA} from '../RunMetadataProvider';

describe('LogsRowStructuredContent for an external run launch', () => {
  it('links every asset the external run covers, at its current state', () => {
    render(
      <MemoryRouter>
        <LogsRowStructuredContent
          node={buildExternalRunLaunchedEvent({
            message: 'Launched external run abc-123 via prefect.',
            eventType: DagsterEventType.EXTERNAL_RUN_LAUNCHED,
            timestamp: '1000',
            metadataEntries: [],
            assetKeys: [buildAssetKey({path: ['orders']}), buildAssetKey({path: ['customers']})],
          })}
          metadata={EMPTY_RUN_METADATA}
        />
      </MemoryRouter>,
    );

    expect(screen.getByText('orders')).toBeVisible();
    expect(screen.getByText('customers')).toBeVisible();
    const assetLinks = screen.getAllByRole('link', {name: 'View Asset'});
    expect(assetLinks.map((link) => link.getAttribute('href'))).toEqual([
      '/assets/orders',
      '/assets/customers',
    ]);
  });

  it('renders no asset table for a launch that covers no assets', () => {
    render(
      <MemoryRouter>
        <LogsRowStructuredContent
          node={buildExternalRunLaunchedEvent({
            message: 'Launched external run abc-123 via prefect.',
            eventType: DagsterEventType.EXTERNAL_RUN_LAUNCHED,
            timestamp: '1000',
            metadataEntries: [],
            assetKeys: [],
          })}
          metadata={EMPTY_RUN_METADATA}
        />
      </MemoryRouter>,
    );

    expect(screen.getByText('Launched external run abc-123 via prefect.')).toBeVisible();
    expect(screen.queryByRole('table')).toBeNull();
  });
});
