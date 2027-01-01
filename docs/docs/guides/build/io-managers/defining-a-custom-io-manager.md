---
description: If you have specific requirements for where and how your ouputs should be stored and retrieved, you can define a custom I/O managers in Dagster by extending the IOManager or ConfigurableIOManager class. 
sidebar_position: 100
title: Defining a custom I/O manager
---

import ScaffoldResource from '@site/docs/partials/\_ScaffoldResource.md';

<ScaffoldResource />

If you have specific requirements for where and how your outputs should be stored and retrieved, you can define a custom I/O manager. This boils down to implementing two functions: one that stores outputs and one that loads inputs.

To define an I/O manager, extend the <PyObject section="io-managers" module="dagster" object="IOManager" /> class. Often, you will want to extend the <PyObject section="io-managers" module="dagster" object="ConfigurableIOManager"/> class (which subclasses `IOManager`) to attach a config schema to your I/O manager.

Here, we define a simple I/O manager that reads and writes CSV values to the filesystem. It takes an optional prefix path through config.

<CodeExample path="docs_snippets/docs_snippets/guides/build/io_management/custom_io_manager.py" startAfter="start_io_manager_marker" endBefore="end_io_manager_marker" title="src/<project_name>/defs/resources.py" />

The provided `context` argument for `handle_output` is an <PyObject section="io-managers" module="dagster" object="OutputContext" />. The provided `context` argument for `load_input` is an <PyObject section="io-managers" module="dagster" object="InputContext" />. The linked API documentation lists all the fields that are available on these objects.

### Accessing asset metadata \{#accessing-metadata}

I/O managers frequently need information about the asset they're storing or loading, such as the name of the destination table. You can attach this information to the asset and read it back from the context using [definition metadata](/guides/build/assets/metadata-and-tags#definition-time-metadata):

- In `handle_output`, the definition metadata of the asset being stored is available on `context.definition_metadata`.
- In `load_input`, the definition metadata of the *upstream* asset being loaded is available on `context.upstream_output.definition_metadata`. (`context.definition_metadata` in `load_input` refers only to metadata declared on the downstream <PyObject section="assets" module="dagster" object="AssetIn" /> or <PyObject section="ops" module="dagster" object="In" />, not the upstream asset.)

<CodeExample path="docs_snippets/docs_snippets/guides/build/io_management/custom_io_manager.py" startAfter="start_read_definition_metadata_marker" endBefore="end_read_definition_metadata_marker" title="src/<project_name>/defs/resources.py" />

:::note

