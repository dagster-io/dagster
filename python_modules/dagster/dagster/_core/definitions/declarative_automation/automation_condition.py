import datetime
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence, Set
from functools import cached_property
from typing import TYPE_CHECKING, Generic, TypeAlias, TypeVar, Union, cast, overload

from dagster_shared.serdes.serdes import is_whitelisted_for_serdes_object
from typing_extensions import Self

import dagster._check as check
from dagster._annotations import (
    beta,
    hidden_param,
    only_allow_hidden_params_in_kwargs,
    preview,
    public,
)
from dagster._core.asset_graph_view.entity_subset import EntitySubset
from dagster._core.asset_graph_view.serializable_entity_subset import SerializableEntitySubset
from dagster._core.asset_graph_view.timing_metadata import TimingMetadata
from dagster._core.definitions.asset_key import (
    AssetCheckKey,
    AssetKey,
    AssetOrCheckKey,
    CoercibleToAssetKey,
    EntityKey,
    T_EntityKey,
)
from dagster._core.definitions.declarative_automation.serialized_objects import (
    AssetSubsetWithMetadata,
    AutomationConditionCursor,
    AutomationConditionEvaluation,
    AutomationConditionNodeCursor,
    AutomationConditionNodeSnapshot,
    AutomationConditionSnapshot,
    OperatorType,
    get_serializable_candidate_subset,
    get_serializable_true_subset,
)
from dagster._core.definitions.freshness import FreshnessState
from dagster._core.definitions.partitions.subset import (
    AllPartitionsSubset,
    TimeWindowPartitionsSubset,
)
from dagster._record import copy, record
from dagster._time import get_current_timestamp
from dagster._utils.schedules import is_valid_cron_schedule
from dagster._utils.security import non_secure_md5_hash_str
from dagster._utils.warnings import disable_dagster_warnings

if TYPE_CHECKING:
    from dagster._core.definitions.auto_materialize_policy import AutoMaterializePolicy
    from dagster._core.definitions.declarative_automation.automation_context import (
        AutomationContext,
    )
    from dagster._core.definitions.declarative_automation.operators import AndAutomationCondition
    from dagster._core.definitions.declarative_automation.operators.check_operators import (
        ChecksAutomationCondition,
    )
    from dagster._core.definitions.declarative_automation.operators.dep_operators import (
        BaseDepsAutomationCondition,
        DepsAutomationCondition,
    )
    from dagster._core.definitions.declarative_automation.operators.job_operators import (
        JobRootAssetsAutomationCondition,
    )
    from dagster._core.definitions.declarative_automation.operators.since_operator import (
        SinceCondition,
    )


T_AutomationCondition = TypeVar("T_AutomationCondition", bound="AutomationCondition")


