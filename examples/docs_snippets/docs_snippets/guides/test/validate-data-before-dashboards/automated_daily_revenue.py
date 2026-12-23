import dagster as dg

# highlight-start
publish_condition = (
    dg.AutomationCondition.eager()
    & dg.AutomationCondition.all_deps_blocking_checks_passed()
)
# highlight-end


@dg.asset(
    deps=["curated_orders"],
    # highlight-next-line
    automation_condition=publish_condition,
)
def daily_revenue() -> None:
    # Keep the existing function body
    ...
