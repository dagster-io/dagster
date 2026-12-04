############################
External assets instance API
############################

As Dagster doesn't control scheduling or materializing `external assets <https://docs.dagster.io/guides/build/assets/external-assets>`_, it's up to you to keep their metadata updated. The APIs in this reference can be used to keep external assets updated in Dagster.

*******************************
Choose REST or the instance API
*******************************

Use the REST API when the code that reports the event runs outside your Dagster deployment: an Airflow task, a cron job, a webhook handler, or a script on another machine. It sends an HTTP request to your Dagster webserver or Dagster+ deployment, and that deployment records the event. If your code runs outside a Dagster+ deployment, use the REST API.

Use the instance API, :py:func:`DagsterInstance.report_runless_asset_event`, only when your code can load the same Dagster instance your deployment uses. Two examples are a script on the machine that runs an open source deployment with ``DAGSTER_HOME`` set to its instance, and code that runs inside a Dagster+ deployment, such as an op or a sensor. The event is recorded through that instance's storage. An open source instance writes to its own storage and makes no HTTP request. A Dagster+ instance forwards the event to Dagster+ over the network.

To report a materialization over HTTP, see `Report an external materialization over HTTP <https://docs.dagster.io/api/rest-api#report-an-asset-materialization>`_.

************
Instance API
************

External asset events can be recorded using :py:func:`DagsterInstance.report_runless_asset_event` on :py:class:`DagsterInstance`.

**Example:** Reporting an asset materialization:

.. code-block:: python

    from dagster import DagsterInstance, AssetMaterialization, AssetKey

    # On an open source instance, this writes to local storage and sends no HTTP request.
    instance = DagsterInstance.get()
    instance.report_runless_asset_event(AssetMaterialization(AssetKey("example_asset")))

**Example:** Reporting an asset check evaluation:

.. code-block:: python

    from dagster import DagsterInstance, AssetCheckEvaluation, AssetKey

    # On an open source instance, this writes to local storage and sends no HTTP request.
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