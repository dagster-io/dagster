import {
  Alert,
  Box,
  Button,
  ButtonLink,
  Checkbox,
  Colors,
  Dialog,
  DialogFooter,
  DialogHeader,
  Heading,
  Icon,
  Radio,
  RadioContainer,
  RadioGroup,
  Tooltip,
} from '@dagster-io/ui-components';
import {StyledRawCodeMirror} from '@dagster-io/ui-components/editor';
import {useLaunchWithTelemetry} from '@shared/launchpad/useLaunchWithTelemetry';
import reject from 'lodash/reject';
import {useCallback, useContext, useEffect, useMemo, useState} from 'react';

import {partitionCountString} from './AssetNodePartitionCounts';
import {AssetPartitionStatus} from './AssetPartitionStatus';
import {BackfillPreviewDialog} from './BackfillPreviewDialog';
import {
  LaunchAssetsChoosePartitionsTarget,
  executionParamsForAssetJob,
} from './LaunchAssetExecutionButton';
import {
  explodePartitionKeysInSelectionMatching,
  mergedAssetHealth,
  partitionDefinitionsEqual,
} from './MultipartitioningSupport';
import {RunningBackfillsNotice} from './RunningBackfillsNotice';
import {asAssetKeyInput} from './asInput';
import {
  LaunchAssetWarningsQuery,
  LaunchAssetWarningsQueryVariables,
} from './types/LaunchAssetChoosePartitionsDialog.types';
import {
  LaunchAssetExecutionAssetNodeFragment,
  PartitionDefinitionForLaunchAssetFragment,
} from './types/LaunchAssetExecutionButton.types';
import {useAssetPermissions} from './useAssetPermissions';
import {usePartitionDimensionSelections} from './usePartitionDimensionSelections';
import {PartitionDimensionSelection, usePartitionHealthData} from './usePartitionHealthData';
import {gql, useApolloClient, useQuery} from '../apollo-client';
import {showCustomAlert} from '../app/CustomAlertProvider';
import {PipelineRunTag} from '../app/ExecutionSessionStorage';
import {TimeContext} from '../app/time/TimeContext';
import {
  __ASSET_JOB_PREFIX,
  displayNameForAssetKey,
  isHiddenAssetGroupJob,
  itemWithAssetKey,
} from '../asset-graph/Utils';
import {AssetKey} from '../assets/types';
import {LaunchBackfillParams, PartitionDefinitionType} from '../graphql/types';
import {LAUNCH_PARTITION_BACKFILL_MUTATION} from '../instance/backfill/BackfillUtils';
import {
  LaunchPartitionBackfillMutation,
  LaunchPartitionBackfillMutationVariables,
} from '../instance/backfill/types/BackfillUtils.types';
import {fetchTagsAndConfigForAssetJob} from '../launchpad/ConfigFetch';
import {BackfillLaunchpad} from '../launchpad/LaunchpadRoot';
import {LaunchpadConfig} from '../launchpad/LaunchpadSession';
import {TagContainer, TagEditor} from '../launchpad/TagEditor';
import {tagsWithUIExecutionTags} from '../launchpad/uiExecutionTags';
import {
  DAEMON_NOT_RUNNING_ALERT_INSTANCE_FRAGMENT,
  DaemonNotRunningAlert,
  USING_DEFAULT_LAUNCHER_ALERT_INSTANCE_FRAGMENT,
  UsingDefaultLauncherAlert,
  isBackfillDaemonHealthy,
  showBackfillErrorToast,
  showBackfillSuccessToast,
} from '../partitions/BackfillMessaging';
import {DimensionRangeWizards} from '../partitions/DimensionRangeWizards';
import {assembleIntoSpans, stringForSpan} from '../partitions/SpanRepresentation';
import {detectDatePartitions} from '../partitions/isDateFormattedPartitions';
import {
  PartitionDateFilter,
  RECENT_PARTITIONS_DAYS,
  filterPartitionKeysByDate,
  recentPartitionsFilter,
} from '../partitions/partitionDateFilter';
import {DagsterTag} from '../runs/RunTag';
import {testId} from '../testing/testId';
import {ToggleableSection} from '../ui/ToggleableSection';
import {useFeatureFlagForCodeLocation} from '../workspace/WorkspaceContext/util';
import {RepoAddress} from '../workspace/types';

const MISSING_FAILED_STATUSES = [AssetPartitionStatus.MISSING, AssetPartitionStatus.FAILED];

