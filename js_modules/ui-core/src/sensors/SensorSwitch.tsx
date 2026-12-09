import {
  Box,
  Button,
  Checkbox,
  Colors,
  Dialog,
  DialogBody,
  DialogFooter,
  Icon,
  Spinner,
  Tooltip,
} from '@dagster-io/ui-components';
import * as React from 'react';
import {useMemo} from 'react';

import {SET_CURSOR_MUTATION} from './EditCursorDialog';
import {SENSOR_CURSOR_QUERY} from './SensorCursorQuery';
import {
  START_SENSOR_MUTATION,
  STOP_SENSOR_MUTATION,
  displaySensorMutationErrors,
} from './SensorMutations';
import {SENSOR_STATE_QUERY} from './SensorStateQuery';
import {useApolloClient, useMutation, useQuery} from '../apollo-client';
import {
  SetSensorCursorMutation,
  SetSensorCursorMutationVariables,
} from './types/EditCursorDialog.types';
import {SensorCursorQuery, SensorCursorQueryVariables} from './types/SensorCursorQuery.types';
import {
  StartSensorMutation,
  StartSensorMutationVariables,
  StopRunningSensorMutation,
  StopRunningSensorMutationVariables,
} from './types/SensorMutations.types';
import {SensorStateQuery, SensorStateQueryVariables} from './types/SensorStateQuery.types';
import {SensorSwitchFragment} from './types/SensorSwitchFragment.types';
import {showCustomAlert} from '../app/CustomAlertProvider';
import {DEFAULT_DISABLED_REASON, usePermissionsForLocation} from '../app/Permissions';
import {showMutationErrorToast} from '../app/showMutationErrorToast';
import {InstigationStatus, SensorType} from '../graphql/types';
import {TimeFromNow} from '../ui/TimeFromNow';
import {repoAddressToSelector} from '../workspace/repoAddressToSelector';
import {RepoAddress} from '../workspace/types';

const WARN_RUN_STATUS_SENSOR_LAG_SECONDS = 24 * 60 * 60; // 24 hours
const CURSOR_READ_FAILED = 'Could not start sensor because its cursor could not be read.';

interface Props {
  repoAddress: RepoAddress;
  sensor: SensorSwitchFragment;
  size?: 'small' | 'large';
}

// Keyed so that a pending cursor check or open warning never carries over to another sensor.
export const SensorSwitch = (props: Props) => (
  <SensorSwitchInner key={props.sensor.id} {...props} />
);

