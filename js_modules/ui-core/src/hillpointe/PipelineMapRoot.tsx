import {Box, NonIdealState, Spinner, Tag} from '@dagster-io/ui-components';
import clsx from 'clsx';
import {CSSProperties, useLayoutEffect, useMemo, useRef, useState} from 'react';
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

// A column taller than this many tables is split into side-by-side columns.
const MAX_ROWS = 12;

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

const ago = (timestamp: number) => {
  const minutes = Math.max(1, Math.round((Date.now() - timestamp) / 60000));
  if (minutes < 60) {
    return `${minutes} min ago`;
  }
  const hours = Math.round(minutes / 60);
  return hours < 24 ? `${hours} hr ago` : `${Math.round(hours / 24)} days ago`;
};

const describe = (state: State, live: LiveDataForNode | undefined) => {
  if (state === 'running') {
    return 'refreshing';
  }
  if (state === 'queued') {
    return 'queued';
  }
  if (state === 'failed') {
    return 'failed';
  }
  const last = Number(live?.lastMaterialization?.timestamp ?? 0);
  return last ? ago(last) : 'never refreshed';
};

type Edge = {from: string; to: string; d: string};

/**
 * The asset graph as a wall map: a small card per table, laid out left to right
 * in the order tables feed each other. Cards light up as tables refresh, and a
 * streak travels each line from the table that feeds to the table that is fed.
 */
const PipelineMapRoot = () => {
  useTrackPageView();
  useDocumentTitle('Pipeline map');

  const {assets: entries, loading} = useAllAssetsNodes();
  const assets = useMemo(() => entries.map((entry) => entry.definition), [entries]);
  const assetKeys = useMemo(() => assets.map((a) => a.assetKey), [assets]);
  const {liveDataByNode} = useAssetsLiveData(assetKeys);

  const {levels, links} = useMemo(() => {
    const graph = buildGraphData(assets);
    const parents = (id: string) => Object.keys(graph.upstream[id] ?? {});

    // Column of a table: one past its deepest upstream table. `seen` guards against cycles.
    const depth = new Map<string, number>();
    const depthOf = (id: string, seen: Set<string>): number => {
      const known = depth.get(id);
      if (known !== undefined) {
        return known;
      }
      let d = 0;
      parents(id).forEach((parent) => {
        if (graph.nodes[parent] && !seen.has(parent)) {
          d = Math.max(d, 1 + depthOf(parent, new Set(seen).add(id)));
        }
      });
      depth.set(id, d);
      return d;
    };

    // Within a column, keep each job's tables together.
    const nodes = assets
      .map((asset) => ({
        id: toGraphId(asset.assetKey),
        asset,
        name: asset.assetKey.path[asset.assetKey.path.length - 1] ?? '',
        job: asset.jobNames.find((job) => !isHiddenAssetGroupJob(job)) ?? asset.groupName,
      }))
      .sort((a, b) => a.job.localeCompare(b.job) || a.name.localeCompare(b.name));

    const levels: (typeof nodes)[] = [];
    nodes.forEach((node) => {
      const d = depthOf(node.id, new Set());
      (levels[d] = levels[d] ?? []).push(node);
    });

    const links: [string, string][] = [];
    nodes.forEach((node) =>
      parents(node.id).forEach((parent) => {
        if (graph.nodes[parent]) {
          links.push([parent, node.id]);
        }
      }),
    );
    return {levels, links};
  }, [assets]);

  const dayStart = new Date().setHours(0, 0, 0, 0);
  const liveOf = (id: string) => liveDataByNode[tokenForAssetKey({path: JSON.parse(id)})];
  const states = new Map<string, State>();
  levels.flat().forEach((node) => states.set(node.id, stateOf(liveOf(node.id), dayStart)));

  // Lines are drawn from the measured position of each card.
  const canvasRef = useRef<HTMLDivElement>(null);
  const [edges, setEdges] = useState<Edge[]>([]);
  useLayoutEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) {
      return;
    }
    const measure = () => {
      const origin = canvas.getBoundingClientRect();
      const boxes = new Map<string, DOMRect>();
      canvas
        .querySelectorAll<HTMLElement>('[data-node]')
        .forEach((el) => boxes.set(el.dataset.node ?? '', el.getBoundingClientRect()));
      const next: Edge[] = [];
      links.forEach(([from, to]) => {
        const a = boxes.get(from);
        const b = boxes.get(to);
        if (!a || !b) {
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
    observer.observe(canvas);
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

      <div className={clsx(pageStyles.card, styles.map)}>
        <div className={styles.canvas} ref={canvasRef}>
          <svg className={styles.edges}>
            {edges.map((edge) => {
              const flowing = states.get(edge.to) === 'running' && styles.flowing;
              return (
                <g key={`${edge.from}-${edge.to}`}>
                  <path d={edge.d} className={clsx(flowing)} />
                  {/* A streak that travels the line, with a faint wider copy under it as a glow. */}
                  <path
                    d={edge.d}
                    pathLength={100}
                    className={clsx(styles.streak, styles.halo, flowing)}
                  />
                  <path d={edge.d} pathLength={100} className={clsx(styles.streak, flowing)} />
                </g>
              );
            })}
          </svg>
          <div className={connected ? styles.columns : styles.flat}>
            {levels.map((nodes, level) => (
              <div
                key={level}
                className={connected ? styles.column : styles.flatGrid}
                style={
                  {
                    '--rows': Math.ceil(nodes.length / Math.ceil(nodes.length / MAX_ROWS)),
                  } as CSSProperties
                }
              >
                {nodes.map((node) => {
                  const state = states.get(node.id) ?? 'idle';
                  return (
                    <Link
                      key={node.id}
                      data-node={node.id}
                      to={assetDetailsPathForKey(node.asset.assetKey)}
                      className={clsx(styles.node, styles[state])}
                    >
                      <span className={styles.name}>
                        <i className={styles.dot} />
                        <span>{node.name}</span>
                      </span>
                      <span className={styles.sub}>
                        {node.job} · {describe(state, liveOf(node.id))}
                      </span>
                    </Link>
                  );
                })}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};

// eslint-disable-next-line import/no-default-export
export default PipelineMapRoot;
