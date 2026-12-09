import {MockedProvider, MockedResponse} from '@apollo/client/testing';
import {showToast} from '@dagster-io/ui-components';
import {act, render, screen, waitFor} from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import {showCustomAlert} from '../../app/CustomAlertProvider';
import {
  buildInstigationState,
  buildInstigationStateNotFoundError,
  buildPythonError,
  buildSensor,
  buildSensorData,
  buildStopSensorMutationResult,
} from '../../graphql/builders';
import {InstigationStatus, SensorType} from '../../graphql/types';
import {buildMutationMock, buildQueryMock, getMockResultFn} from '../../testing/mocking';
import {buildRepoAddress} from '../../workspace/buildRepoAddress';
import {SET_CURSOR_MUTATION} from '../EditCursorDialog';
import {SENSOR_CURSOR_QUERY} from '../SensorCursorQuery';
import {START_SENSOR_MUTATION, STOP_SENSOR_MUTATION} from '../SensorMutations';
import {SENSOR_STATE_QUERY} from '../SensorStateQuery';
import {SensorSwitch} from '../SensorSwitch';
import {
  SetSensorCursorMutation,
  SetSensorCursorMutationVariables,
} from '../types/EditCursorDialog.types';
import {SensorCursorQuery, SensorCursorQueryVariables} from '../types/SensorCursorQuery.types';
import {
  StartSensorMutation,
  StartSensorMutationVariables,
  StopRunningSensorMutation,
  StopRunningSensorMutationVariables,
} from '../types/SensorMutations.types';
import {SensorStateQuery, SensorStateQueryVariables} from '../types/SensorStateQuery.types';

jest.mock('@dagster-io/ui-components', () => ({
  ...jest.requireActual('@dagster-io/ui-components'),
  showToast: jest.fn(),
}));
jest.mock('../../app/CustomAlertProvider', () => ({
  ...jest.requireActual('../../app/CustomAlertProvider'),
  showCustomAlert: jest.fn(),
}));

const HOUR_MS = 60 * 60 * 1000;
const repoAddress = buildRepoAddress('repo', 'location');
const sensorSelector = {
  repositoryName: 'repo',
  repositoryLocationName: 'location',
  sensorName: 'my_sensor',
};
const instigationVariables = {
  id: 'sensor-id',
  selector: {repositoryName: 'repo', repositoryLocationName: 'location', name: 'my_sensor'},
};

const buildState = (status: InstigationStatus) =>
  buildInstigationState({id: 'state-id', selectorId: 'selector-id', status});

const buildTestSensor = (sensorType: SensorType, status = InstigationStatus.STOPPED) =>
  buildSensor({
    id: 'sensor-id',
    name: 'my_sensor',
    sensorType,
    hasCursorUpdatePermissions: true,
    sensorState: buildInstigationState({
      id: 'state-id',
      selectorId: 'selector-id',
      status,
      hasStartPermission: true,
      hasStopPermission: true,
    }),
  });

const buildStateMock = (status: InstigationStatus) =>
  buildQueryMock<SensorStateQuery, SensorStateQueryVariables>({
    query: SENSOR_STATE_QUERY,
    variables: instigationVariables,
    data: {instigationStateOrError: buildState(status)},
  });

const buildCursorMock = (
  instigationStateOrError: SensorCursorQuery['instigationStateOrError'],
  delay = 0,
) =>
  buildQueryMock<SensorCursorQuery, SensorCursorQueryVariables>({
    query: SENSOR_CURSOR_QUERY,
    variables: instigationVariables,
    data: {instigationStateOrError},
    delay,
  });

const buildStateWithCursor = (ageMs: number) =>
  buildInstigationState({
    id: 'state-id',
    typeSpecificData: buildSensorData({
      lastCursor: JSON.stringify({
        __class__: 'RunStatusSensorCursor',
        record_id: 1234,
        update_timestamp: null,
        record_timestamp: new Date(Date.now() - ageMs).toISOString(),
      }),
    }),
  });

const buildStartMock = () =>
  buildMutationMock<StartSensorMutation, StartSensorMutationVariables>({
    query: START_SENSOR_MUTATION,
    variables: {sensorSelector},
    data: {
      startSensor: buildSensor({
        id: 'sensor-id',
        sensorState: buildState(InstigationStatus.RUNNING),
      }),
    },
  });

const renderSwitch = (sensor: ReturnType<typeof buildTestSensor>, mocks: MockedResponse[]) =>
  render(
    <MockedProvider mocks={mocks}>
      <SensorSwitch repoAddress={repoAddress} sensor={sensor} />
    </MockedProvider>,
  );