Only [definition metadata](/guides/build/assets/metadata-and-tags#definition-time-metadata) is available inside an I/O manager. Metadata attached with `MaterializeResult(metadata=...)` or `Output(metadata=...)`, known as [runtime metadata](/guides/build/assets/metadata-and-tags#runtime-metadata), is recorded to the event log as part of the materialization event. It is not persisted or loaded by the I/O manager, and `context.upstream_output.output_metadata` returns an empty dictionary when accessed from an `InputContext`.

:::

### Using an I/O manager factory

If your I/O manager is more complex, or needs to manage internal state, it may make sense to split out the I/O manager definition from its configuration. In this case, you can use <PyObject section="io-managers" module="dagster" object="ConfigurableIOManagerFactory"/>, which specifies config schema and implements a factory function that takes the config and returns an I/O manager.

In this case, we implement a stateful I/O manager which maintains a cache:

<CodeExample path="docs_snippets/docs_snippets/guides/build/io_management/custom_io_manager.py" startAfter="start_io_manager_factory_marker" endBefore="end_io_manager_factory_marker" title="src/<project_name>/defs/resources.py" />

### Defining Pythonic I/O managers

Pythonic I/O managers are defined as subclasses of <PyObject section="io-managers" module="dagster" object="ConfigurableIOManager"/>, and similarly to [Pythonic resources](/guides/build/external-resources) specify any configuration fields as attributes. Each subclass must implement a `handle_output` and `load_input` method, which are called by Dagster at runtime to handle the storing and loading of data.

<CodeExample path="docs_snippets/docs_snippets/guides/build/external_resources/pythonic_resources.py" startAfter="start_new_io_manager" endBefore="end_new_io_manager" dedent="4" title="src/<project_name>/defs/resources.py" />

### Handling partitioned assets

I/O managers can be written to handle [partitioned](/guides/build/partitions-and-backfills/partitioning-assets) assets. For a partitioned asset, each invocation of `handle_output` will (over)write a single partition, and each invocation of `load_input` will load one or more partitions. When the I/O manager is backed by a filesystem or object store, then each partition will typically correspond to a file or object. When it's backed by a database, then each partition will typically correspond to a range of rows in a table that fall within a particular window.

The default I/O manager has support for loading a partitioned upstream asset for a downstream asset with matching partitions out of the box (see the section below for loading multiple partitions). The <PyObject section="io-managers" module="dagster" object="UPathIOManager" /> can be used to handle partitions in custom filesystem-based I/O managers.

To handle partitions in an custom I/O manager, you'll need to determine which partition you're dealing with when you're storing an output or loading an input. For this, <PyObject section="io-managers" module="dagster" object="OutputContext" /> and <PyObject section="io-managers" module="dagster" object="InputContext" /> have a `asset_partition_key` property:

<CodeExample path="docs_snippets/docs_snippets/guides/build/io_management/custom_io_manager.py" startAfter="start_partitioned_marker" endBefore="end_partitioned_marker" title="src/<project_name>/defs/resources.py" />

If you're working with time window partitions, you can also use the `asset_partitions_time_window` property, which will return a <PyObject section="partitions" module="dagster" object="TimeWindow" /> object.

#### Handling partition mappings

import ScaffoldAsset from '@site/docs/partials/\_ScaffoldAsset.md';

<ScaffoldAsset />

A single partition of one asset might depend on a range of partitions of an upstream asset.

The default I/O manager has support for loading multiple upstream partitions. In this case, the downstream asset should use `Dict[str, ...]` (or leave it blank) type for the upstream `DagsterType`. Here is an example of loading multiple upstream partitions using the default partition mapping:

<CodeExample path="docs_snippets/docs_snippets/guides/build/io_management/loading_multiple_upstream_partitions.py" title="src/<project_name>/defs/assets.py" />

The `upstream_asset` becomes a mapping from partition keys to partition values. This is a property of the default I/O manager or any I/O manager inheriting from the <PyObject section="io-managers" module="dagster" object="UPathIOManager" />.

A <PyObject section="partitions" module="dagster" object="PartitionMapping" /> can be provided to <PyObject section="assets" module="dagster" object="AssetIn" /> to configure the mapped upstream partitions.

When writing a custom I/O manager for loading multiple upstream partitions, the mapped keys can be accessed using <PyObject section="io-managers" module="dagster" object="InputContext" method="asset_partition_keys" displayText="InputContext.asset_partition_keys" />, <PyObject section="io-managers" module="dagster" object="InputContext" method="asset_partition_key_range" displayText="InputContext.asset_partition_key_range"/>, or <PyObject section="io-managers" module="dagster" object="InputContext" method="asset_partitions_time_window" displayText="InputContext.asset_partition_keys"/>.

### Testing a partitioned asset I/O manager

Use two partition keys for the same asset to catch accidental overwrites. This example models a one-to-one partition mapping. It passes the output context for the first partition to the input after writing both partitions.

```python
import dagster as dg


class PartitionStore(dg.IOManager):
    def __init__(self):
        self.values = {}

    def handle_output(self, context, obj):
        self.values[context.asset_key, context.partition_key] = obj

    def load_input(self, context):
        upstream = context.upstream_output
        return self.values[upstream.asset_key, context.partition_key]


def test_partition_store():
    store = PartitionStore()
    key = dg.AssetKey(["sales", "orders"])
    first = dg.build_output_context(asset_key=key, partition_key="2024-01-01")
    second = dg.build_output_context(asset_key=key, partition_key="2024-01-02")
    store.handle_output(first, 11)
    store.handle_output(second, 22)
    context = dg.build_input_context(upstream_output=first, partition_key="2024-01-01")
    assert store.load_input(context) == 11
```

For mappings where one input spans multiple upstream partitions, the run's partition key alone doesn't identify all the data to load.

### Writing a per-input I/O manager

In some cases you may find that you need to load an input in a way other than the `load_input` function of the corresponding output's I/O manager. For example, let's say Team A has an op that returns an output as a Pandas DataFrame and specifies an I/O manager that knows how to store and load Pandas DataFrames. Your team is interested in using this output for a new op, but you are required to use PySpark to analyze the data. Unfortunately, you don't have permission to modify Team A's I/O manager to support this case. Instead, you can specify an input manager on your op that will override some of the behavior of Team A's I/O manager.

Since the method for loading an input is directly affected by the way the corresponding output was stored, we recommend defining your input managers as subclasses of existing I/O managers and just updating the `load_input` method. In this example, we load an input as a NumPy array rather than a Pandas DataFrame by writing the following:

<CodeExample path="docs_snippets/docs_snippets/guides/build/io_management/input_managers.py" startAfter="start_plain_input_manager" endBefore="end_plain_input_manager" title="src/<project_name>/defs/assets.py" />

This may quickly run into issues if the owner of `PandasIOManager` changes the path at which they store outputs. We recommend splitting out path defining logic (or other computations shared by `handle_output` and `load_input`) into new methods that are called when needed.

<CodeExample path="docs_snippets/docs_snippets/guides/build/io_management/input_managers.py" startAfter="start_better_input_manager" endBefore="end_better_input_manager" title="src/<project_name>/defs/assets.py" />
