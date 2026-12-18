---
title: Dagster & dlt (Component)
sidebar_label: dlt
sidebar_position: 1
description: The dagster-dlt library provides a DltLoadCollectionComponent, which can be used to represent a collection of dlt sources and pipelines as assets in Dagster.
tags: [dagster-supported, etl, component]
source: https://github.com/dagster-io/dagster/tree/master/python_modules/libraries/dagster-dlt
pypi: https://pypi.org/project/dagster-dlt/
sidebar_custom_props:
  componentAvailable: true
  logo: images/integrations/dlthub.jpeg
partnerlink: https://dlthub.com/
canonicalUrl: '/integrations/libraries/dlt'
slug: '/integrations/libraries/dlt'
---

The [dagster-dlt](/integrations/libraries/dlt/dagster-dlt) library provides a `DltLoadCollectionComponent` which can be used to easily represent a collection of dlt sources and pipelines as assets in Dagster.

## Step 1: Prepare a Dagster project

To begin, you'll need a Dagster project. You can use an [existing components-ready project](/guides/build/projects/moving-to-components/migrating-project) or create a new one:

<CliInvocationExample path="docs_snippets/docs_snippets/guides/components/integrations/dlt-component/1-scaffold-project.txt" />

Activate the project virtual environment:

<Tabs>
   <TabItem value="macos-linux" label="macOS/Linux">
      ```shell
      source ../.venv/bin/activate
      ```

   </TabItem>
   <TabItem value="windows" label="Windows">
      ```shell
      ..\.venv\Scripts\activate
      ```

   </TabItem>
</Tabs>

Finally, add the `dagster-dlt` library to the project:

<CliInvocationExample path="docs_snippets/docs_snippets/guides/components/integrations/dlt-component/2-add-dlt.txt" />

## Step 2: Scaffold a dlt component definition

Now that you have a Dagster project, you can scaffold a dlt component definition. You may optionally provide the source and destination types, which will pull in the appropriate dlt source:

<CliInvocationExample path="docs_snippets/docs_snippets/guides/components/integrations/dlt-component/3-scaffold-dlt-component.txt" />

The `dg scaffold defs` call runs `dlt init` to copy the dlt verified source into your project, then generates a basic `defs.yaml` file and a `loads.py` file:

<CliInvocationExample path="docs_snippets/docs_snippets/guides/components/integrations/dlt-component/4-tree.txt" />

:::note

`dlt init` prints next steps for a standalone dlt project, which you can ignore: the scaffolder removes the example pipeline script, `requirements.txt`, `.gitignore`, and `.dlt` directory that `dlt init` creates. The scaffolder also doesn't install the destination's dependencies, so add them to your project yourself:

<CliInvocationExample contents='uv add "dlt[snowflake]"' />

:::

The `loads.py` file contains a skeleton dlt source and pipeline which are referenced by Dagster, but can also be run directly using dlt:

<CodeExample
  path="docs_snippets/docs_snippets/guides/components/integrations/dlt-component/5-loads.py"
  title="my_project/defs/github_snowflake_ingest/loads.py"
  language="python"
/>

Each of these sources and pipelines are referenced by a fully scoped Python identifier in the `defs.yaml` file, pairing them into a set of loads:

<CodeExample
  path="docs_snippets/docs_snippets/guides/components/integrations/dlt-component/6-defs.yaml"
  title="my_project/defs/github_snowflake_ingest/defs.yaml"
  language="yaml"
/>

## Step 3: Configure dlt loads

Next, you can fill in the template `loads.py` file with your own dlt sources and pipelines:

<CodeExample
  path="docs_snippets/docs_snippets/guides/components/integrations/dlt-component/7-customized-loads.py"
  title="my_project/defs/github_snowflake_ingest/loads.py"
  language="python"
/>

<CodeExample
  path="docs_snippets/docs_snippets/guides/components/integrations/dlt-component/8-customized-defs.yaml"
  title="my_project/defs/github_snowflake_ingest/defs.yaml"
  language="yaml"