const startWithoutClearing = {name: /start sensor without clearing/i};
const CURSOR_READ_FAILED = 'Could not start sensor because its cursor could not be read.';

describe('SensorSwitch', () => {
  beforeEach(() => {
    jest.mocked(showToast).mockClear();
    jest.mocked(showCustomAlert).mockClear();
  });

  it('warns before starting a run status sensor with an old cursor', async () => {
    const cursorMock = buildCursorMock(buildStateWithCursor(25 * HOUR_MS));
    const startMock = buildStartMock();
    const cursorResult = getMockResultFn(cursorMock);
    const startResult = getMockResultFn(startMock);

    renderSwitch(buildTestSensor(SensorType.RUN_STATUS), [
      buildStateMock(InstigationStatus.STOPPED),
      cursorMock,
      startMock,
      buildStateMock(InstigationStatus.RUNNING),
    ]);

    const toggle = await screen.findByRole('checkbox');
    expect(cursorResult).not.toHaveBeenCalled();

    await userEvent.click(toggle);
    expect(await screen.findByText(/will resume processing runs from/i)).toBeVisible();
    expect(cursorResult).toHaveBeenCalledTimes(1);
    expect(startResult).not.toHaveBeenCalled();
    expect(screen.getByRole('checkbox', {hidden: true})).not.toBeChecked();

    await userEvent.click(screen.getByRole('button', startWithoutClearing));
    await waitFor(() => expect(startResult).toHaveBeenCalledTimes(1));
    // Once the start and its refetch finish, the switch shows the refetched state.
    await waitFor(() => expect(toggle).toBeEnabled());
    expect(toggle).toBeChecked();
  });

  it('clears an old cursor before starting when asked to', async () => {
    const startMock = buildStartMock();
    const startResult = getMockResultFn(startMock);
    const clearMock = buildMutationMock<SetSensorCursorMutation, SetSensorCursorMutationVariables>({
      query: SET_CURSOR_MUTATION,
      variables: {sensorSelector, cursor: undefined},
      data: {
        setSensorCursor: buildSensor({
          id: 'sensor-id',
          sensorState: buildInstigationState({
            id: 'state-id',
            status: InstigationStatus.STOPPED,
            typeSpecificData: buildSensorData({lastCursor: null}),
          }),
        }),
      },
    });
    const clearResult = getMockResultFn(clearMock);

    renderSwitch(buildTestSensor(SensorType.RUN_STATUS), [
      buildStateMock(InstigationStatus.STOPPED),
      buildCursorMock(buildStateWithCursor(25 * HOUR_MS)),
      clearMock,
      startMock,
      buildStateMock(InstigationStatus.RUNNING),
    ]);

    await userEvent.click(await screen.findByRole('checkbox'));
    await userEvent.click(
      await screen.findByRole('button', {name: /clear cursor and start sensor/i}),
    );
    await waitFor(() => expect(startResult).toHaveBeenCalledTimes(1));
    expect(clearResult).toHaveBeenCalledTimes(1);
  });

  it('leaves the sensor stopped when the warning is cancelled, and checks again next time', async () => {
    const firstCursorMock = buildCursorMock(buildStateWithCursor(25 * HOUR_MS));
    const secondCursorMock = buildCursorMock(buildStateWithCursor(HOUR_MS));
    const startMock = buildStartMock();
    const secondCursorResult = getMockResultFn(secondCursorMock);
    const startResult = getMockResultFn(startMock);

    renderSwitch(buildTestSensor(SensorType.RUN_STATUS), [
      buildStateMock(InstigationStatus.STOPPED),
      firstCursorMock,
      secondCursorMock,
      startMock,
      buildStateMock(InstigationStatus.RUNNING),
    ]);

    await userEvent.click(await screen.findByRole('checkbox'));
    await userEvent.click(await screen.findByRole('button', {name: /cancel/i}));
    await waitFor(() => expect(screen.queryByRole('button', startWithoutClearing)).toBeNull());
    expect(startResult).not.toHaveBeenCalled();

    const toggle = await screen.findByRole('checkbox');
    expect(toggle).not.toBeChecked();
    await userEvent.click(toggle);
    await waitFor(() => expect(startResult).toHaveBeenCalledTimes(1));
    expect(secondCursorResult).toHaveBeenCalledTimes(1);
  });

  it('starts a run status sensor with a recent cursor directly, ignoring a second click', async () => {
    const cursorMock = buildCursorMock(buildStateWithCursor(HOUR_MS), 50);
    const startMock = buildStartMock();
    const cursorResult = getMockResultFn(cursorMock);
    const startResult = getMockResultFn(startMock);

    renderSwitch(buildTestSensor(SensorType.RUN_STATUS), [
      buildStateMock(InstigationStatus.STOPPED),
      // Extra responses, so that a duplicate request would be answered and counted.
      cursorMock,
      cursorMock,
      startMock,
      startMock,
      buildStateMock(InstigationStatus.RUNNING),
    ]);

    const toggle = await screen.findByRole('checkbox');
    await userEvent.dblClick(toggle);
    expect(toggle).toBeDisabled();
    expect(toggle).toBeChecked();

    await waitFor(() => expect(startResult).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(toggle).toBeEnabled());
    expect(toggle).toBeChecked();
    expect(cursorResult).toHaveBeenCalledTimes(1);
    expect(startResult).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole('button', startWithoutClearing)).toBeNull();
  });

  it.each([
    ['old', 25 * HOUR_MS],
    ['recent', HOUR_MS],
  ])(
    'does not start the sensor if the switch unmounts while the cursor (%s) is loading',
    async (_, cursorAgeMs) => {
      const cursorMock = buildCursorMock(buildStateWithCursor(cursorAgeMs), 50);
      const startMock = buildStartMock();
      const cursorResult = getMockResultFn(cursorMock);
      const startResult = getMockResultFn(startMock);

      const {unmount} = renderSwitch(buildTestSensor(SensorType.RUN_STATUS), [
        buildStateMock(InstigationStatus.STOPPED),
        cursorMock,
        startMock,
        buildStateMock(InstigationStatus.RUNNING),
      ]);

      await userEvent.click(await screen.findByRole('checkbox'));
      unmount();
      expect(cursorResult).not.toHaveBeenCalled();
      await waitFor(() => expect(cursorResult).toHaveBeenCalledTimes(1));
      await act(() => new Promise((resolve) => setTimeout(resolve, 50)));
      expect(startResult).not.toHaveBeenCalled();
    },
  );

  it.each([
    ['old', 25 * HOUR_MS],
    ['recent', HOUR_MS],
  ])(
    'does not affect another sensor rendered while the cursor (%s) is loading',
    async (_, cursorAgeMs) => {
      const cursorMock = buildCursorMock(buildStateWithCursor(cursorAgeMs), 50);
      const startMock = buildStartMock();
      const cursorResult = getMockResultFn(cursorMock);
      const startResult = getMockResultFn(startMock);

      const otherSelector = {...sensorSelector, sensorName: 'other_sensor'};
      const otherState = buildInstigationState({
        id: 'other-state-id',
        selectorId: 'other-selector-id',
        status: InstigationStatus.STOPPED,
        hasStartPermission: true,
        hasStopPermission: true,
      });
      const otherStartMock = buildMutationMock<StartSensorMutation, StartSensorMutationVariables>({
        query: START_SENSOR_MUTATION,
        variables: {sensorSelector: otherSelector},
        data: {startSensor: buildSensor({id: 'other-id', sensorState: otherState})},
      });
      const otherClearMock = buildMutationMock<
        SetSensorCursorMutation,
        SetSensorCursorMutationVariables
      >({
        query: SET_CURSOR_MUTATION,
        variables: {sensorSelector: otherSelector, cursor: undefined},
        data: {setSensorCursor: buildSensor({id: 'other-id', sensorState: otherState})},
      });
      const otherStartResult = getMockResultFn(otherStartMock);
      const otherClearResult = getMockResultFn(otherClearMock);

      const mocks = [
        buildStateMock(InstigationStatus.STOPPED),
        cursorMock,
        startMock,
        buildStateMock(InstigationStatus.RUNNING),
        buildQueryMock<SensorStateQuery, SensorStateQueryVariables>({
          query: SENSOR_STATE_QUERY,
          variables: {
            id: 'other-id',
            selector: {...instigationVariables.selector, name: 'other_sensor'},
          },
          data: {instigationStateOrError: otherState},
        }),
        otherStartMock,
        otherClearMock,
      ];
      const switchFor = (sensor: ReturnType<typeof buildTestSensor>) => (
        <MockedProvider mocks={mocks}>
          <SensorSwitch repoAddress={repoAddress} sensor={sensor} />
        </MockedProvider>
      );

      const sensor = buildTestSensor(SensorType.RUN_STATUS);
      const {rerender} = render(switchFor(sensor));
      await userEvent.click(await screen.findByRole('checkbox'));

      rerender(
        switchFor({...sensor, id: 'other-id', name: 'other_sensor', sensorState: otherState}),
      );
      const otherToggle = await screen.findByRole('checkbox');
      expect(otherToggle).toBeEnabled();
      expect(otherToggle).not.toBeChecked();

      await waitFor(() => expect(cursorResult).toHaveBeenCalledTimes(1));
      await act(() => new Promise((resolve) => setTimeout(resolve, 50)));

      expect(startResult).not.toHaveBeenCalled();
      expect(screen.queryByText(/will resume processing runs from/i)).toBeNull();
      expect(otherToggle).toBeEnabled();
      expect(otherToggle).not.toBeChecked();
      expect(otherStartResult).not.toHaveBeenCalled();
      expect(otherClearResult).not.toHaveBeenCalled();
    },
  );

  it('starts a run status sensor that has no stored state', async () => {
    const startMock = buildStartMock();
    const startResult = getMockResultFn(startMock);

    renderSwitch(buildTestSensor(SensorType.RUN_STATUS), [
      buildStateMock(InstigationStatus.STOPPED),
      buildCursorMock(buildInstigationStateNotFoundError()),
      startMock,
      buildStateMock(InstigationStatus.RUNNING),
    ]);

    await userEvent.click(await screen.findByRole('checkbox'));
    await waitFor(() => expect(startResult).toHaveBeenCalledTimes(1));
    expect(showToast).not.toHaveBeenCalled();
  });

  it.each([
    [
      'a network error',
      {...buildCursorMock(buildPythonError()), result: undefined, error: new Error('offline')},
      () =>
        expect(showCustomAlert).toHaveBeenCalledWith({title: CURSOR_READ_FAILED, body: 'offline'}),
    ],
    [
      'a Python error',
      buildCursorMock(buildPythonError({message: 'Cursor unavailable'})),
      () =>
        expect(showToast).toHaveBeenCalledWith(
          expect.objectContaining({intent: 'danger', message: CURSOR_READ_FAILED}),
        ),
    ],
  ])(
    'leaves a run status sensor stopped if reading the cursor fails with %s',
    async (_, mock, expectErrorShown) => {
      const startMock = buildStartMock();
      const startResult = getMockResultFn(startMock);

      renderSwitch(buildTestSensor(SensorType.RUN_STATUS), [
        buildStateMock(InstigationStatus.STOPPED),
        mock,
        startMock,
      ]);

      const toggle = await screen.findByRole('checkbox');
      await userEvent.click(toggle);
      await waitFor(expectErrorShown);
      await waitFor(() => expect(toggle).toBeEnabled());
      expect(toggle).not.toBeChecked();
      expect(startResult).not.toHaveBeenCalled();
      expect(screen.queryByRole('button', startWithoutClearing)).toBeNull();
    },
  );

  it.each(Object.values(SensorType).filter((type) => type !== SensorType.RUN_STATUS))(
    'never fetches the cursor when starting a %s sensor',
    async (sensorType) => {
      const cursorMock = buildCursorMock(buildStateWithCursor(25 * HOUR_MS));
      const startMock = buildStartMock();
      const cursorResult = getMockResultFn(cursorMock);
      const startResult = getMockResultFn(startMock);

      renderSwitch(buildTestSensor(sensorType), [
        buildStateMock(InstigationStatus.STOPPED),
        cursorMock,
        startMock,
        buildStateMock(InstigationStatus.RUNNING),
      ]);

      const toggle = await screen.findByRole('checkbox');
      await userEvent.click(toggle);
      await waitFor(() => expect(startResult).toHaveBeenCalledTimes(1));
      await waitFor(() => expect(toggle).toBeEnabled());
      expect(cursorResult).not.toHaveBeenCalled();
    },
  );

  it('stops a running run status sensor without fetching the cursor', async () => {
    const cursorMock = buildCursorMock(buildStateWithCursor(25 * HOUR_MS));
    const cursorResult = getMockResultFn(cursorMock);
    const stopMock = buildMutationMock<
      StopRunningSensorMutation,
      StopRunningSensorMutationVariables
    >({
      query: STOP_SENSOR_MUTATION,
      variables: {id: 'sensor-id'},
      data: {
        stopSensor: buildStopSensorMutationResult({
          instigationState: buildState(InstigationStatus.STOPPED),
        }),
      },
    });
    const stopResult = getMockResultFn(stopMock);

    renderSwitch(buildTestSensor(SensorType.RUN_STATUS, InstigationStatus.RUNNING), [
      buildStateMock(InstigationStatus.RUNNING),
      cursorMock,
      stopMock,
      buildStateMock(InstigationStatus.STOPPED),
    ]);

    await userEvent.click(await screen.findByRole('checkbox'));
    await waitFor(() => expect(stopResult).toHaveBeenCalledTimes(1));
    expect(cursorResult).not.toHaveBeenCalled();
  });
});