@public
class AutomationCondition(ABC, Generic[T_EntityKey]):
    """An AutomationCondition represents a condition of an asset that impacts whether it should be
    automatically executed. For example, you can have a condition which becomes true whenever the
    code version of the asset is changed, or whenever an upstream dependency is updated.

    .. code-block:: python

        from dagster import AutomationCondition, asset

        @asset(automation_condition=AutomationCondition.on_cron("0 0 * * *"))
        def my_asset(): ...

    AutomationConditions may be combined together into expressions using a variety of operators.

    .. code-block:: python

        from dagster import AssetSelection, AutomationCondition, asset

        # any dependencies from the "important" group are missing
        any_important_deps_missing = AutomationCondition.any_deps_match(
            AutomationCondition.missing(),
        ).allow(AssetSelection.groups("important"))

        # there is a new code version for this asset since the last time it was requested
        new_code_version = AutomationCondition.code_version_changed().since(
            AutomationCondition.newly_requested()
        )

        # there is a new code version and no important dependencies are missing
        my_condition = new_code_version & ~any_important_deps_missing

        @asset(automation_condition=my_condition)
        def my_asset(): ...

    """

    @property
    def requires_cursor(self) -> bool:
        return True

    @property
    def children(self) -> Sequence["AutomationCondition"]:
        return []

    @property
    def description(self) -> str:
        """Human-readable description of when this condition is true."""
        return ""

    @property
    def name(self) -> str:
        """Formal name of this specific condition, generally aligning with its static constructor."""
        return self.__class__.__name__

    @property
    def operator_type(self) -> OperatorType:
        return "identity"

    def get_label(self) -> str | None:
        return None

    def get_node_snapshot(self, unique_id: str) -> AutomationConditionNodeSnapshot:
        """Returns a snapshot of this condition that can be used for serialization."""
        return AutomationConditionNodeSnapshot(
            class_name=self.__class__.__name__,
            description=self.description,
            unique_id=unique_id,
            label=self.get_label(),
            name=self.name,
            operator_type=self.operator_type,
        )

    def get_snapshot(
        self, *, parent_unique_id: str | None = None, index: int | None = None
    ) -> AutomationConditionSnapshot:
        """Returns a serializable snapshot of the entire AutomationCondition tree."""
        unique_id = self.get_node_unique_id(
            parent_unique_id=parent_unique_id, index=index, target_key=None
        )
        node_snapshot = self.get_node_snapshot(unique_id)
        children = [
            child.get_snapshot(parent_unique_id=unique_id, index=i)
            for (i, child) in enumerate(self.children)
        ]
        return AutomationConditionSnapshot(node_snapshot=node_snapshot, children=children)

    def get_node_unique_id(
        self,
        *,
        parent_unique_id: str | None,
        index: int | None,
        target_key: EntityKey | None,
    ) -> str:
        """Returns a unique identifier for this condition within the broader condition tree."""
        return non_secure_md5_hash_str(f"{parent_unique_id}{index}{self.name}".encode())

    def get_backcompat_node_unique_ids(
        self,
        *,
        parent_unique_id: str | None = None,
        index: int | None = None,
        target_key: EntityKey | None = None,
    ) -> Sequence[str]:
        """Used for backwards compatibility when condition unique id logic changes."""
        return []

    def get_node_unique_ids(
        self,
        *,
        parent_unique_ids: Sequence[str | None],
        child_indices: Sequence[int | None],
        target_key: EntityKey | None,
    ) -> Sequence[str]:
        unique_ids = []
        for parent_unique_id in parent_unique_ids:
            for child_index in child_indices:
                unique_ids.extend(
                    [
                        self.get_node_unique_id(
                            parent_unique_id=parent_unique_id,
                            index=child_index,
                            target_key=target_key,
                        ),
                        *self.get_backcompat_node_unique_ids(
                            parent_unique_id=parent_unique_id,
                            index=child_index,
                            target_key=target_key,
                        ),
                    ]
                )
        return unique_ids

    def get_unique_id(
        self, *, parent_node_unique_id: str | None = None, index: int | None = None
    ) -> str:
        """Returns a unique identifier for the entire subtree."""
        node_unique_id = self.get_node_unique_id(
            parent_unique_id=parent_node_unique_id, index=index, target_key=None
        )
        child_unique_ids = [
            child.get_unique_id(parent_node_unique_id=node_unique_id, index=i)
            for i, child in enumerate(self.children)
        ]
        return non_secure_md5_hash_str("".join([node_unique_id, *child_unique_ids]).encode())

    def __hash__(self) -> int:
        return hash(self.get_unique_id())

    @property
    def has_rule_condition(self) -> bool:
        from dagster._core.definitions.declarative_automation.legacy import RuleCondition

        if isinstance(self, RuleCondition):
            return True
        return any(child.has_rule_condition for child in self.children)

    @property
    def is_serializable(self) -> bool:
        if not is_whitelisted_for_serdes_object(self):
            return False
        return all(child.is_serializable for child in self.children)

    def as_auto_materialize_policy(self) -> "AutoMaterializePolicy":
        """Returns an AutoMaterializePolicy which contains this condition."""
        from dagster._core.definitions.auto_materialize_policy import AutoMaterializePolicy

        with disable_dagster_warnings():
            return AutoMaterializePolicy.from_automation_condition(self)

    @abstractmethod
    def evaluate(
        self, context: "AutomationContext[T_EntityKey]"
    ) -> "AutomationResult[T_EntityKey]":
        raise NotImplementedError()

    # A condition that can evaluate asset-or-check keys can evaluate anything a condition
    # scoped to asset keys (or to check keys) can, so mixing the two scopes in a boolean
    # expression is fine, and the result takes the narrower scope. The type parameter is
    # invariant, so type checkers cannot derive this; the mixed-scope cases are spelled
    # out as overloads instead.
    @overload
    def __and__(
        self: "AutomationCondition[AssetOrCheckKey]", other: "AutomationCondition[AssetKey]"
    ) -> "AndAutomationCondition[AssetKey]": ...

    @overload
    def __and__(
        self: "AutomationCondition[AssetKey]", other: "AutomationCondition[AssetOrCheckKey]"
    ) -> "AndAutomationCondition[AssetKey]": ...

    @overload
    def __and__(
        self: "AutomationCondition[AssetOrCheckKey]", other: "AutomationCondition[AssetCheckKey]"
    ) -> "AndAutomationCondition[AssetCheckKey]": ...

    @overload
    def __and__(
        self: "AutomationCondition[AssetCheckKey]", other: "AutomationCondition[AssetOrCheckKey]"
    ) -> "AndAutomationCondition[AssetCheckKey]": ...

    @overload
    def __and__(
        self, other: "AutomationCondition[T_EntityKey]"
    ) -> "AndAutomationCondition[T_EntityKey]": ...

    def __and__(self, other):
        from dagster._core.definitions.declarative_automation.operators import (
            AndAutomationCondition,
        )

        # Consolidate any unlabeled `AndAutomationCondition`s together.
        return AndAutomationCondition(
            operands=[
                *(
                    self.operands
                    if isinstance(self, AndAutomationCondition) and self.label is None
                    else (self,)
                ),
                *(
                    other.operands
                    if isinstance(other, AndAutomationCondition) and other.label is None
                    else (other,)
                ),
            ]
        )

    # see the note on __and__ for why the mixed-scope overloads exist
    @overload
    def __or__(
        self: "AutomationCondition[AssetOrCheckKey]", other: "AutomationCondition[AssetKey]"
    ) -> "BuiltinAutomationCondition[AssetKey]": ...
    @overload
    def __or__(
        self: "AutomationCondition[AssetKey]", other: "AutomationCondition[AssetOrCheckKey]"
    ) -> "BuiltinAutomationCondition[AssetKey]": ...
    @overload
    def __or__(
        self: "AutomationCondition[AssetOrCheckKey]", other: "AutomationCondition[AssetCheckKey]"
    ) -> "BuiltinAutomationCondition[AssetCheckKey]": ...
    @overload
    def __or__(
        self: "AutomationCondition[AssetCheckKey]", other: "AutomationCondition[AssetOrCheckKey]"
    ) -> "BuiltinAutomationCondition[AssetCheckKey]": ...
    @overload
    def __or__(
        self, other: "AutomationCondition[T_EntityKey]"
    ) -> "BuiltinAutomationCondition[T_EntityKey]": ...
    def __or__(self, other):
        from dagster._core.definitions.declarative_automation.operators import OrAutomationCondition

        # Consolidate any unlabeled `OrAutomationCondition`s together.
        return OrAutomationCondition(
            operands=[
                *(
                    self.operands
                    if isinstance(self, OrAutomationCondition) and self.label is None
                    else (self,)
                ),
                *(
                    other.operands
                    if isinstance(other, OrAutomationCondition) and other.label is None
                    else (other,)
                ),
            ]
        )

    def __invert__(self) -> "BuiltinAutomationCondition[T_EntityKey]":
        from dagster._core.definitions.declarative_automation.operators import (
            NotAutomationCondition,
        )

        return NotAutomationCondition(operand=self)

    # see the note on __and__ for why the mixed-scope overloads exist
    @overload
    def since(
        self: "AutomationCondition[AssetOrCheckKey]",
        reset_condition: "AutomationCondition[AssetKey]",
    ) -> "SinceCondition[AssetKey]": ...
    @overload
    def since(
        self: "AutomationCondition[AssetKey]",
        reset_condition: "AutomationCondition[AssetOrCheckKey]",
    ) -> "SinceCondition[AssetKey]": ...
    @overload
    def since(
        self: "AutomationCondition[AssetOrCheckKey]",
        reset_condition: "AutomationCondition[AssetCheckKey]",
    ) -> "SinceCondition[AssetCheckKey]": ...
    @overload
    def since(
        self: "AutomationCondition[AssetCheckKey]",
        reset_condition: "AutomationCondition[AssetOrCheckKey]",
    ) -> "SinceCondition[AssetCheckKey]": ...
    @overload
    def since(
        self, reset_condition: "AutomationCondition[T_EntityKey]"
    ) -> "SinceCondition[T_EntityKey]": ...
    def since(self, reset_condition):
        """Returns an AutomationCondition that is true if this condition has ever been
        true since the last time the reset condition became true.
        """
        from dagster._core.definitions.declarative_automation.operators import SinceCondition

        return SinceCondition(trigger_condition=self, reset_condition=reset_condition)

    def newly_true(self) -> "BuiltinAutomationCondition[T_EntityKey]":
        """Returns an AutomationCondition that is true only on the tick that this condition goes
        from false to true for a given target.
        """
        from dagster._core.definitions.declarative_automation.operators import NewlyTrueCondition

        return NewlyTrueCondition(operand=self)

    def since_last_handled(
        self: "AutomationCondition[AssetOrCheckKey]",
    ) -> "BuiltinAutomationCondition[AssetOrCheckKey]":
        """Returns an AutomationCondition that is true if this condition has become true since the
        target was last requested or updated, and since the last time this target's condition was modified.
        """
        with disable_dagster_warnings():
            return self.since(
                (
                    AutomationCondition.newly_requested()
                    | AutomationCondition.newly_updated()
                    | AutomationCondition.initial_evaluation()
                ).with_label("handled")
            )

    @public
    def replace(
        self, old: Union["AutomationCondition", str], new: T_AutomationCondition
    ) -> Self | T_AutomationCondition:
        """Replaces all instances of ``old`` across any sub-conditions with ``new``.

        If ``old`` is a string, then conditions with a label or name matching
        that string will be replaced.

        Args:
            old (Union[AutomationCondition, str]): The condition to replace.
            new (AutomationCondition): The condition to replace with.
        """
        return new if old in [self, self.name, self.get_label()] else self

    @public
    @staticmethod
    def asset_matches(
        key: "CoercibleToAssetKey",
        condition: "AssetScopedAutomationCondition",
    ) -> "BuiltinAutomationCondition[T_EntityKey]":
        """Returns an AutomationCondition that is true if this condition is true for the given key."""
        from dagster._core.definitions.declarative_automation.operators import (
            EntityMatchesCondition,
        )

        asset_key = AssetKey.from_coercible(key)
        return EntityMatchesCondition(key=asset_key, operand=_narrow_to_asset_scope(condition))

    @public
    @staticmethod
    def any_deps_match(
        condition: "AutomationCondition",
    ) -> "DepsAutomationCondition[AssetOrCheckKey]":
        """Returns an AutomationCondition that is true for a if at least one partition
        of the any of the target's dependencies evaluate to True for the given condition.

        Args:
            condition (AutomationCondition): The AutomationCondition that will be evaluated against
                this target's dependencies.
        """
        from dagster._core.definitions.declarative_automation.operators import AnyDepsCondition

        return AnyDepsCondition(operand=condition)

    @public
    @staticmethod
    def all_deps_match(
        condition: "AutomationCondition",
    ) -> "DepsAutomationCondition[AssetOrCheckKey]":
        """Returns an AutomationCondition that is true for a if at least one partition
        of the all of the target's dependencies evaluate to True for the given condition.

        Args:
            condition (AutomationCondition): The AutomationCondition that will be evaluated against
                this target's dependencies.
        """
        from dagster._core.definitions.declarative_automation.operators import AllDepsCondition

        return AllDepsCondition(operand=condition)

    @public
    @staticmethod
    def any_checks_match(
        condition: "CheckScopedAutomationCondition",
        blocking_only: bool = False,
    ) -> "ChecksAutomationCondition":
        """Returns an AutomationCondition that is true for if at least one of the target's
        checks evaluate to True for the given condition.

        Args:
            condition (AutomationCondition): The AutomationCondition that will be evaluated against
                this asset's checks.
            blocking_only (bool): Determines if this condition will only be evaluated against blocking
                checks. Defaults to False.
        """
        from dagster._core.definitions.declarative_automation.operators import AnyChecksCondition

        return AnyChecksCondition(
            operand=_narrow_to_check_scope(condition), blocking_only=blocking_only
        )

    @public
    @staticmethod
    def all_checks_match(
        condition: "CheckScopedAutomationCondition",
        blocking_only: bool = False,
    ) -> "ChecksAutomationCondition":
        """Returns an AutomationCondition that is true for an asset partition if all of its checks
        evaluate to True for the given condition.

        Args:
            condition (AutomationCondition): The AutomationCondition that will be evaluated against
                this asset's checks.
            blocking_only (bool): Determines if this condition will only be evaluated against blocking
                checks. Defaults to False.
        """
        from dagster._core.definitions.declarative_automation.operators import AllChecksCondition

        return AllChecksCondition(
            operand=_narrow_to_check_scope(condition), blocking_only=blocking_only
        )

    @public
    @preview
    @staticmethod
    def any_job_root_assets_match(
        condition: "AssetScopedAutomationCondition",
    ) -> "JobRootAssetsAutomationCondition":
        """Returns an AutomationCondition that is true for a job if at least one of its root
        assets evaluates to True for the given condition.

        Only the job's root assets (those with no in-job parents) are evaluated; downstream
        assets are inferred via lookahead.

        Args:
            condition (AutomationCondition): The AutomationCondition that will be evaluated
                against this job's assets.
        """
        from dagster._core.definitions.declarative_automation.operators.job_operators import (
            AnyJobRootAssetsMatchCondition,
        )

        label = condition.get_label() or condition.name
        return AnyJobRootAssetsMatchCondition(operand=_narrow_to_asset_scope(condition)).with_label(
            f"any_job_root_assets_match({label})"
        )

    @public
    @preview
    @staticmethod
    def all_job_root_assets_match(
        condition: "AssetScopedAutomationCondition",
    ) -> "JobRootAssetsAutomationCondition":
        """Returns an AutomationCondition that is true for a job if all of its root assets
        evaluate to True for the given condition.

        Only the job's root assets (those with no in-job parents) are evaluated; downstream
        assets are inferred via lookahead.

        Args:
            condition (AutomationCondition): The AutomationCondition that will be evaluated
                against this job's assets.
        """
        from dagster._core.definitions.declarative_automation.operators.job_operators import (
            AllJobRootAssetsMatchCondition,
        )

        label = condition.get_label() or condition.name
        return AllJobRootAssetsMatchCondition(operand=_narrow_to_asset_scope(condition)).with_label(
            f"all_job_root_assets_match({label})"
        )

    @public
    @staticmethod
    def missing() -> "BuiltinAutomationCondition[AssetOrCheckKey]":
        """Returns an AutomationCondition that is true if the target has not been executed."""
        from dagster._core.definitions.declarative_automation.operands import (
            MissingAutomationCondition,
        )

        return MissingAutomationCondition()

    @public
    @staticmethod
    def run_in_progress() -> "BuiltinAutomationCondition[AssetOrCheckKey]":
        """Returns an AutomationCondition that is true if the target is part of an in-progress run
        that has not yet executed it.
        """
        from dagster._core.definitions.declarative_automation.operands import (
            RunInProgressAutomationCondition,
        )

        return RunInProgressAutomationCondition()

    @public
    @staticmethod
    def backfill_in_progress() -> "BuiltinAutomationCondition[AssetOrCheckKey]":
        """Returns an AutomationCondition that is true if the target is part of an in-progress backfill
        that has not yet executed it.
        """
        from dagster._core.definitions.declarative_automation.operands import (
            BackfillInProgressAutomationCondition,
        )

        return BackfillInProgressAutomationCondition()

    @public
    @staticmethod
    def execution_failed() -> "BuiltinAutomationCondition[AssetOrCheckKey]":
        """Returns an AutomationCondition that is true if the latest execution of the target failed."""
        from dagster._core.definitions.declarative_automation.operands import (
            ExecutionFailedAutomationCondition,
        )

        return ExecutionFailedAutomationCondition()

    @public
    @staticmethod
    def in_progress() -> "BuiltinAutomationCondition[AssetOrCheckKey]":
        """Returns an AutomationCondition that is true for an asset partition if it is part of an
        in-progress run or backfill that has not yet executed it.
        """
        return (
            AutomationCondition.run_in_progress() | AutomationCondition.backfill_in_progress()
        ).with_label("in_progress")

    @public
    @staticmethod
    def check_passed() -> "BuiltinAutomationCondition[AssetCheckKey]":
        """Returns an AutomationCondition that is true for an asset check if it has evaluated against
        the latest materialization of an asset and passed.
        """
        from dagster._core.definitions.declarative_automation.operands import CheckResultCondition

        return CheckResultCondition(passed=True)

    @public
    @staticmethod
    def check_failed() -> "BuiltinAutomationCondition[AssetCheckKey]":
        """Returns an AutomationCondition that is true for an asset check if it has evaluated against
        the latest materialization of an asset and failed.
        """
        from dagster._core.definitions.declarative_automation.operands import CheckResultCondition

        return CheckResultCondition(passed=False)

    @public
    @staticmethod
    def initial_evaluation() -> "BuiltinAutomationCondition[AssetOrCheckKey]":
        """Returns an AutomationCondition that is true on the first evaluation of the expression."""
        from dagster._core.definitions.declarative_automation.operands import (
            InitialEvaluationCondition,
        )

        return InitialEvaluationCondition()

    @public
    @staticmethod
    def in_latest_time_window(
        lookback_delta: datetime.timedelta | None = None,
    ) -> "BuiltinAutomationCondition[AssetOrCheckKey]":
        """Returns an AutomationCondition that is true when the target it is within the latest
        time window.

        Args:
            lookback_delta (Optional, datetime.timedelta): If provided, the condition will
                return all partitions within the provided delta of the end of the latest time window.
                For example, if this is used on a daily-partitioned asset with a lookback_delta of
                48 hours, this will return the latest two partitions.
        """
        from dagster._core.definitions.declarative_automation.operands import (
            InLatestTimeWindowCondition,
        )

        return InLatestTimeWindowCondition.from_lookback_delta(lookback_delta)

    @public
    @staticmethod
    def will_be_requested() -> "BuiltinAutomationCondition[AssetOrCheckKey]":
        """Returns an AutomationCondition that is true if the target will be requested this tick."""
        from dagster._core.definitions.declarative_automation.operands import (
            WillBeRequestedCondition,
        )

        return WillBeRequestedCondition()

    @public
    @staticmethod
    def newly_updated() -> "BuiltinAutomationCondition[AssetOrCheckKey]":
        """Returns an AutomationCondition that is true if the target has been updated since the previous tick."""
        from dagster._core.definitions.declarative_automation.operands import NewlyUpdatedCondition

        return NewlyUpdatedCondition()

    @staticmethod
    def executed_with_root_target() -> "BuiltinAutomationCondition[AssetOrCheckKey]":
        """Returns an AutomationCondition that is true if the latest run that updated the target also executed
        with the root key that the global condition is applied to.
        """
        from dagster._core.definitions.declarative_automation.operands import (
            LatestRunExecutedWithRootTargetCondition,
        )

        return LatestRunExecutedWithRootTargetCondition()

    @staticmethod
    def executed_with_tags(
        *,
        tag_keys: Set[str] | None = None,
        tag_values: Mapping[str, str] | None = None,
    ) -> "BuiltinAutomationCondition[AssetOrCheckKey]":
        """Returns an AutomationCondition that is true if the latest run that updated the target was
        launched from the declarative automation system.

        Args:
            tag_keys (Optional[AbstractSet[str]]): If provided, the condition will only be true if the
                latest run that updated the target was launched with all of the provided tags.
            tag_values (Optional[Mapping[str, str]]): If provided, the condition will only be true if the
                latest run that updated the target was launched with all of the provided values for the
                specified keys.
        """
        from dagster._core.definitions.declarative_automation.operands import (
            LatestRunExecutedWithTagsCondition,
        )

        return LatestRunExecutedWithTagsCondition(tag_keys=tag_keys, tag_values=tag_values)

    @staticmethod
    def all_new_updates_have_run_tags(
        *,
        tag_keys: Set[str] | None = None,
        tag_values: Mapping[str, str] | None = None,
    ) -> "BuiltinAutomationCondition[AssetKey]":
        """Returns an AutomationCondition that is true if all new materializations since the
        previous tick were executed in runs with the provided tags. Can be used to prevent
        certain run tags from triggering downstream declarative automation conditions - for
        example, `AutomationCondition.newly_updated() &~ AutomationCondition.all_new_updates_have_run_tags(tag_keys={"exclude_tag"})`
        will prevent any runs with the tag `exclude_tag` from triggering the condition.

        Args:
            tag_keys (Optional[AbstractSet[str]]): If provided, the condition will only be true if
                all new materializations since the previous tick were executed in runs with
                all of the provided tags.
            tag_values (Optional[Mapping[str, str]]): If provided, the condition will only be true if the
                all new materializations since the previous tick were executed in runs with
                all of the provided values for the specified keys.
        """
        from dagster._core.definitions.declarative_automation.operands import (
            AllNewUpdatesHaveRunTagsCondition,
        )

        return AllNewUpdatesHaveRunTagsCondition(tag_keys=tag_keys, tag_values=tag_values)

    @staticmethod
    def any_new_update_has_run_tags(
        *,
        tag_keys: Set[str] | None = None,
        tag_values: Mapping[str, str] | None = None,
    ) -> "BuiltinAutomationCondition[AssetKey]":
        """Returns an AutomationCondition that is true if any new materializations since the
        previous tick were executed in runs with the provided tags. Can be used to only allow
        certain run tags to trigger downstream declarative automation conditions - for example,
        `AutomationCondition.newly_updated() & AutomationCondition.any_new_update_has_run_tags(tag_keys={"include_tag"})`
        will only trigger for the partitions that were executed in runs with the tag `include_tag`.

        Args:
            tag_keys (Optional[AbstractSet[str]]): If provided, the condition will only be true if
                any new materializations since the previous tick were executed in runs with
                all of the provided tags.
            tag_values (Optional[Mapping[str, str]]): If provided, the condition will only be true if the
                any new materializations since the previous tick were executed in runs with
                all of the provided values for the specified keys.
        """
        from dagster._core.definitions.declarative_automation.operands import (
            AnyNewUpdateHasRunTagsCondition,
        )

        return AnyNewUpdateHasRunTagsCondition(tag_keys=tag_keys, tag_values=tag_values)

    @public
    @staticmethod
    def newly_requested() -> "BuiltinAutomationCondition[AssetOrCheckKey]":
        """Returns an AutomationCondition that is true if the target was requested on the previous tick."""
        from dagster._core.definitions.declarative_automation.operands import (
            NewlyRequestedCondition,
        )

        return NewlyRequestedCondition()

    @public
    @staticmethod
    def code_version_changed() -> "BuiltinAutomationCondition[AssetKey]":
        """Returns an AutomationCondition that is true if the target's code version has been changed
        since the previous tick.
        """
        from dagster._core.definitions.declarative_automation.operands.operands import (
            CodeVersionChangedCondition,
        )

        return CodeVersionChangedCondition()

    @public
    @staticmethod
    def data_version_changed() -> "BuiltinAutomationCondition[AssetKey]":
        """Returns an AutomationCondition that is true if the target's data version has been changed
        since the previous tick.
        """
        from dagster._core.definitions.declarative_automation.operands.operands import (
            DataVersionChangedCondition,
        )

        return DataVersionChangedCondition()

    @public
    @staticmethod
    def cron_tick_passed(
        cron_schedule: str, cron_timezone: str = "UTC"
    ) -> "BuiltinAutomationCondition[T_EntityKey]":
        """Returns an AutomationCondition that is whenever a cron tick of the provided schedule is passed."""
        from dagster._core.definitions.declarative_automation.operands import (
            CronTickPassedCondition,
        )

        check.param_invariant(
            is_valid_cron_schedule(cron_schedule),
            "cron_schedule",
            f"Invalid cron schedule: {cron_schedule}",
        )
        return CronTickPassedCondition(cron_schedule=cron_schedule, cron_timezone=cron_timezone)

    @public
    @staticmethod
    def freshness_passed() -> "BuiltinAutomationCondition[AssetKey]":
        """Returns an AutomationCondition that is true if the target's freshness is PASS."""
        from dagster._core.definitions.declarative_automation.operands import (
            FreshnessResultCondition,
        )

        return FreshnessResultCondition(state=FreshnessState.PASS).with_label("freshness_passed")

    @public
    @staticmethod
    def freshness_warned() -> "BuiltinAutomationCondition[AssetKey]":
        """Returns an AutomationCondition that is true if the target's freshness is WARN."""
        from dagster._core.definitions.declarative_automation.operands import (
            FreshnessResultCondition,
        )

        return FreshnessResultCondition(state=FreshnessState.WARN).with_label("freshness_warned")

    @public
    @staticmethod
    def freshness_failed() -> "BuiltinAutomationCondition[AssetKey]":
        """Returns an AutomationCondition that is true if the target's freshness is FAIL."""
        from dagster._core.definitions.declarative_automation.operands import (
            FreshnessResultCondition,
        )

        return FreshnessResultCondition(state=FreshnessState.FAIL).with_label("freshness_failed")

    @public
    @staticmethod
    def newly_missing() -> "BuiltinAutomationCondition[AssetOrCheckKey]":
        """Returns an AutomationCondition that is true on the tick that the target becomes missing."""
        return AutomationCondition.missing().newly_true().with_label("newly_missing")

    @public
    @staticmethod
    def any_deps_updated() -> "DepsAutomationCondition[AssetOrCheckKey]":
        """Returns an AutomationCondition that is true if the target has at least one dependency
        that has updated since the previous tick, or will be requested on this tick.

        Will ignore parent updates if the run that updated the parent also plans to update
        the asset or check that this condition is applied to.
        """
        return AutomationCondition.any_deps_match(
            (
                AutomationCondition.newly_updated()
                # executed_with_root_target is fairly expensive on a per-partition basis,
                # but newly_updated is bounded in the number of partitions that might be
                # updated on a single tick
                & ~AutomationCondition.executed_with_root_target()
            ).with_label("newly_updated_without_root")
            | AutomationCondition.will_be_requested()
        ).with_label("any_deps_updated")

    @public
    @staticmethod
    def any_deps_missing() -> "DepsAutomationCondition[AssetOrCheckKey]":
        """Returns an AutomationCondition that is true if the target has at least one dependency
        that is missing, and will not be requested on this tick.
        """
        return AutomationCondition.any_deps_match(
            AutomationCondition.missing() & ~AutomationCondition.will_be_requested()
        ).with_label("any_deps_missing")

    @public
    @staticmethod
    def any_deps_required_but_nonexistent() -> "BaseDepsAutomationCondition[AssetOrCheckKey]":
        """Returns an AutomationCondition that is true for any partition of the target which
        requires at least one upstream partition key that does not exist in the upstream
        PartitionsDefinition.

        This commonly occurs when an upstream asset uses a time-based PartitionsDefinition with
        an end_offset, meaning the latest downstream partitions map onto upstream partitions
        which have not yet come into existence. Such partitions are invisible to conditions
        such as `AutomationCondition.any_deps_missing()`, as they cannot be represented in a
        subset of the upstream PartitionsDefinition.

        Dependencies with a PartitionMapping that sets
        `allow_nonexistent_upstream_partitions=True` are never considered to have required but
        nonexistent parent partitions.

        Selections passed to `.allow()` / `.ignore()` are applied to the target's direct
        parents; virtual dependency resolution has no effect on this condition.

        This condition can only detect nonexistent partitions which the dependency's
        PartitionMapping reports. TimeWindowPartitionMappings with positive offsets currently
        clamp future windows to the upstream's existing range before that report is computed,
        so those dependencies are not detected (see issue #26935).
        """
        from dagster._core.definitions.declarative_automation.operators import (
            AnyDepsRequiredButNonexistentCondition,
        )

        return AnyDepsRequiredButNonexistentCondition().with_label(
            "any_deps_required_but_nonexistent"
        )

    @public
    @staticmethod
    def any_deps_in_progress() -> "DepsAutomationCondition[AssetOrCheckKey]":
        """Returns an AutomationCondition that is true if the target has at least one dependency
        that is in progress.
        """
        return AutomationCondition.any_deps_match(AutomationCondition.in_progress()).with_label(
            "any_deps_in_progress"
        )

    @public
    @staticmethod
    def all_deps_blocking_checks_passed() -> "DepsAutomationCondition[AssetOrCheckKey]":
        """Returns an AutomationCondition that is true for any partition where all upstream
        blocking checks have passed, or will be requested on this tick.

        In-tick requests are allowed to enable creating runs that target both a parent with
        blocking checks and a child. Even though the checks have not currently passed, if
        they fail within the run, the run machinery will prevent the child from being
        materialized.
        """
        return AutomationCondition.all_deps_match(
            AutomationCondition.all_checks_match(
                AutomationCondition.check_passed() | AutomationCondition.will_be_requested(),
                blocking_only=True,
            ).with_label("all_blocking_checks_passed")
        ).with_label("all_deps_blocking_checks_passed")

    @public
    @staticmethod
    def all_deps_updated_since_cron(
        cron_schedule: str, cron_timezone: str = "UTC"
    ) -> "DepsAutomationCondition[AssetOrCheckKey]":
        """Returns an AutomatonCondition that is true if all of the target's dependencies have
        updated since the latest tick of the provided cron schedule.
        """
        return AutomationCondition.all_deps_match(
            AutomationCondition.newly_updated().since(
                AutomationCondition.cron_tick_passed(cron_schedule, cron_timezone)
            )
            | AutomationCondition.will_be_requested()
        ).with_label(f"all_deps_updated_since_cron({cron_schedule}, {cron_timezone})")

    @public
    @staticmethod
    def eager() -> "AndAutomationCondition[AssetOrCheckKey]":
        """Returns an AutomationCondition which will cause a target to be executed if any of
        its dependencies update, and will execute missing partitions if they become missing
        after this condition is applied to the target.

        This will not execute targets that have any missing or in progress dependencies, or
        are currently in progress.

        For time partitioned assets, only the latest time partition will be considered.
        """
        return (
            AutomationCondition.in_latest_time_window()
            & (
                AutomationCondition.newly_missing() | AutomationCondition.any_deps_updated()
            ).since_last_handled()
            & ~AutomationCondition.any_deps_missing()
            & ~AutomationCondition.any_deps_in_progress()
            & ~AutomationCondition.in_progress()
        ).with_label("eager")

    @public
    @staticmethod
    def on_cron(
        cron_schedule: str, cron_timezone: str = "UTC"
    ) -> "AndAutomationCondition[AssetOrCheckKey]":
        """Returns an AutomationCondition which will cause a target to be executed on a given
        cron schedule, after all of its dependencies have been updated since the latest
        tick of that cron schedule.

        For time partitioned assets, only the latest time partition will be considered.
        """
        return (
            AutomationCondition.in_latest_time_window()
            & AutomationCondition.cron_tick_passed(
                cron_schedule, cron_timezone
            ).since_last_handled()
            & AutomationCondition.all_deps_updated_since_cron(cron_schedule, cron_timezone)
        ).with_label(f"on_cron({cron_schedule}, {cron_timezone})")

    @public
    @staticmethod
    def on_missing() -> "AndAutomationCondition[AssetOrCheckKey]":
        """Returns an AutomationCondition which will execute partitions of the target that
        are added after this condition is applied to the asset.

        This will not execute targets that have any missing dependencies.

        For time partitioned assets, only the latest time partition will be considered.
        """
        return (
            AutomationCondition.in_latest_time_window()
            & (
                AutomationCondition.missing()
                .newly_true()
                .since_last_handled()
                .with_label("missing_since_last_handled")
            )
            & ~AutomationCondition.any_deps_missing()
        ).with_label("on_missing")

    @public
    @beta
    @staticmethod
    def any_downstream_conditions() -> "BuiltinAutomationCondition[AssetKey]":
        """Returns an AutomationCondition which represents the union of all distinct downstream conditions."""
        from dagster._core.definitions.declarative_automation.operators import (
            AnyDownstreamConditionsCondition,
        )

        return AnyDownstreamConditionsCondition()