export interface LaunchAssetChoosePartitionsDialogProps {
  open: boolean;
  setOpen: (open: boolean) => void;
  repoAddress: RepoAddress;
  target: LaunchAssetsChoosePartitionsTarget;
  assets: Pick<
    LaunchAssetExecutionAssetNodeFragment,
    | 'assetKey'
    | 'assetChecksOrError'
    | 'opNames'
    | 'partitionDefinition'
    | 'backfillPolicy'
    | 'jobNames'
  >[];
  upstreamAssetKeys: AssetKey[]; // single layer of upstream dependencies
  refetch?: () => Promise<void>;
}

export const LaunchAssetChoosePartitionsDialog = (
  props: LaunchAssetChoosePartitionsDialogProps,
) => {
  const displayName =
    props.assets.length > 1
      ? `${props.assets.length} assets`
      : // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
        displayNameForAssetKey(props.assets[0]!.assetKey);

  const title = `Launch runs to materialize ${displayName}`;

  return (
    <Dialog
      style={{width: 700}}
      isOpen={props.open}
      canEscapeKeyClose={false}
      canOutsideClickClose
      onClose={() => props.setOpen(false)}
    >
      <DialogHeader icon="layers" label={title} />
      <LaunchAssetChoosePartitionsDialogBody {...props} />
    </Dialog>
  );
};

