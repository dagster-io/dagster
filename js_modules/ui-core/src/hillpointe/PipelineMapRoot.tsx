import {Box, NonIdealState, Spinner, Tag} from '@dagster-io/ui-components';
import clsx from 'clsx';
import {useLayoutEffect, useMemo, useRef, useState} from 'react';
import {Link} from 'react-router-dom';

import pageStyles from './css/HillpointeRoot.module.css';
import styles from './css/PipelineMap.module.css';
import {useTrackPageView} from '../app/analytics';
import {useAssetsLiveData} from '../asset-data/AssetLiveDataProvider';
import {
  LiveDataForNode,
  buildGraphData,
  isHiddenAssetGroupJob,
  toGraphId,
  tokenForAssetKey,
} from '../asset-graph/Utils';
import {assetDetailsPathForKey} from '../assets/assetDetailsPathForKey';
import {useAllAssetsNodes} from '../assets/useAllAssets';
import {useDocumentTitle} from '../hooks/useDocumentTitle';

type State = 'running' | 'queued' | 'failed' | 'done' | 'idle';

const stateOf = (live: LiveDataForNode | undefined, dayStart: number): State => {
  if (!live) {
    return 'idle';
  }
  if (live.inProgressRunIds.length) {
    return 'running';
  }
  if (live.unstartedRunIds.length) {
    return 'queued';
  }
  if (live.runWhichFailedToMaterialize) {
    return 'failed';
  }
  return Number(live.lastMaterialization?.timestamp ?? 0) >= dayStart ? 'done' : 'idle';
};

type Edge = {from: string; to: string; d: string};

/**
 * The asset graph as a wall map: one card per job, a chip per table, and a line
 * wherever one job's tables feed another's. Chips light up as tables refresh.
 */
