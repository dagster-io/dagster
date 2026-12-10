import {Box} from '@dagster-io/ui-components';
import {useIsRunsRedesignEnabled} from '@shared/app/useIsRunsRedesignEnabled';
import {RunsRedesignInvite, RunsRedesignWelcome} from '@shared/runs/RunsRedesignInvite';

import RunsFeedRoot from './RunsFeedRoot';
import {useQueryPersistedRunsFeedView} from './RunsFeedUtils';
import {useDeclareMobileRouteStatus} from '../app/layout/mobileRouteStatus';
import {RunsFeedView} from '../graphql/types';
import {lazy} from '../util/lazy';

const RunsPage = lazy(() => import('./redesign/RunsPage'));

export const RunsRoot = () => {
  const isRedesignEnabled = useIsRunsRedesignEnabled();
  const [view] = useQueryPersistedRunsFeedView();

  // The redesign lists only runs for now, so the backfills view stays on the legacy page.
  const isBackfillsView = view === RunsFeedView.BACKFILLS;
  const showRedesign = isRedesignEnabled && !isBackfillsView;

  // Only the redesign works on mobile; the legacy table keeps the desktop fallback.
  useDeclareMobileRouteStatus(showRedesign ? 'supported' : 'unsupported');

  if (showRedesign) {
    return (
      <>
        <RunsRedesignWelcome />
        <RunsPage />
      </>
    );
  }

  // Keep one wrapper for every legacy view so switching tabs doesn't remount the feed. Only offer
  // the redesign where turning it on would change the page.
  return (
    <Box flex={{direction: 'column'}} style={{height: '100%'}}>
      {isRedesignEnabled || isBackfillsView ? null : <RunsRedesignInvite />}
      <div style={{flex: 1, minHeight: 0}}>
        <RunsFeedRoot />
      </div>
    </Box>
  );
};