// Note: This dialog loads a lot of data - the body is broken into a separate
// component so we can be *sure* the hooks won't load data until it's opened.
// (<Dialog> does not render it's children until open=true)
//
// Additionally, we want the dialog to reset when it's closed and re-opened so
// that partition health, etc. is up-to-date.
//
const LaunchAssetChoosePartitionsDialogBody = ({
  setOpen,
  assets,
  repoAddress,
  target,
  upstreamAssetKeys,
  refetch: _refetch,
}: LaunchAssetChoosePartitionsDialogProps) => {
  const partitionedAssets = assets.filter((a) => !!a.partitionDefinition);

  const assetKeyInputs = useMemo(() => assets.map((a) => asAssetKeyInput(a.assetKey)), [assets]);
  const {hasMaterializePermission} = useAssetPermissions(assetKeyInputs, repoAddress.location);

  const canLaunch = hasMaterializePermission;
  const [launching, setLaunching] = useState(false);
  const [tagEditorOpen, setTagEditorOpen] = useState(false);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [launchpadOpen, setLaunchpadOpen] = useState(false);
  const [savedConfig, setSavedConfig] = useState<LaunchpadConfig | null>(null);
  const [tags, setTags] = useState<PipelineRunTag[]>([]);

  const showSingleRunBackfillToggle = useFeatureFlagForCodeLocation(
    repoAddress.location,
    'SHOW_SINGLE_RUN_BACKFILL_TOGGLE',
  );

  const [lastRefresh, setLastRefresh] = useState(Date.now());

  const refetch = async () => {
    await _refetch?.();
    setLastRefresh(Date.now());
  };

  const assetHealth = usePartitionHealthData(
    partitionedAssets.map((a) => a.assetKey),
    lastRefresh.toString(),
    'background',
  );

  const assetHealthLoading = assetHealth.length === 0;

  const displayedHealth = useMemo(() => {
    if (target.type === 'pureAll') {
      return mergedAssetHealth([]);
    }
    if (target.type === 'job' || assetHealthLoading) {
      return mergedAssetHealth(assetHealth);
    }
    return assetHealth.find(itemWithAssetKey(target.anchorAssetKey)) || mergedAssetHealth([]);
  }, [assetHealth, assetHealthLoading, target]);

  const displayedBaseAsset =
    target.type === 'job'
      ? partitionedAssets[0]
      : target.type === 'pureWithAnchorAsset'
        ? partitionedAssets.find(itemWithAssetKey(target.anchorAssetKey))
        : null;

  const displayedPartitionDefinition = displayedBaseAsset?.partitionDefinition;

  // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
  const knownDimensions = partitionedAssets[0]!.partitionDefinition?.dimensionTypes || [];
  const [missingFailedOnly, setMissingFailedOnly] = useState(false);

  const [selections, setSelections] = usePartitionDimensionSelections({
    knownDimensionNames: knownDimensions.map((d) => d.name),
    modifyQueryString: false,
    assetHealth: displayedHealth,
    skipPartitionKeyValidation:
      displayedPartitionDefinition?.type === PartitionDefinitionType.DYNAMIC,
    shouldReadPartitionQueryStringParam: true,
    defaultSelection: 'empty',
  });

  // Partition selection opens scoped to a recent window rather than the full
  // history, which can run to tens of thousands of keys on an hourly asset.
  const {resolvedTimezone} = useContext(TimeContext);
  const defaultDateFilter = useMemo(
    () => recentPartitionsFilter(resolvedTimezone),
    [resolvedTimezone],
  );

  // `undefined` until the user picks a range of their own; `null` is their
  // explicit choice of all time.
  const [chosenDateFilter, setChosenDateFilter] = useState<PartitionDateFilter | null | undefined>(
    undefined,
  );
  const [hiddenPartitionsNoticeDismissed, setHiddenPartitionsNoticeDismissed] = useState(false);

  const onDateFilterChange = useCallback((next: PartitionDateFilter | null) => {
    setChosenDateFilter(next);
  }, []);

  // Only a lone time-window dimension gets a date window - the same condition
  // DimensionRangeWizards applies it under.
  const windowedDimension = useMemo(() => {
    const dimension = selections.length === 1 ? selections[0]?.dimension : undefined;
    return dimension &&
      dimension.type === PartitionDefinitionType.TIME_WINDOW &&
      detectDatePartitions(dimension.partitionKeys)
      ? dimension
      : null;
  }, [selections]);

  // The notice only speaks for the default window, so it goes away once the
  // user takes over the picker.
  const {dateFilter, hiddenPartitionCount} = useMemo(() => {
    if (chosenDateFilter !== undefined) {
      return {dateFilter: chosenDateFilter, hiddenPartitionCount: 0};
    }
    // Skip the default window when nothing falls inside it, so an asset whose
    // partitions all predate it doesn't open with an empty selector.
    const partitionKeys = windowedDimension?.partitionKeys ?? [];
    const visible = filterPartitionKeysByDate(partitionKeys, defaultDateFilter).length;
    return visible > 0
      ? {dateFilter: defaultDateFilter, hiddenPartitionCount: partitionKeys.length - visible}
      : {dateFilter: null, hiddenPartitionCount: 0};
  }, [chosenDateFilter, defaultDateFilter, windowedDimension]);

  const [launchWithRangesAsTags, setLaunchWithRangesAsTags] = useState(false);
  const [upstreamRequested, setUpstreamRequested] = useState(false);
  const isNamedJob = target.type === 'job' && !isHiddenAssetGroupJob(target.jobName);
  const includeMissingUpstream = !isNamedJob && upstreamRequested;
  const canLaunchWithRangesAsTags =
    selections.every((s) => s.selectedRanges.length === 1) &&
    selections.some((s) => s.selectedKeys.length > 1);

  const keysFiltered = useMemo(() => {
    return explodePartitionKeysInSelectionMatching(selections, (dIdxs) => {
      if (missingFailedOnly) {
        const state = displayedHealth.stateForKeyIdx(dIdxs);
        return state instanceof Array
          ? state.some((s) => MISSING_FAILED_STATUSES.includes(s))
          : MISSING_FAILED_STATUSES.includes(state);
      }
      return true;
    });
  }, [missingFailedOnly, selections, displayedHealth]);

  const client = useApolloClient();

  const launchWithTelemetry = useLaunchWithTelemetry();
  const launchAsBackfill =
    ['pureWithAnchorAsset', 'pureAll'].includes(target.type) ||
    (!launchWithRangesAsTags && keysFiltered.length !== 1) ||
    // When includeMissingUpstream is checked, we must use the backfill path because the single-run
    // path does not support including upstream assets; only the backfill API does.
    (target.type === 'job' && includeMissingUpstream);

  const backfillPolicyVaries = assets.some((a) => a.backfillPolicy !== assets[0]?.backfillPolicy);

  useEffect(() => {
    if (!canLaunchWithRangesAsTags || includeMissingUpstream) {
      setLaunchWithRangesAsTags(false);
    }
  }, [canLaunchWithRangesAsTags, includeMissingUpstream]);

  useEffect(() => {
    if (launchWithRangesAsTags) {
      setMissingFailedOnly(false);
    }
  }, [launchWithRangesAsTags]);

  useEffect(() => {
    if (['pureWithAnchorAsset', 'pureAll'].includes(target.type)) {
      setMissingFailedOnly(false);
    }
  }, [target]);

  const onLaunch = async () => {
    setLaunching(true);

    if (launchAsBackfill) {
      await onLaunchAsBackfill();
    } else {
      await onLaunchAsSingleRun();
    }
    setLaunching(false);
  };

  const onLaunchAsSingleRun = async () => {
    if (!('jobName' in target)) {
      // Should never happen, this is essentially an assertion failure
      showCustomAlert({
        title: 'Unable to launch as single run',
        body:
          'This selection is not valid for a single run launch. ' +
          'Please report this error to the Dagster team.',
      });
      return;
    }

    if (!canLaunch) {
      // Should never happen, this is essentially an assertion failure
      showCustomAlert({
        title: 'Unable to launch as single run',
        body: 'You do not have permission to launch this job.',
      });
    }

    const config = await fetchTagsAndConfigForAssetJob(client, {
      // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
      partitionName: keysFiltered[0]!,
      repositoryLocationName: repoAddress.location,
      repositoryName: repoAddress.name,
      assetKeys: target.assetKeys,
      jobName: target.jobName,
    });
    if (!config) {
      return;
    }

    const runConfigData = savedConfig?.runConfigYaml || config.yaml || '';
    let allTags = [...config.tags, ...tags];

    if (launchWithRangesAsTags) {
      allTags = allTags.filter((t) => !t.key.startsWith(DagsterTag.Partition));
      allTags.push({
        key: DagsterTag.AssetPartitionRangeStart,
        // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
        value: keysFiltered[0]!,
      });
      allTags.push({
        key: DagsterTag.AssetPartitionRangeEnd,
        // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
        value: keysFiltered[keysFiltered.length - 1]!,
      });
    }

    const result = await launchWithTelemetry(
      {
        executionParams: {
          ...executionParamsForAssetJob(repoAddress, target.jobName, assets, allTags),
          runConfigData,
        },
      },
      {behavior: 'toast'},
    );

    if (result?.__typename === 'LaunchRunSuccess') {
      setOpen(false);
    }
  };

  const onLaunchAsBackfill = async () => {
    const backfillTags = tagsWithUIExecutionTags(tags);

    // Add runConfigData if we have saved configuration
    const runConfigData = savedConfig?.runConfigYaml || undefined;

    const backfillParams = (
      isNamedJob
        ? {
            tags: backfillTags,
            assetSelection: assets.map(asAssetKeyInput),
            partitionNames: keysFiltered,
            fromFailure: false,
            runConfigData,
            selector: {
              // Todo: Fix after PR #23720 merges
              partitionSetName: `${target.jobName}_partition_set`,
              repositorySelector: {
                repositoryLocationName: repoAddress.location,
                repositoryName: repoAddress.name,
              },
            },
          }
        : target.type === 'pureAll'
          ? {
              tags: backfillTags,
              assetSelection: assets.map(asAssetKeyInput),
              allPartitions: true,
              runConfigData,
            }
          : {
              tags: backfillTags,
              assetSelection: assets.map(asAssetKeyInput),
              partitionNames: keysFiltered,
              fromFailure: false,
              runConfigData,
            }
    ) as LaunchBackfillParams;
    if (includeMissingUpstream) {
      backfillParams.includeMissingUpstream = true;
    }

    const {data: launchBackfillData} = await client.mutate<
      LaunchPartitionBackfillMutation,
      LaunchPartitionBackfillMutationVariables
    >({
      mutation: LAUNCH_PARTITION_BACKFILL_MUTATION,
      variables: {backfillParams},
    });

    if (launchBackfillData?.launchPartitionBackfill.__typename === 'LaunchBackfillSuccess') {
      showBackfillSuccessToast(launchBackfillData?.launchPartitionBackfill.backfillId);
      setOpen(false);
    } else {
      showBackfillErrorToast(launchBackfillData);
    }
  };

  const hasPartitionSelection = target.type === 'pureAll' || keysFiltered.length > 0;

  const launchButton = () => {
    if (!canLaunch) {
      return (
        <Tooltip content="You do not have permission to launch runs for these assets">
          <Button disabled>{launchAsBackfill ? 'Launch backfill' : 'Launch 1 run'}</Button>
        </Tooltip>
      );
    }

    return (
      <Tooltip canShow={!hasPartitionSelection} content="Choose one or more partitions to backfill">
        <Button
          data-testid={testId('launch-button')}
          intent="primary"
          onClick={onLaunch}
          disabled={!hasPartitionSelection}
          loading={launching}
        >
          {launching ? 'Launching...' : launchAsBackfill ? 'Launch backfill' : `Launch 1 run`}
        </Button>
      </Tooltip>
    );
  };

  const previewNotice = (() => {
    const notices: string[] = [];
    if (includeMissingUpstream) {
      notices.push('Dagster will also materialize missing upstream dependencies.');
    }
    if (target.type === 'pureWithAnchorAsset') {
      notices.push(
        `Dagster will materialize all partitions downstream of the ` +
          `selected partitions for the selected assets, using separate runs
                ${backfillPolicyVaries ? `and obeying backfill policies.` : `as needed.`}`,
      );
    } else if (backfillPolicyVaries) {
      notices.push(
        `Dagster will materialize the selected partitions for the ` +
          `selected assets using varying backfill policies.`,
      );
    } else if (assets[0]?.backfillPolicy) {
      notices.push(`${assets[0].backfillPolicy.description}.`);
    }
    if (missingFailedOnly) {
      notices.push(
        `Your selection includes ${partitionCountString(
          keysFiltered.length,
          'failed and missing',
        )}.`,
      );
    }
    return notices.join(' ');
  })();

  return (
    <>
      <div data-testid={testId('choose-partitions-dialog')}>
        {hiddenPartitionCount > 0 && !hiddenPartitionsNoticeDismissed ? (
          <HiddenPartitionsNotice
            hiddenCount={hiddenPartitionCount}
            onShowAll={() => onDateFilterChange(null)}
            onDismiss={() => setHiddenPartitionsNoticeDismissed(true)}
          />
        ) : null}
        <Warnings
          displayedPartitionDefinition={displayedPartitionDefinition}
          launchAsBackfill={launchAsBackfill}
          includeMissingUpstream={includeMissingUpstream}
          upstreamAssetKeys={upstreamAssetKeys}
          selections={selections}
          setSelections={setSelections}
        />
        {target.type === 'pureAll' ? (
          <ToggleableSection
            isInitiallyOpen={true}
            title={
              <Box flex={{direction: 'row', justifyContent: 'space-between'}}>
                <Heading size={14} weight={600}>
                  Partition selection
                </Heading>
                <span>All partitions</span>
              </Box>
            }
          >
            <Box
              padding={{vertical: 12, horizontal: 20}}
              data-testid={testId('pure-all-partitions-only')}
            >
              <Alert
                key="alert"
                intent="info"
                title="The root assets of this selection have different partition definitions. To backfill a specific partition or partition range, select a subset of the assets."
              />
            </Box>
          </ToggleableSection>
        ) : (
          <ToggleableSection
            isInitiallyOpen={true}
            title={
              <Box flex={{direction: 'row', justifyContent: 'space-between'}}>
                <Heading size={14} weight={600}>
                  Partition selection
                </Heading>
                {target.type === 'pureWithAnchorAsset' ? (
                  <span /> // we won't know until runtime
                ) : (
                  <span>{partitionCountString(keysFiltered.length)}</span>
                )}
              </Box>
            }
          >
            {target.type === 'pureWithAnchorAsset' && (
              <Box
                flex={{alignItems: 'center', gap: 8}}
                padding={{top: 12, horizontal: 20}}
                data-testid={testId('anchor-asset-label')}
              >
                <Icon name="asset" />
                <Heading size={14} weight={600}>
                  {displayNameForAssetKey(target.anchorAssetKey)}
                </Heading>
              </Box>
            )}
            <DimensionRangeWizards
              repoAddress={repoAddress}
              refetch={refetch}
              selections={selections}
              setSelections={setSelections}
              displayedHealth={displayedHealth}
              displayedPartitionDefinition={displayedPartitionDefinition}
              dateFilter={dateFilter}
              onDateFilterChange={onDateFilterChange}
            />
          </ToggleableSection>
        )}
        <ToggleableSection
          title={
            <Box flex={{direction: 'row', justifyContent: 'space-between'}}>
              <Heading size={14} weight={600}>
                Tags
              </Heading>
              <span>{tags.length} tags</span>
            </Box>
          }
          isInitiallyOpen={false}
        >
          <Box padding={{vertical: 16, horizontal: 20}} flex={{direction: 'column', gap: 12}}>
            <TagEditor
              tagsFromSession={tags}
              onChange={setTags}
              open={tagEditorOpen}
              onRequestClose={() => setTagEditorOpen(false)}
            />
            <div>Tags will be applied to all backfill runs</div>
            {tags.length ? (
              <TagContainer
                tagsFromSession={tags}
                onRequestEdit={() => setTagEditorOpen(true)}
                actions={[
                  {
                    label: 'Remove',
                    onClick: (tag) => {
                      setTags(tags.filter((t) => t.key !== tag.key));
                    },
                  },
                ]}
              />
            ) : null}
            <div>
              <Button onClick={() => setTagEditorOpen(true)}>
                {`${tags.length ? 'Edit' : 'Add'} tags`}
              </Button>
            </div>
          </Box>
        </ToggleableSection>
        <ToggleableSection
          title={
            <Box flex={{direction: 'row', justifyContent: 'space-between'}}>
              <Heading size={14} weight={600}>
                Config
              </Heading>
              {savedConfig && <span>Config saved</span>}
            </Box>
          }
          isInitiallyOpen={false}
        >
          <Box padding={{vertical: 16, horizontal: 20}} flex={{direction: 'column', gap: 12}}>
            <div>Config will be applied to all backfill runs</div>
            <div>
              <Button onClick={() => setLaunchpadOpen(true)}>Add config</Button>
            </div>
            {savedConfig && (
              <Box padding={{vertical: 12, horizontal: 16}} background={Colors.backgroundLight()}>
                <StyledRawCodeMirror
                  value={savedConfig.runConfigYaml}
                  options={{
                    lineNumbers: true,
                    readOnly: true,
                    mode: 'yaml',
                  }}
                />
              </Box>
            )}
          </Box>
        </ToggleableSection>
        {(target.type === 'job' || launchAsBackfill) && (
          <ToggleableSection
            isInitiallyOpen={true}
            title={
              <Heading size={14} weight={600} data-testid={testId('backfill-options')}>
                Options
              </Heading>
            }
          >
            <Box padding={{vertical: 16, horizontal: 20}} flex={{direction: 'column', gap: 12}}>
              {!isNamedJob && (
                <Checkbox
                  data-testid={testId('include-upstream-checkbox')}
                  label="Include missing upstream dependencies"
                  checked={includeMissingUpstream}
                  onChange={() => setUpstreamRequested((value) => !value)}
                />
              )}
              {target.type === 'job' && (
                <Checkbox
                  data-testid={testId('missing-only-checkbox')}
                  label="Backfill only failed and missing partitions within selection"
                  checked={missingFailedOnly}
                  disabled={launchWithRangesAsTags}
                  onChange={() => setMissingFailedOnly(!missingFailedOnly)}
                />
              )}
              {target.type === 'job' && showSingleRunBackfillToggle ? (
                <RadioContainer>
                  <Heading size={14} weight={600}>
                    Launch as…
                  </Heading>
                  <RadioGroup
                    value={
                      canLaunchWithRangesAsTags && launchWithRangesAsTags ? 'single' : 'multiple'
                    }
                    onValueChange={(v) => setLaunchWithRangesAsTags(v === 'single')}
                    disabled={!canLaunchWithRangesAsTags || includeMissingUpstream}
                  >
                    <Radio value="single" data-testid={testId('ranges-as-tags-true-radio')}>
                      <Box flex={{direction: 'row', alignItems: 'center', gap: 8}}>
                        <span>Single run</span>
                        <Tooltip
                          placement="top-start"
                          content={
                            <div style={{maxWidth: 300}}>
                              This option requires that your assets are written to operate on a
                              partition key range via context.asset_partition_key_range_for_output
                              or context.asset_partitions_time_window_for_output.
                            </div>
                          }
                        >
                          <Icon name="info" color={Colors.accentGray()} />
                        </Tooltip>
                      </Box>
                    </Radio>
                    <Radio value="multiple" data-testid={testId('ranges-as-tags-false-radio')}>
                      Multiple runs (One per selected partition)
                    </Radio>
                  </RadioGroup>
                </RadioContainer>
              ) : null}
            </Box>
          </ToggleableSection>
        )}
      </div>

      <BackfillPreviewDialog
        assets={assets}
        keysFiltered={keysFiltered}
        allPartitions={target.type === 'pureAll'}
        includeMissingUpstream={includeMissingUpstream}
        isOpen={previewOpen}
        setOpen={setPreviewOpen}
      />

      <BackfillLaunchpad
        repoAddress={repoAddress}
        assetJobName={
          assets[0]?.jobNames.find((name) => name.startsWith(__ASSET_JOB_PREFIX)) ||
          __ASSET_JOB_PREFIX
        }
        assetKeys={assets.map((asset) => asset.assetKey)}
        open={launchpadOpen}
        setOpen={setLaunchpadOpen}
        onSaveConfig={(config: LaunchpadConfig) => {
          setSavedConfig(config);
          setLaunchpadOpen(false);
        }}
        savedConfig={savedConfig}
      />

      {previewNotice && (
        <PartitionSelectionNotice
          onShowPreview={hasPartitionSelection ? () => setPreviewOpen(true) : undefined}
          text={previewNotice}
        />
      )}

      <DialogFooter
        topBorder={!previewNotice}
        left={
          'assetKeys' in target &&
          target.assetKeys && <RunningBackfillsNotice assetSelection={target.assetKeys} />
        }
      >
        <Button intent="none" onClick={() => setOpen(false)}>
          Cancel
        </Button>
        {launchButton()}
      </DialogFooter>
    </>
  );
};