# The type parameter of an AutomationCondition records which entity keys it can evaluate.
# These aliases name the sets of labels accepted where an asset-scoped (or check-scoped)
# condition is required. `AutomationCondition[AssetOrCheckKey]` can evaluate a strict
# superset of the keys that `AutomationCondition[AssetKey]` can, but the type parameter is
# invariant (it appears in both argument and return positions), so type checkers treat the
# two as unrelated and both must be listed explicitly.
AssetScopedAutomationCondition: TypeAlias = (
    AutomationCondition[AssetKey] | AutomationCondition[AssetOrCheckKey]
)
CheckScopedAutomationCondition: TypeAlias = (
    AutomationCondition[AssetCheckKey] | AutomationCondition[AssetOrCheckKey]
)


def _narrow_to_asset_scope(
    condition: AssetScopedAutomationCondition,
) -> AutomationCondition[AssetKey]:
    """A condition that can evaluate any asset-or-check key can evaluate any asset key, so
    narrowing its key domain is always safe. Type checkers cannot derive this on their own
    (see the note on AssetScopedAutomationCondition), so it is asserted once, here.
    """
    return cast("AutomationCondition[AssetKey]", condition)


def _narrow_to_check_scope(
    condition: CheckScopedAutomationCondition,
) -> AutomationCondition[AssetCheckKey]:
    """See _narrow_to_asset_scope; this is the asset-check analogue."""
    return cast("AutomationCondition[AssetCheckKey]", condition)


