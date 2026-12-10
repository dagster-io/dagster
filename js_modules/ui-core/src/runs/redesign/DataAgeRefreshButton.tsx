import {Button, Icon, Tooltip} from '@dagster-io/ui-components';
import {useEffect, useState} from 'react';

import styles from './css/DataAgeRefreshButton.module.css';
import {NetworkStatus} from '../../apollo-client';
import {QueryRefreshState, handleRefreshError} from '../../app/QueryRefresh';
import {formatCompactElapsedTime} from '../../app/time/formatCompactElapsedTime';

type DataAgeRefreshButtonProps = {
  refreshState: QueryRefreshState;
  hasError: boolean;
};

const getLabel = (isLoading: boolean, ageMs: number | null) => {
  if (isLoading) {
    return 'Refreshing data…';
  }
  if (ageMs === null) {
    return 'Refresh';
  }
  return `Data ${formatCompactElapsedTime(ageMs, 'narrow')} old`;
};

export const DataAgeRefreshButton = ({refreshState, hasError}: DataAgeRefreshButtonProps) => {
  const isLoading = refreshState.networkStatus < NetworkStatus.ready;
  const [wasLoading, setWasLoading] = useState(isLoading);
  const [loadedAtMs, setLoadedAtMs] = useState<number | null>(null);
  const [nowMs, setNowMs] = useState(Date.now);

  // Records each successful load's finish time during render so the old age never flashes.
  // Loads that finished before mount don't count, so mount this with its query.
  // A cache-and-network query also needs `nextFetchPolicy: 'cache-first'`; otherwise a cache update
  // during a load ends it early.
  if (isLoading !== wasLoading) {
    setWasLoading(isLoading);
    if (!isLoading) {
      const finishedAtMs = Date.now();
      setLoadedAtMs(hasError ? null : finishedAtMs);
      setNowMs(finishedAtMs);
    }
  }

  useEffect(() => {
    if (loadedAtMs === null || isLoading) {
      return;
    }
    const intervalId = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(intervalId);
  }, [loadedAtMs, isLoading]);

  const refresh = () => {
    // Skip clicks during a load so they don't restart the auto-refresh timer.
    if (!isLoading) {
      refreshState.refetch().catch(handleRefreshError);
    }
  };

  // An error can arrive without a load, so check it here as well as when a load finishes.
  const ageMs = hasError || loadedAtMs === null ? null : nowMs - loadedAtMs;
  const label = getLabel(isLoading, ageMs);

  return (
    <Tooltip content="Refresh now" position="bottom-end">
      <Button
        icon={<Icon name="refresh" />}
        aria-label={label}
        className={styles.button}
        onClick={refresh}
      >
        {label}
      </Button>
    </Tooltip>
  );
};