const SensorSwitchInner = (props: Props) => {
  const {repoAddress, sensor, size = 'large'} = props;
  const repoAddressSelector = useMemo(() => repoAddressToSelector(repoAddress), [repoAddress]);

  // We retrieve the permissions for the sensor from the sensor state, but it doesn't include
  // the reason for a permission being disabled. This is available on the permissions for the
  // location, so use that.
  const {disabledReasons} = usePermissionsForLocation(repoAddress.location);
  const {canStartSensor: cannotStartReason, canStopSensor: cannotStopReason} = disabledReasons;

  const {id, name} = sensor;

  const variables = {
    id: sensor.id,
    selector: {
      ...repoAddressSelector,
      name,
    },
  };

  const {data, loading} = useQuery<SensorStateQuery, SensorStateQueryVariables>(
    SENSOR_STATE_QUERY,
    {variables},
  );

  const client = useApolloClient();

  const [startSensor, {loading: toggleOnInFlight}] = useMutation<
    StartSensorMutation,
    StartSensorMutationVariables
  >(START_SENSOR_MUTATION, {
    onCompleted: displaySensorMutationErrors,
    refetchQueries: [{variables, query: SENSOR_STATE_QUERY}],
    awaitRefetchQueries: true,
  });

  const [stopSensor, {loading: toggleOffInFlight}] = useMutation<
    StopRunningSensorMutation,
    StopRunningSensorMutationVariables
  >(STOP_SENSOR_MUTATION, {
    onCompleted: displaySensorMutationErrors,
    refetchQueries: [{variables, query: SENSOR_STATE_QUERY}],
    awaitRefetchQueries: true,
  });

  const [setSensorCursor, {loading: cursorMutationInFlight}] = useMutation<
    SetSensorCursorMutation,
    SetSensorCursorMutationVariables
  >(SET_CURSOR_MUTATION);

  const clearCursor = async () => {
    const {data} = await setSensorCursor({
      variables: {
        sensorSelector: {
          ...repoAddressSelector,
          sensorName: name,
        },
        cursor: undefined,
      },
    });
    return !showMutationErrorToast(
      data?.setSensorCursor,
      'Sensor',
      'Could not clear the sensor cursor.',
    );
  };

  const [isCheckingCursor, setIsCheckingCursor] = React.useState(false);
  const [lastProcessedTimestamp, setLastProcessedTimestamp] = React.useState<number | null>(null);
  const [showRunStatusSensorWarningDialog, setShowRunStatusWarningDialog] = React.useState(false);

  const isMountedRef = React.useRef(false);
  React.useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
    };
  }, []);

  const start = () => {
    startSensor({
      variables: {
        sensorSelector: {
          ...repoAddressSelector,
          sensorName: name,
        },
      },
    });
  };

  const fetchSensorState = async () => {
    try {
      const {data} = await client.query<SensorCursorQuery, SensorCursorQueryVariables>({
        query: SENSOR_CURSOR_QUERY,
        variables,
        // Caching this would overwrite the fuller typeSpecificData the sensor page queries.
        fetchPolicy: 'no-cache',
      });
      return {state: data.instigationStateOrError};
    } catch (error) {
      return {error};
    }
  };

  // Run status sensors resume from their cursor, so warn before starting one that is far behind.
  // If the cursor can't be read, leave the sensor stopped rather than skip the warning.
  const startUnlessLagging = async () => {
    setIsCheckingCursor(true);
    const result = await fetchSensorState();
    // An unmounted switch can't show the warning, so it doesn't start the sensor either.
    if (!isMountedRef.current) {
      return;
    }
    setIsCheckingCursor(false);

    if ('error' in result) {
      showCustomAlert({
        title: CURSOR_READ_FAILED,
        body: result.error instanceof Error ? result.error.message : String(result.error),
      });
      return;
    }

    const {state} = result;
    if (
      state.__typename !== 'InstigationStateNotFoundError' &&
      showMutationErrorToast(state, 'InstigationState', CURSOR_READ_FAILED)
    ) {
      return;
    }

    const cursor =
      state.__typename === 'InstigationState' && state.typeSpecificData?.__typename === 'SensorData'
        ? state.typeSpecificData.lastCursor
        : null;
    const timestamp = parseRunStatusSensorCursor(cursor);
    if (timestamp && isRunStatusSensorLagging(timestamp)) {
      setLastProcessedTimestamp(timestamp);
      setShowRunStatusWarningDialog(true);
      return;
    }

    start();
  };

  const onChangeSwitch = () => {
    if (status === InstigationStatus.RUNNING) {
      stopSensor({variables: {id}});
    } else if (sensor.sensorType === SensorType.RUN_STATUS) {
      startUnlessLagging();
    } else {
      start();
    }
  };

  if (!data && loading) {
    return (
      <Box flex={{direction: 'row', justifyContent: 'center'}} style={{width: '30px'}}>
        <Spinner purpose="body-text" />
      </Box>
    );
  }

  // Status according to sensor object passed in (may be outdated if its from the workspace snapshot)
  let {status} = sensor.sensorState;

  // If the sensor was never toggled before then InstigationStateNotFoundError is returned
  // in this case we should rely on the data from the WorkspaceSnapshot.
  if (
    data?.instigationStateOrError.__typename !== 'InstigationState' &&
    data?.instigationStateOrError.__typename !== 'InstigationStateNotFoundError'
  ) {
    return (
      <Tooltip content="Error loading sensor state">
        <Icon name="error" color={Colors.accentRed()} />;
      </Tooltip>
    );
  }

  if (data?.instigationStateOrError.__typename === 'InstigationState') {
    // status according to latest data
    status = data?.instigationStateOrError.status;
  }

  const running = status === InstigationStatus.RUNNING;
  const inFlight = toggleOnInFlight || toggleOffInFlight || isCheckingCursor;
  const dialogActionInFlight = toggleOnInFlight || cursorMutationInFlight;

  const warningDialog =
    lastProcessedTimestamp !== null ? (
      <Dialog
        isOpen={showRunStatusSensorWarningDialog}
        title="Run status sensor"
        canOutsideClickClose
        canEscapeKeyClose
        onClose={() => {
          setShowRunStatusWarningDialog(false);
        }}
        style={{width: '700px'}}
      >
        <DialogBody>
          <Box margin={{bottom: 16}}>
            This run status sensor will resume processing runs from{' '}
            <TimeFromNow unixTimestamp={lastProcessedTimestamp / 1000} />.
          </Box>
          To resume processing runs starting from now instead, clear the cursor before starting the
          sensor.
        </DialogBody>
        <DialogFooter topBorder>
          <Button
            onClick={() => {
              setShowRunStatusWarningDialog(false);
            }}
          >
            Cancel
          </Button>
          <Button
            disabled={dialogActionInFlight}
            onClick={() => {
              start();
              setShowRunStatusWarningDialog(false);
            }}
          >
            Start sensor without clearing
          </Button>
          <Tooltip content={DEFAULT_DISABLED_REASON} canShow={!sensor.hasCursorUpdatePermissions}>
            <Button
              intent="primary"
              disabled={!sensor.hasCursorUpdatePermissions || dialogActionInFlight}
              onClick={async () => {
                if (await clearCursor()) {
                  start();
                }
                setShowRunStatusWarningDialog(false);
              }}
            >
              Clear cursor and start sensor
            </Button>
          </Tooltip>
        </DialogFooter>
      </Dialog>
    ) : null;

  if (
    sensor.sensorState &&
    sensor.sensorState.hasStartPermission &&
    sensor.sensorState.hasStopPermission
  ) {
    return (
      <>
        <Checkbox
          format="switch"
          disabled={inFlight}
          checked={running || toggleOnInFlight || isCheckingCursor}
          onChange={onChangeSwitch}
          size={size}
        />
        {warningDialog}
      </>
    );
  }

  const lacksPermission =
    (running && !sensor.sensorState?.hasStopPermission) ||
    (!running && !sensor.sensorState?.hasStartPermission);
  const disabled = inFlight || lacksPermission;
  const disabledReason = running ? cannotStopReason : cannotStartReason;

  return (
    <>
      <Tooltip content={disabledReason} display="flex" canShow={lacksPermission}>
        <Checkbox
          format="switch"
          disabled={disabled}
          checked={running || toggleOnInFlight || isCheckingCursor}
          onChange={onChangeSwitch}
          size={size}
        />
      </Tooltip>
      {warningDialog}
    </>
  );
};

const isRunStatusSensorLagging = (lastProcessedTimestamp: number) => {
  return Date.now() - lastProcessedTimestamp > WARN_RUN_STATUS_SENSOR_LAG_SECONDS * 1000;
};

const parseRunStatusSensorCursor = (cursor: string | null) => {
  if (!cursor) {
    return null;
  }

  try {
    const cursorPayload = JSON.parse(cursor);
    const timestamp = cursorPayload.record_timestamp || cursorPayload.update_timestamp;
    return timestamp ? new Date(timestamp).getTime() : null;
  } catch {
    return null;
  }
};
