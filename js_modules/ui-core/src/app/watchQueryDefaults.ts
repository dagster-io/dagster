import {DefaultOptions} from '../apollo-client';

export const WATCH_QUERY_DEFAULTS: DefaultOptions['watchQuery'] = {
  fetchPolicy: 'cache-and-network',
  // Pause `pollInterval` / `startPolling` queries in background tabs. Refreshes driven by
  // `useRefreshAtInterval` already pause on their own.
  skipPollAttempt: () => document.visibilityState === 'hidden',
};