@record
class BuiltinAutomationCondition(AutomationCondition[T_EntityKey]):
    """Base class for AutomationConditions provided by the core dagster framework."""

    label: str | None = None

    def get_label(self) -> str | None:
        return self.label

    @public
    def with_label(self, label: str | None) -> Self:
        """Returns a copy of this AutomationCondition with a human-readable label."""
        return copy(self, label=label)

    def _get_stable_unique_id(self, target_key: EntityKey | None) -> str:
        """Returns an identifier that is stable regardless of where it exists in the broader condition tree.
        This should only be used for conditions that don't change their output based on what conditions are
        evaluated before them (i.e. they explicitly set their candidate subset to the entire subset).
        """
        child_ids = [
            child.get_node_unique_id(
                parent_unique_id=None,
                index=i,
                target_key=target_key,
            )
            for i, child in enumerate(self.children)
        ]
        parts = [self.name, *child_ids, target_key.to_user_string() if target_key else ""]
        return non_secure_md5_hash_str("".join(parts).encode())


@public
@hidden_param(param="subsets_with_metadata", breaking_version="", emit_runtime_warning=False)
@hidden_param(param="structured_cursor", breaking_version="", emit_runtime_warning=False)
@hidden_param(param="metadata", breaking_version="", emit_runtime_warning=False)
@hidden_param(param="timing_metadata", breaking_version="", emit_runtime_warning=False)
class AutomationResult(Generic[T_EntityKey]):
    """The result of evaluating an AutomationCondition."""

    def __init__(
        self,
        context: "AutomationContext",
        true_subset: EntitySubset[T_EntityKey],
        cursor: str | None = None,
        child_results: Sequence["AutomationResult"] | None = None,
        **kwargs,
    ):
        from dagster._core.definitions.declarative_automation.automation_context import (
            AutomationContext,
        )

        self._context = check.inst_param(context, "context", AutomationContext)
        self._true_subset = check.inst_param(true_subset, "true_subset", EntitySubset)
        self._child_results = check.opt_sequence_param(
            child_results, "child_results", of_type=AutomationResult
        )

        self._start_timestamp = context.create_time.timestamp()
        self._end_timestamp = get_current_timestamp()

        # hidden_param which should only be set by legacy RuleConditions
        self._subsets_with_metadata = check.opt_sequence_param(
            kwargs.get("subsets_with_metadata"), "subsets_with_metadata", AssetSubsetWithMetadata
        )
        self._metadata = check.opt_mapping_param(
            kwargs.get("metadata"), "metadata", key_type=str, value_type=object
        )

        # in-memory-only timing metadata for timestamp-precise trigger/reset resolution
        self._timing_metadata: TimingMetadata | None = check.opt_inst_param(
            kwargs.get("timing_metadata"), "timing_metadata", TimingMetadata
        )

        # hidden_param which should only be set by builtin conditions which require high performance
        # in their serdes layer
        structured_cursor = kwargs.get("structured_cursor")
        only_allow_hidden_params_in_kwargs(AutomationResult, kwargs)

        check.param_invariant(
            not (cursor and structured_cursor),
            "structured_cursor",
            "Cannot provide both cursor and structured_cursor.",
        )
        self._extra_state = check.opt_str_param(cursor, "cursor") or structured_cursor

        # used to enable the evaluator class to modify the evaluation in some edge cases
        self._serializable_subset_override: SerializableEntitySubset | None = None

    @property
    def key(self) -> T_EntityKey:
        return self._true_subset.key

    @property
    def true_subset(self) -> EntitySubset[T_EntityKey]:
        return self._true_subset

    @property
    def timing_metadata(self) -> TimingMetadata | None:
        return self._timing_metadata

    @property
    def start_timestamp(self) -> float:
        return self._start_timestamp

    @property
    def end_timestamp(self) -> float:
        return self._end_timestamp

    @property
    def child_results(self) -> Sequence["AutomationResult"]:
        return self._child_results

    @property
    def condition(self) -> AutomationCondition:
        return self._context.condition

    @property
    def condition_unique_id(self) -> str:
        return self._context.condition_unique_ids[0]

    @cached_property
    def value_hash(self) -> str:
        """An identifier for the contents of this AutomationResult. This will be identical for
        results with identical values, allowing us to avoid storing redundant information.
        """
        components: Sequence[str] = [
            self.condition_unique_id,
            self.condition.description,
            _compute_subset_value_str(self.get_serializable_subset()),
            _compute_subset_value_str(
                self._context.candidate_subset.convert_to_serializable_subset()
            ),
            *(_compute_subset_with_metadata_value_str(swm) for swm in self._subsets_with_metadata),
            *(child_result.value_hash for child_result in self._child_results),
            *([str(sorted(frozenset(self._metadata)))] if self._metadata else []),
        ]
        return non_secure_md5_hash_str("".join(components).encode("utf-8"))

    @cached_property
    def node_cursor(self) -> AutomationConditionNodeCursor | None:
        """Cursor value storing information about this specific evaluation node, if required."""
        if not self.condition.requires_cursor:
            return None
        return AutomationConditionNodeCursor(
            true_subset=get_serializable_true_subset(self.true_subset),
            candidate_subset=get_serializable_candidate_subset(self._context.candidate_subset),
            subsets_with_metadata=self._subsets_with_metadata,
            metadata=self._metadata,
            extra_state=self._extra_state,
        )

    @cached_property
    def serializable_evaluation(self) -> AutomationConditionEvaluation:
        return AutomationConditionEvaluation(
            condition_snapshot=self.condition.get_node_snapshot(self.condition_unique_id),
            true_subset=get_serializable_true_subset(self.true_subset),
            candidate_subset=get_serializable_candidate_subset(self._context.candidate_subset),
            subsets_with_metadata=self._subsets_with_metadata,
            metadata=self._metadata,
            start_timestamp=self._start_timestamp,
            end_timestamp=self._end_timestamp,
            child_evaluations=[
                child_result.serializable_evaluation for child_result in self._child_results
            ],
        )

    def set_internal_serializable_subset_override(self, override: SerializableEntitySubset) -> None:
        """Internal method for handling edge cases in which the serializable evaluation must be
        updated after evaluation completes.
        """
        self._serializable_subset_override = override

    def get_child_node_cursors(self) -> Mapping[str, AutomationConditionNodeCursor]:
        node_cursors = {self.condition_unique_id: self.node_cursor} if self.node_cursor else {}
        for child_result in self._child_results:
            node_cursors.update(child_result.get_child_node_cursors())
        return node_cursors

    def get_new_cursor(self) -> AutomationConditionCursor:
        return AutomationConditionCursor(
            previous_requested_subset=self.serializable_evaluation.true_subset,
            effective_timestamp=self._context.evaluation_time.timestamp(),
            last_event_id=self._context.max_storage_id,
            node_cursors_by_unique_id=self.get_child_node_cursors(),
            result_value_hash=self.value_hash,
        )

    def get_serializable_subset(self) -> SerializableEntitySubset:
        return (
            self.true_subset.convert_to_serializable_subset() or self._serializable_subset_override  # ty: ignore[invalid-explicit-return]
        )

    def compute_legacy_expected_data_time(self) -> datetime.datetime | None:
        from dagster._core.definitions.freshness_based_auto_materialize import (
            get_expected_data_time_for_asset_key,
        )

        legacy_context = self._context._legacy_context  # noqa
        if legacy_context:
            return get_expected_data_time_for_asset_key(
                legacy_context, will_materialize=not self.true_subset.is_empty
            )
        return None

    def pprint(self, indent=0) -> str:
        ret = f"AutomationResult(label={self.condition.name}, description={self.condition.description}, true={self.true_subset})"
        for child in self.child_results:
            nindent = indent + 4
            ret += f"\n{' ' * nindent}{child.pprint(indent=nindent)}"
        return ret

    def __repr__(self) -> str:
        return self.pprint()


def _compute_subset_value_str(subset: SerializableEntitySubset) -> str:
    """Computes a unique string representing a given AssetSubsets. This string will be equal for
    equivalent AssetSubsets.
    """
    if isinstance(subset.value, bool):
        return str(subset.value)
    elif isinstance(subset.value, AllPartitionsSubset):
        return AllPartitionsSubset.__name__
    elif isinstance(subset.value, TimeWindowPartitionsSubset):
        return str(
            [
                (tw.start_timestamp, tw.end_timestamp)
                for tw in sorted(subset.value.included_time_windows)
            ]
        )
    else:
        return str(list(sorted(subset.subset_value.get_partition_keys())))


def _compute_subset_with_metadata_value_str(subset_with_metadata: AssetSubsetWithMetadata):
    return _compute_subset_value_str(subset_with_metadata.subset) + str(
        sorted(subset_with_metadata.frozen_metadata)
    )
