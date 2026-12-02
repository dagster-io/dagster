import {useContext, useEffect, useMemo} from 'react';

import {isHiddenAssetGroupJob} from '../../asset-graph/Utils';
import {useStateWithStorage} from '../../hooks/useStateWithStorage';
import {WorkspaceContext} from '../../workspace/WorkspaceContext/WorkspaceContext';

export type JobStateForNav = 'unknown' | 'has-jobs' | 'no-jobs';

export const DEFAULT_JOB_STATE_STORAGE_KEY = 'dagster.job-state-for-nav';

const validateStoredJobState = (json: any): JobStateForNav | undefined =>
  json === 'has-jobs' || json === 'no-jobs' ? json : undefined;

/**
 * Determine whether the viewer has any jobs in any of their code locations. We use
 * this information to determine whether to show the "Jobs" item in the top navigation
 * at all. If there are no jobs, we won't show it.
 *
 * - Returns `has-jobs` as soon as any loaded location has a job, without waiting for the rest.
 * - Returns `no-jobs` only once every location has loaded without an error.
 * - The last known answer is stored under `storageKey` and used until there's a new one, so
 *   deployments sharing a key (e.g. an org's branch deployments) don't wait on a cold cache.
 */
export const useJobStateForNav = (storageKey = DEFAULT_JOB_STATE_STORAGE_KEY): JobStateForNav => {
  const {allRepos, data, locationStatuses, loadingNonAssets} = useContext(WorkspaceContext);
  const [stored, setStored] = useStateWithStorage(storageKey, validateStoredJobState);

  const current = useMemo((): JobStateForNav => {
    const hasJobs = allRepos.some(({repository}) =>
      repository.pipelines.some((job) => !isHiddenAssetGroupJob(job.name)),
    );
    if (hasJobs) {
      return 'has-jobs';
    }
    // Use `locationStatuses` because `data` omits locations that came back null.
    const locationNames = Object.keys(locationStatuses);
    const areAllLoaded =
      !loadingNonAssets &&
      locationNames.length > 0 &&
      locationNames.every((name) => {
        const entry = data[name];
        return (
          entry?.__typename === 'WorkspaceLocationEntry' &&
          entry.locationOrLoadError?.__typename === 'RepositoryLocation'
        );
      });
    return areAllLoaded ? 'no-jobs' : 'unknown';
  }, [allRepos, data, locationStatuses, loadingNonAssets]);

  useEffect(() => {
    if (current !== 'unknown' && current !== stored) {
      try {
        setStored(current);
      } catch {
        // Storage may be full or unavailable, and the stored value is only a hint.
      }
    }
  }, [current, stored, setStored]);

  if (current === 'unknown' && stored) {
    return stored;
  }
  return current;
};
