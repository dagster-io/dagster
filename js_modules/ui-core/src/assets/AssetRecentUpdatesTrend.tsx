import {Box, Colors, Icon, Popover, Text} from '@dagster-io/ui-components';
import React, {ReactNode, useMemo} from 'react';
import {Link} from 'react-router-dom';

import {Timestamp} from '../app/time/Timestamp';
import {AssetMaterializationFailureType, RunStatus} from '../graphql/types';
import {PezItem, calculatePezOpacity} from '../ui/PezItem';

interface Props {
  latestInfo?: EventForPopover;
  events: EventForPopover[];
}

export const AssetRecentUpdatesTrend = React.memo(({latestInfo, events}: Props) => {
  const items = latestInfo ? [latestInfo, ...events.slice(0, 4)] : events.slice(0, 5);
  const emptyItems = new Array(Math.max(5 - items.length, 0)).fill(null);
  const allItems = [...items, ...emptyItems].reverse();

  const states = allItems.map((event, index) => {
    const opacity = calculatePezOpacity(index, 5);

    const keyId = () => {
      switch (event?.__typename) {
        case 'AssetLatestInfo':
          return event.latestRun?.id ?? index;
        case 'FailedToMaterializeEvent':
        case 'ObservationEvent':
        case 'MaterializationEvent':
          return event.runId;
        default:
          return index;
      }
    };

    const key = `${event?.__typename}-${keyId()}`;

    if (!event) {
      return <PezItem key={key} opacity={opacity} color={Colors.backgroundDisabled()} />;
    }

    const color = () => {
      switch (event.__typename) {
        case 'AssetLatestInfo':
          return Colors.accentBlue();
        case 'FailedToMaterializeEvent':
          return isSkipped(event) ? Colors.accentGray() : Colors.accentRed();
        default:
          return Colors.accentGreen();
      }
    };

    return (
      <EventPopover key={key} event={event}>
        <PezItem opacity={opacity} color={color()} />
      </EventPopover>
    );
  });

  return <Box flex={{direction: 'row', alignItems: 'center', gap: 2}}>{states}</Box>;
});

type EventForPopover =
  | {
      __typename: 'AssetLatestInfo';
      latestRun: null | {
        id: string;
        status: RunStatus;
        startTime: number | null;
      };
    }
  | {
      __typename: 'FailedToMaterializeEvent';
      runId: string;
      timestamp: string;
      materializationFailureType?: AssetMaterializationFailureType;
    }
  | {__typename: 'ObservationEvent'; runId: string; timestamp: string}
  | {__typename: 'MaterializationEvent'; runId: string; timestamp: string};

// A skipped event means the run chose not to produce the asset (e.g. an optional output
// that wasn't yielded), so it shouldn't be shown as a failure.
const isSkipped = (event: {materializationFailureType?: AssetMaterializationFailureType}) =>
  event.materializationFailureType === AssetMaterializationFailureType.SKIPPED;

export const EventPopover = React.memo(
  ({event, children}: {event?: EventForPopover; children: ReactNode}) => {
    const {content, icon, runId, timestamp} = useMemo(() => {
      switch (event?.__typename) {
        case 'AssetLatestInfo': {
          const {latestRun} = event;
          if (!latestRun) {
            return {content: null, icon: null};
          }
          if (latestRun.status === 'STARTED') {
            return {
              content: <Text size={14}>In progress</Text>,
              icon: <Icon name="run_started" color={Colors.accentBlue()} />,
              runId: latestRun.id,
              timestamp: Number(latestRun.startTime) * 1000,
            };
          }
          return {
            content: <Text size={14}>Queued</Text>,
            icon: <Icon name="run_queued" color={Colors.accentBlue()} />,
            runId: latestRun.id,
            timestamp: null,
          };
        }
        case 'FailedToMaterializeEvent':
          if (isSkipped(event)) {
            return {
              content: <Text size={14}>Skipped</Text>,
              icon: <Icon name="status" color={Colors.accentGray()} />,
              runId: event.runId,
              timestamp: event.timestamp,
            };
          }
          return {
            content: <Text size={14}>Failed</Text>,
            icon: <Icon name="run_failed" color={Colors.accentRed()} />,
            runId: event.runId,
            timestamp: event.timestamp,
          };
        case 'ObservationEvent':
          return {
            content: <Text size={14}>Observed</Text>,
            icon: <Icon name="run_success" color={Colors.accentGreen()} />,
            runId: event.runId,
            timestamp: event.timestamp,
          };
        case 'MaterializationEvent':
          return {
            content: <Text size={14}>Materialized</Text>,
            icon: <Icon name="run_success" color={Colors.accentGreen()} />,
            runId: event.runId,
            timestamp: event.timestamp,
          };
        default:
          return {content: null, icon: null};
      }
    }, [event]);

    if (!event) {
      return children;
    }

    return (
      <Popover
        interactionKind="hover"
        placement="top"
        content={
          <Box border="all">
            {timestamp ? (
              <Box padding={{vertical: 8, horizontal: 12}} border="bottom">
                <Timestamp timestamp={{ms: Number(timestamp)}} />
              </Box>
            ) : null}
            <Box padding={{vertical: 8, horizontal: 12}}>
              <Link to={`/runs/${runId}`}>
                <Box flex={{direction: 'row', alignItems: 'center', gap: 4}}>
                  {icon}
                  {content}
                </Box>
              </Link>
            </Box>
          </Box>
        }
      >
        {children}
      </Popover>
    );
  },
);
