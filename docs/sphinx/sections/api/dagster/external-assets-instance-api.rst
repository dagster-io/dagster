############################
External assets instance API
############################

As Dagster doesn't control scheduling or materializing `external assets <https://docs.dagster.io/guides/build/assets/external-assets>`_, it's up to you to keep their metadata updated. The APIs in this reference can be used to keep external assets updated in Dagster.

*******************************
Choose REST or the instance API
*******************************

Use the REST API when the code that reports the event runs outside your Dagster deployment: an Airflow task, a cron job, a webhook handler, or a script on another machine. It sends the event to your Dagster webserver or Dagster+ deployment via the REST API, and that deployment records it.

Use the instance API, :py:func:`DagsterInstance.report_runless_asset_event`, only when your code can load the Dagster instance of your deployment, such as code that runs inside your deployment, for example in an op or a sensor.

To report a materialization via the REST API, see `Report an external materialization via the REST API <https://docs.dagster.io/api/rest-api#report-an-asset-materialization>`_.

************
Instance API
************

External asset events can be recorded using :py:func:`DagsterInstance.report_runless_asset_event` on :py:class:`DagsterInstance`.

**Example:** Reporting an asset materialization:

.. code-block:: python

    from dagster import DagsterInstance, AssetMaterialization, AssetKey

    instance = DagsterInstance.get()
    instance.report_runless_asset_event(AssetMaterialization(AssetKey("example_asset")))

**Example:** Reporting an asset check evaluation:

.. code-block:: python

    from dagster import DagsterInstance, AssetCheckEvaluation, AssetKey

    instance = DagsterInstance.get()
    instance.report_runless_asset_event(
      AssetCheckEvaluation(
        asset_key=AssetKey("example_asset"),
        check_name="example_check",
        passed=True
      )
    )


********
REST API
********

Refer to the `External assets REST API reference <https://docs.dagster.io/api/rest-api>`_ for information and examples on the available APIs.