const UpstreamUnavailableWarning = ({
  includeMissingUpstream,
  upstreamAssetKeys,
  selections,
  setSelections,
}: {
  upstreamAssetKeys: AssetKey[];
  selections: PartitionDimensionSelection[];
  setSelections: (next: PartitionDimensionSelection[]) => void;
  includeMissingUpstream: boolean;
}) => {
  // We want to warn if an immediately upstream asset 1) has the same partitioning and
  // 2) is missing materializations for keys in `allSelected`. We only offer this feature
  // for single-dimensional partitioned assets because it's difficult to express the
  // unavailable partitions in the multi-dimensional case and our "two range inputs" won't
  // allow us to remove missing individual pairs.
  const upstreamAssetHealth = usePartitionHealthData(upstreamAssetKeys);
  if (upstreamAssetHealth.length === 0) {
    return null;
  }

  const upstreamUnavailable = (singleDimensionKey: string) =>
    upstreamAssetHealth.some((a) => {
      // If the key is not undefined, it's present in the partition key space of the asset
      const state = a.dimensions.length ? a.stateForKey([singleDimensionKey]) : null;
      return state === AssetPartitionStatus.FAILED || state === AssetPartitionStatus.MISSING;
    });

  const upstreamUnavailableSpans =
    selections.length === 1
      ? // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
        assembleIntoSpans(selections[0]!.selectedKeys, upstreamUnavailable).filter(
          (s) => s.status === true,
        )
      : [];

  if (upstreamUnavailableSpans.length === 0) {
    return null;
  }

  if (includeMissingUpstream) {
    return (
      <Alert
        intent="info"
        title="Upstream data missing"
        description="Preview the backfill to see which upstream partitions Dagster will add or which dependencies cannot be scheduled."
      />
    );
  }

  const onRemoveUpstreamUnavailable = () => {
    if (selections.length > 1) {
      throw new Error('Assertion failed, this feature is only available for 1 dimensional assets');
    }
    // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
    const selection = selections[0]!;
    setSelections([
      {...selection, selectedKeys: reject(selection.selectedKeys, upstreamUnavailable)},
    ]);
  };

  return (
    <Alert
      intent="warning"
      title="Upstream data missing"
      description={
        <>
          {upstreamUnavailableSpans
            // eslint-disable-next-line @typescript-eslint/no-non-null-assertion
            .map((span) => stringForSpan(span, selections[0]!.selectedKeys))
            .join(', ')}
          {
            ' cannot be materialized because upstream materializations are not available. Consider materializing upstream assets or '
          }
          <ButtonLink underline="always" onClick={onRemoveUpstreamUnavailable}>
            remove these partitions
          </ButtonLink>
          {` to avoid failures.`}
        </>
      }
    />
  );
};

