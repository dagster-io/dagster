import {render, screen} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {MemoryRouter} from 'react-router-dom';

import {
  buildAssetLatestInfo,
  buildFailedToMaterializeEvent,
  buildMaterializationEvent,
  buildObservationEvent,
  buildRun,
} from '../../graphql/builders';
import {AssetMaterializationFailureType, RunStatus} from '../../graphql/types';
import {AssetRecentUpdatesTrend} from '../AssetRecentUpdatesTrend';

jest.mock('../../ui/PezItem', () => ({
  ...jest.requireActual('../../ui/PezItem'),
  PezItem: ({color}: {color: string}) => <div style={{backgroundColor: color}}>pez {color}</div>,
}));

describe('AssetRecentUpdatesTrend', () => {
  it('should render for empty events list', async () => {
    render(<AssetRecentUpdatesTrend events={[]} />);
    const allPez = await screen.findAllByText(/pez/i);
    expect(allPez).toHaveLength(5);
    const allGray = await screen.findAllByText(/var\(--color-background-disabled\)/i);
    expect(allGray).toHaveLength(5);
  });

  it('should render for events list', async () => {
    const events = Array.from({length: 5}, (_, i) => {
      return buildMaterializationEvent({
        runId: `1-${i}`,
        timestamp: `${1000000 + i}`,
      });
    });
    render(<AssetRecentUpdatesTrend events={events} />);
    const allPez = await screen.findAllByText(/pez/i);
    expect(allPez).toHaveLength(5);
    const allGreen = await screen.findAllByText(/var\(--color-accent-green\)/i);
    expect(allGreen).toHaveLength(5);
  });

  it('should render for short events list', async () => {
    const events = Array.from({length: 2}, (_, i) => {
      return buildMaterializationEvent({
        runId: `1-${i}`,
        timestamp: `${1000000 + i}`,
      });
    });
    render(<AssetRecentUpdatesTrend events={events} />);
    const allPez = await screen.findAllByText(/pez/i);
    expect(allPez).toHaveLength(5);
    expect(allPez[0]).toHaveTextContent('pez var(--color-background-disabled)');
    expect(allPez[1]).toHaveTextContent('pez var(--color-background-disabled)');
    expect(allPez[2]).toHaveTextContent('pez var(--color-background-disabled)');
    expect(allPez[3]).toHaveTextContent('pez var(--color-accent-green)');
    expect(allPez[4]).toHaveTextContent('pez var(--color-accent-green)');
  });

  it('should handle cases where more than 5 events are provided', async () => {
    const events = Array.from({length: 10}, (_, i) => {
      return buildMaterializationEvent({
        runId: `1-${i}`,
        timestamp: `${1000000 + i}`,
      });
    });
    render(<AssetRecentUpdatesTrend events={events} />);
    const allPez = await screen.findAllByText(/pez/i);
    expect(allPez).toHaveLength(5);
    const allGreen = await screen.findAllByText(/var\(--color-accent-green\)/i);
    expect(allGreen).toHaveLength(5);
  });

  it('should handle latest info', async () => {
    const events = Array.from({length: 5}, (_, i) => {
      return buildMaterializationEvent({
        runId: `1-${i}`,
        timestamp: `${1000000 + i}`,
      });
    });
    const latestInfo = buildAssetLatestInfo({
      latestRun: buildRun({
        id: '1',
        status: RunStatus.SUCCESS,
        startTime: 1000000,
      }),
    });
    render(<AssetRecentUpdatesTrend latestInfo={latestInfo} events={events} />);
    const allPez = await screen.findAllByText(/pez/i);
    expect(allPez).toHaveLength(5);
    expect(allPez[0]).toHaveTextContent('pez var(--color-accent-green)');
    expect(allPez[1]).toHaveTextContent('pez var(--color-accent-green)');
    expect(allPez[2]).toHaveTextContent('pez var(--color-accent-green)');
    expect(allPez[3]).toHaveTextContent('pez var(--color-accent-green)');
    expect(allPez[4]).toHaveTextContent('pez var(--color-accent-blue)');
  });

  it('should handle failed to materialize event', async () => {
    const events = Array.from({length: 5}, (_, i) => {
      return buildFailedToMaterializeEvent({
        runId: `1-${i}`,
        timestamp: `${1000000 + i}`,
      });
    });
    render(<AssetRecentUpdatesTrend events={events} />);
    const allPez = await screen.findAllByText(/pez/i);
    expect(allPez).toHaveLength(5);
    const allRed = await screen.findAllByText(/var\(--color-accent-red\)/i);
    expect(allRed).toHaveLength(5);
  });

  it('should show skipped materializations as gray, not red', async () => {
    const events = [
      buildFailedToMaterializeEvent({
        runId: '1-0',
        timestamp: '1000000',
        materializationFailureType: AssetMaterializationFailureType.SKIPPED,
      }),
      buildFailedToMaterializeEvent({
        runId: '1-1',
        timestamp: '1000001',
        materializationFailureType: AssetMaterializationFailureType.FAILED,
      }),
      buildMaterializationEvent({runId: '1-2', timestamp: '1000002'}),
    ];
    render(<AssetRecentUpdatesTrend events={events} />);
    const allPez = await screen.findAllByText(/pez/i);
    expect(allPez).toHaveLength(5);
    // Rendered oldest to newest, padded with empty slots at the start.
    expect(allPez[2]).toHaveTextContent('pez var(--color-accent-green)');
    expect(allPez[3]).toHaveTextContent('pez var(--color-accent-red)');
    expect(allPez[4]).toHaveTextContent('pez var(--color-accent-gray)');
  });

  it('should label skipped and failed materializations correctly on hover', async () => {
    const user = userEvent.setup();
    const events = [
      buildFailedToMaterializeEvent({
        runId: 'skipped-run',
        timestamp: '1000001',
        materializationFailureType: AssetMaterializationFailureType.SKIPPED,
      }),
      buildFailedToMaterializeEvent({
        runId: 'failed-run',
        timestamp: '1000000',
        materializationFailureType: AssetMaterializationFailureType.FAILED,
      }),
    ];
    render(
      <MemoryRouter>
        <AssetRecentUpdatesTrend events={events} />
      </MemoryRouter>,
    );

    await user.hover(screen.getByText('pez var(--color-accent-gray)'));
    const skippedLink = (await screen.findByText('Skipped')).closest('a');
    expect(skippedLink).toHaveAttribute('href', '/runs/skipped-run');
    expect(screen.queryByText('Failed')).not.toBeInTheDocument();

    await user.unhover(screen.getByText('pez var(--color-accent-gray)'));
    await user.hover(screen.getByText('pez var(--color-accent-red)'));
    const failedLink = (await screen.findByText('Failed')).closest('a');
    expect(failedLink).toHaveAttribute('href', '/runs/failed-run');
  });

  it('should handle observation event', async () => {
    const events = Array.from({length: 5}, (_, i) => {
      return buildObservationEvent({
        runId: `1-${i}`,
        timestamp: `${1000000 + i}`,
      });
    });
    render(<AssetRecentUpdatesTrend events={events} />);
    const allPez = await screen.findAllByText(/pez/i);
    expect(allPez).toHaveLength(5);
    const allGreen = await screen.findAllByText(/var\(--color-accent-green\)/i);
    expect(allGreen).toHaveLength(5);
  });
});