/>

The GitHub source reads its access token when `github_stargazers(...)` is called, which happens whenever Dagster loads your definitions. Before running any `dg` command that loads definitions, set the token in your shell, or loading will fail with an error about a missing `access_token`:

<CliInvocationExample contents="export SOURCES__GITHUB__ACCESS_TOKEN=<your-github-token>" />

[Provide credentials with environment variables](#provide-credentials-with-environment-variables) below covers the destination credentials and Dagster+.

You can use `dg list defs` to list the assets produced by the load:

<WideContent maxSize={1100}>
  <CliInvocationExample path="docs_snippets/docs_snippets/guides/components/integrations/dlt-component/9-list-defs.txt" />
</WideContent>

The load produces one asset, `dlthub_stargazers/stargazers`, for the table it writes to the destination. Its key is the pipeline's `dataset_name` followed by the table name. The other entry, `github_stargazers_stargazers`, is a non-executable stub that Dagster creates for the asset's upstream dependency, which represents the source data.

### Provide credentials with environment variables

dlt can read secrets from `.dlt/secrets.toml`, vault providers, or environment variables. **We recommend environment variables:** Dagster+ manages them per deployment and per scope, so there is no secrets file to ship with your code. If your project contains a `.dlt/secrets.toml` file (for example, from running `dlt init` yourself rather than through the scaffolder), don't commit or deploy it.

dlt maps each config value to an environment variable by joining its section path with double underscores, in uppercase. For the GitHub source and Snowflake destination used here:

```bash title=".env"
SOURCES__GITHUB__ACCESS_TOKEN=""
DESTINATION__SNOWFLAKE__CREDENTIALS__DATABASE=""
DESTINATION__SNOWFLAKE__CREDENTIALS__PASSWORD=""
DESTINATION__SNOWFLAKE__CREDENTIALS__USERNAME=""
DESTINATION__SNOWFLAKE__CREDENTIALS__HOST=""
DESTINATION__SNOWFLAKE__CREDENTIALS__WAREHOUSE=""
DESTINATION__SNOWFLAKE__CREDENTIALS__ROLE=""
```

Locally, `dg` commands load these from your project's `.env` file, and `dg list envs` shows which are set. To use them in Dagster+, add them as [Dagster+ environment variables](/deployment/dagster-plus/management/environment-variables), for example from your local `.env`:

```bash
dg plus create env SOURCES__GITHUB__ACCESS_TOKEN --from-local-env
```

See [dlt's Secrets and Configs](https://dlthub.com/docs/general-usage/credentials/configuration) documentation for the full naming rules.

## Step 4: Customize Dagster assets

Properties of the assets emitted by each load can be customized in the `defs.yaml` file using the `translation` key:

<CodeExample
  path="docs_snippets/docs_snippets/guides/components/integrations/dlt-component/10-customized-defs.yaml"
  title="my_project/defs/github_snowflake_ingest/defs.yaml"
  language="yaml"
/>

<WideContent maxSize={1100}>
  <CliInvocationExample path="docs_snippets/docs_snippets/guides/components/integrations/dlt-component/11-list-defs.txt" />
</WideContent>

The dlt resource and pipeline are available in templates as `resource` (a `DltResource`) and `pipeline` (a `Pipeline`), and can be used for dynamic customization:

<CodeExample
  path="docs_snippets/docs_snippets/guides/components/integrations/dlt-component/12-customized-defs.yaml"
  title="my_project/defs/github_snowflake_ingest/defs.yaml"
  language="yaml"
/>

The metadata appears on each asset's page in the Dagster UI.

## Step 5: Run the loads

To run a load, materialize its assets with `dg launch`:

<CliInvocationExample contents="dg launch --assets dlthub_stargazers/stargazers" />

The run fails unless dlt can find credentials for the destination. See the [dlt Snowflake destination documentation](https://dlthub.com/docs/dlt-ecosystem/destinations/snowflake) for the settings it reads.