export const LAUNCH_ASSET_WARNINGS_QUERY = gql`
  query LaunchAssetWarningsQuery($upstreamAssetKeys: [AssetKeyInput!]!) {
    assetNodes(assetKeys: $upstreamAssetKeys) {
      id
      isMaterializable
      assetKey {
        path
      }
      partitionDefinition {
        description
        dimensionTypes {
          __typename
          name
          dynamicPartitionsDefinitionName
        }
      }
    }
    instance {
      id
      ...DaemonNotRunningAlertInstanceFragment
      ...UsingDefaultLauncherAlertInstanceFragment
    }
  }

  ${DAEMON_NOT_RUNNING_ALERT_INSTANCE_FRAGMENT}
  ${USING_DEFAULT_LAUNCHER_ALERT_INSTANCE_FRAGMENT}
`;

const Warnings = ({
  includeMissingUpstream,
  launchAsBackfill,
  upstreamAssetKeys,
  selections,
  setSelections,
  displayedPartitionDefinition,
}: {
  launchAsBackfill: boolean;
  includeMissingUpstream: boolean;
  upstreamAssetKeys: AssetKey[];
  selections: PartitionDimensionSelection[];
  setSelections: (next: PartitionDimensionSelection[]) => void;
  displayedPartitionDefinition?: PartitionDefinitionForLaunchAssetFragment | null;
}) => {
  const warningsResult = useQuery<LaunchAssetWarningsQuery, LaunchAssetWarningsQueryVariables>(
    LAUNCH_ASSET_WARNINGS_QUERY,
    {variables: {upstreamAssetKeys}, blocking: false},
  );

  const instance = warningsResult.data?.instance;
  const upstreamAssets = warningsResult.data?.assetNodes;
  const upstreamAssetKeysSamePartitioning = useMemo(
    () =>
      (upstreamAssets || [])
        .filter(
          (a) =>
            a.isMaterializable &&
            a.partitionDefinition &&
            displayedPartitionDefinition &&
            partitionDefinitionsEqual(a.partitionDefinition, displayedPartitionDefinition),
        )
        .map((a) => a.assetKey),
    [upstreamAssets, displayedPartitionDefinition],
  );

  const alerts = [
    UpstreamUnavailableWarning({
      includeMissingUpstream,
      upstreamAssetKeys: upstreamAssetKeysSamePartitioning,
      selections,
      setSelections,
    }),
    instance && launchAsBackfill && !isBackfillDaemonHealthy(instance) && DaemonNotRunningAlert(),
    instance && launchAsBackfill && UsingDefaultLauncherAlert({instance}),
  ]
    .filter((a) => !!a)
    .map((a, index) => <Box key={index}>{a}</Box>);

  if (!instance || !alerts.length) {
    return null;
  }

  return (
    <ToggleableSection
      background={Colors.backgroundYellow()}
      isInitiallyOpen={alerts.length > 0}
      title={
        <Box
          flex={{direction: 'row', justifyContent: 'space-between', alignItems: 'center'}}
          style={{color: Colors.textYellow()}}
        >
          <Box flex={{alignItems: 'center', gap: 12}}>
            <Icon name="warning" color={Colors.textYellow()} />
            <Heading size={14} weight={600}>
              Warnings
            </Heading>
          </Box>
          <span>{alerts.length > 1 ? `${alerts.length} warnings` : `1 warning`}</span>
        </Box>
      }
    >
      <Box flex={{direction: 'column', gap: 16}} padding={{vertical: 12, horizontal: 20}}>
        {alerts}
      </Box>
    </ToggleableSection>
  );
};