const PipelineMapRoot = () => {
  useTrackPageView();
  useDocumentTitle('Pipeline map');

  const {assets: entries, loading} = useAllAssetsNodes();
  const assets = useMemo(() => entries.map((entry) => entry.definition), [entries]);
  const assetKeys = useMemo(() => assets.map((a) => a.assetKey), [assets]);
  const {liveDataByNode} = useAssetsLiveData(assetKeys);

  // Group tables by the job that builds them; a table in no job falls back to its asset group.
  const {groups, links, levels} = useMemo(() => {
    const graph = buildGraphData(assets);
    const groupOf = new Map<string, string>();
    const members = new Map<string, typeof assets>();
    assets.forEach((asset) => {
      const name = asset.jobNames.find((job) => !isHiddenAssetGroupJob(job)) ?? asset.groupName;
      groupOf.set(toGraphId(asset.assetKey), name);
      members.set(name, [...(members.get(name) ?? []), asset]);
    });

    const links = new Set<string>();
    const parents = new Map<string, Set<string>>();
    Object.entries(graph.upstream).forEach(([id, ups]) => {
      const to = groupOf.get(id);
      Object.keys(ups).forEach((upId) => {
        const from = groupOf.get(upId);
        if (from && to && from !== to) {
          links.add(`${from}\n${to}`);
          parents.set(to, (parents.get(to) ?? new Set()).add(from));
        }
      });
    });

    // Column of a job: one past its deepest upstream job. `seen` guards against cycles.
    const depth = new Map<string, number>();
    const depthOf = (name: string, seen: Set<string>): number => {
      const known = depth.get(name);
      if (known !== undefined) {
        return known;
      }
      let d = 0;
      parents.get(name)?.forEach((parent) => {
        if (!seen.has(parent)) {
          d = Math.max(d, 1 + depthOf(parent, new Set(seen).add(name)));
        }
      });
      depth.set(name, d);
      return d;
    };

    const levels: string[][] = [];
    [...members.keys()].sort().forEach((name) => {
      const d = depthOf(name, new Set());
      (levels[d] = levels[d] ?? []).push(name);
    });
    return {groups: members, links: [...links].map((l) => l.split('\n')), levels};
  }, [assets]);

  const dayStart = new Date().setHours(0, 0, 0, 0);
  const states = new Map<string, State>();
  assets.forEach((a) =>
    states.set(
      toGraphId(a.assetKey),
      stateOf(liveDataByNode[tokenForAssetKey(a.assetKey)], dayStart),
    ),
  );
  const groupRunning = (name: string) =>
    (groups.get(name) ?? []).some((a) => states.get(toGraphId(a.assetKey)) === 'running');

  // Lines are drawn from the measured position of each card.
  const mapRef = useRef<HTMLDivElement>(null);
  const [edges, setEdges] = useState<Edge[]>([]);
  useLayoutEffect(() => {
    const map = mapRef.current;
    if (!map) {
      return;
    }
    const measure = () => {
      const origin = map.getBoundingClientRect();
      const box = (name: string) =>
        map.querySelector(`[data-group="${CSS.escape(name)}"]`)?.getBoundingClientRect();
      const next: Edge[] = [];
      links.forEach(([from, to]) => {
        const a = from && box(from);
        const b = to && box(to);
        if (!a || !b || !from || !to) {
          return;
        }
        const x1 = a.right - origin.left;
        const y1 = a.top + a.height / 2 - origin.top;
        const x2 = b.left - origin.left;
        const y2 = b.top + b.height / 2 - origin.top;
        const mid = (x1 + x2) / 2;
        next.push({from, to, d: `M${x1},${y1} C${mid},${y1} ${mid},${y2} ${x2},${y2}`});
      });
      setEdges(next);
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(map);
    return () => observer.disconnect();
  }, [links, levels]);

  if (loading && !assets.length) {
    return (
      <Box flex={{justifyContent: 'center'}} padding={48}>
        <Spinner purpose="page" />
      </Box>
    );
  }
  if (!assets.length) {
    return (
      <Box padding={48}>
        <NonIdealState icon="lineage" title="No tables to map" />
      </Box>
    );
  }

  const count = (state: State) => [...states.values()].filter((s) => s === state).length;
  const connected = levels.length > 1;

  return (
    <div className={pageStyles.page}>
      <Box flex={{justifyContent: 'space-between', alignItems: 'center', wrap: 'wrap', gap: 12}}>
        <div className={pageStyles.cardTitle}>
          Pipeline map
          <span className={pageStyles.cardSub}>
            {count('done')} of {assets.length} tables refreshed today
          </span>
        </div>
        <Box flex={{gap: 8, wrap: 'wrap'}}>
          {count('running') ? (
            <Tag intent="primary" icon="run">
              {count('running')} refreshing now
            </Tag>
          ) : null}
          {count('failed') ? (
            <Tag intent="danger" icon="error">
              {count('failed')} failed
            </Tag>
          ) : null}
        </Box>
      </Box>

      <div className={styles.map} ref={mapRef}>
        <svg className={styles.edges}>
          {edges.map((edge) => {
            const flowing = groupRunning(edge.to) && styles.flowing;
            return (
              <g key={`${edge.from}-${edge.to}`}>
                <path d={edge.d} className={clsx(flowing)} />
                {/* A block that travels the line, from the job that feeds to the job that is fed. */}
                <path
                  d={edge.d}
                  pathLength={100}
                  className={clsx(styles.block, styles.halo, flowing)}
                />
                <path d={edge.d} pathLength={100} className={clsx(styles.block, flowing)} />
              </g>
            );
          })}
        </svg>
        <div
          className={connected ? styles.columns : styles.grid}
          style={connected ? {gridTemplateColumns: `repeat(${levels.length}, 1fr)`} : undefined}
        >
          {levels.map((names, level) => (
            <div key={level} className={connected ? styles.column : styles.flat}>
              {names.map((name) => {
                const members = groups.get(name) ?? [];
                const done = members.filter(
                  (a) => states.get(toGraphId(a.assetKey)) === 'done',
                ).length;
                return (
                  <div
                    key={name}
                    data-group={name}
                    className={clsx(pageStyles.card, groupRunning(name) && styles.active)}
                  >
                    <div className={pageStyles.cardHeader}>
                      <span className={pageStyles.cardTitle}>{name}</span>
                      <span className={pageStyles.muted}>
                        {done} of {members.length}
                      </span>
                    </div>
                    <div className={styles.chips}>
                      {[...members]
                        .sort((a, b) => toGraphId(a.assetKey).localeCompare(toGraphId(b.assetKey)))
                        .map((asset) => (
                          <Link
                            key={toGraphId(asset.assetKey)}
                            to={assetDetailsPathForKey(asset.assetKey)}
                            className={clsx(
                              styles.chip,
                              styles[states.get(toGraphId(asset.assetKey)) ?? 'idle'],
                            )}
                          >
                            {asset.assetKey.path[asset.assetKey.path.length - 1]}
                          </Link>
                        ))}
                    </div>
                  </div>
                );
              })}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

// eslint-disable-next-line import/no-default-export
export default PipelineMapRoot;