const HiddenPartitionsNotice = ({
  hiddenCount,
  onShowAll,
  onDismiss,
}: {
  hiddenCount: number;
  onShowAll: () => void;
  onDismiss: () => void;
}) => {
  return (
    <Box padding={{horizontal: 16, top: 16}} data-testid={testId('hidden-partitions-notice')}>
      <Alert
        intent="info"
        title={`Showing the last ${RECENT_PARTITIONS_DAYS} days`}
        description={
          <>
            {`${partitionCountString(hiddenCount, 'older')} are outside this range and won't be included. `}
            <ButtonLink
              underline="always"
              onClick={onShowAll}
              data-testid={testId('show-all-partitions-link')}
            >
              Show all partitions
            </ButtonLink>
          </>
        }
        onClose={onDismiss}
      />
    </Box>
  );
};

const PartitionSelectionNotice = ({
  text,
  onShowPreview,
}: {
  text: string;
  onShowPreview?: () => void;
}) => {
  return (
    <Box padding={{horizontal: 16, top: 16, bottom: 8}} style={{position: 'relative'}} border="top">
      <Alert intent="info" title={<Box style={{marginRight: 100}}>{text}</Box>} />
      <div style={{position: 'absolute', top: 20, right: 24, zIndex: 4}}>
        <Button
          data-testid={testId('backfill-preview-button')}
          intent="none"
          disabled={!onShowPreview}
          onClick={onShowPreview}
        >
          Preview
        </Button>
      </div>
    </Box>
  );
};
