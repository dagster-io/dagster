---
title: Managing state in CI/CD
description: Learn how to refresh and manage component state in production deployments using the dg CLI.
sidebar_position: 200
---

This guide explains how to refresh state for both Local Filesystem and Versioned State Storage strategies while deploying your Dagster project.

:::tip Dagster+ users

If you're using Dagster+, the `dg scaffold github-actions` command will generate a GitHub Actions workflow that automatically refreshes state for all `StateBackedComponents` in your project.

:::

## Before you run `dg utils refresh-defs-state`

State refresh is driven by a single command — `dg utils refresh-defs-state` — which operates on one Dagster project at a time. A project is the directory containing your `pyproject.toml` (with `[tool.dg.project]`) or `dg.toml`. Run the command from inside that directory.

`workspace.yaml` plays no role in state refresh. The refresh command does not consume it and has no notion of a multi-location workspace. If your repo contains multiple code locations, each is its own project — run the command once per project, inside that project's directory. Each project's refresh is independent and only affects the state for its own components.

### Prerequisites

- Your project installed locally into a Python environment (`uv sync`, `pip install -e .`, or equivalent). Installing only the integration libraries (e.g. `dagster-fivetran`) is not enough; the full project must be importable so that components can be loaded and their `write_state_to_path()` methods can run.
- `dg` (from the `dagster-dg-cli` package) installed in that same environment.
- **Only if any component uses `VERSIONED_STATE_STORAGE`:** `DAGSTER_HOME` set to a directory containing a `dagster.yaml` configured with `defs_state_storage`, plus cloud credentials available to the environment.

:::note `uv run` is a convenience prefix

The examples below invoke the command as `uv run dg utils refresh-defs-state`. The `uv run` prefix simply ensures `dg` executes inside your project's virtualenv. If `dg` is already on `PATH` from an activated virtualenv (for example, after `pip install -e .`), `dg utils refresh-defs-state` works identically without the prefix.

:::

## OSS deployments

For OSS deployments, run the state refresh command in your CI/CD pipeline (GitHub Actions, GitLab CI, etc.) before building your deployment artifacts. The refreshed state must travel with the artifact (for `LOCAL_FILESYSTEM`) or be written to your configured backend (for `VERSIONED_STATE_STORAGE`).

### Basic steps

1. **Install your project** into a Python environment (`uv sync`, `pip install -e .`, or equivalent), and make sure `dg` is installed there too.
2. **Navigate to your project:** `cd path/to/your/project`
3. **Run refresh command:** `uv run dg utils refresh-defs-state` (or just `dg utils refresh-defs-state` if `dg` is already on `PATH`).

#### Example: GitHub Actions workflow

```yaml
- name: Install uv
  run: python -m pip install uv
  
- name: Refresh component state
  run: |
    cd path/to/your/project
    uv run dg utils refresh-defs-state
  shell: bash
  
- name: Build Docker image
  run: docker build -t my-dagster-image .
```

### Making the instance available (Versioned state storage)

If you're using Versioned State Storage, your refresh command needs access to your Dagster instance configuration.

#### Requirements

- Set the `DAGSTER_HOME` environment variable to point to a valid `dagster.yaml` file
- The `dagster.yaml` must be configured with your `defs_state_storage` backend
- Your environment must have credentials to access the storage backend (S3, GCS, etc.)

For more information on configuring state storage, see [Configuring versioned state storage](/guides/build/components/state-backed-components/configuring-versioned-state-storage).

#### Example: GitHub Actions with DAGSTER_HOME

```yaml
- name: Set up Dagster instance config
  run: |
    mkdir -p $HOME/dagster_home
    echo "$DAGSTER_YAML_CONTENT" > $HOME/dagster_home/dagster.yaml
  env:
    DAGSTER_YAML_CONTENT: ${{ secrets.DAGSTER_YAML }}
    
- name: Refresh defs state
  run: |
    cd path/to/your/project
    uv run dg utils refresh-defs-state
  env:
    DAGSTER_HOME: $HOME/dagster_home
    AWS_ACCESS_KEY_ID: ${{ secrets.AWS_ACCESS_KEY_ID }}
    AWS_SECRET_ACCESS_KEY: ${{ secrets.AWS_SECRET_ACCESS_KEY }}
  shell: bash
```

#### Kubernetes deployments

For Kubernetes deployments using Helm, you'll need to mount your instance ConfigMap into your pods to make the `dagster.yaml` configuration available using the `includeInstance` flag.

For more information, see [Customizing your Kubernetes deployment](/deployment/oss/deployment-options/kubernetes/customizing-your-deployment).

### Copying files into your Docker image (Local filesystem)

When using Local Filesystem state storage, the `.local_defs_state` directory must be included in your Docker image.

#### How it works

1. After running the refresh command in CI/CD, the `.local_defs_state` directory exists in your project
2. When you copy your project files into the Docker image, this directory is automatically included
3. Your deployed code will have access to the refreshed state

#### Example: Dockerfile

```dockerfile
FROM python:3.11-slim

WORKDIR /app

# Copy project files (includes .local_defs_state directory)
COPY . /app/

# Install dependencies
RUN pip install -e .

# Your application will now have access to refreshed state
```

:::info .local_defs_state and version control

The `.local_defs_state` directory is automatically excluded from version control via an auto-generated `.gitignore` file. However, it **should** be included in your Docker image as part of your deployment artifact.

:::

## Dagster+ deployments

For Dagster+ deployments, most of the configuration is handled automatically by the builtin `dg plus deploy` commands.

### Scaffolded GitHub Actions

If you use `dg scaffold github-actions` to generate your deployment workflow, state refresh is included by default. You don't need to configure anything additional.

### Manual configuration

If you're manually configuring your deployment workflow, add a state refresh step after the `ci-init` step.

#### Basic steps

1. **Install your project** into a Python environment (`uv sync`, `pip install -e .`, or equivalent), and make sure `dg` is installed there too.
2. **Navigate to your project:** `cd path/to/your/project`
3. **Run refresh command:** `uv run dg plus deploy refresh-defs-state` (or just `dg plus deploy refresh-defs-state` if `dg` is already on `PATH`).

This command automatically handles both storage types:
- **Local Filesystem**: State is written to `.local_defs_state`, which is later copied into your deployment artifact
- **Versioned State Storage**: The deployment environment has credentials to write state to Dagster+ managed state storage

Additionally, environment variables configured in your Dagster+ deployment are automatically fetched and injected into the state refresh process. This means your components have access to the same credentials (database passwords, API keys, etc.) during code loading in CI as they do at runtime, without needing to duplicate them as CI secrets. The appropriate scope is selected automatically: full deployment secrets for production deploys, and branch deployment secrets for branch deploys.

#### Example: GitHub Actions workflow

```yaml
  - name: Initialize build session
    id: ci-init
    uses: dagster-io/dagster-cloud-action/actions/utils/dg-deploy-init@vX.Y.Z
  # ... ci-init configuration ...
  
- name: Refresh defs state
  run: |
    python -m pip install uv
    cd path/to/your/project
    uv run dg plus deploy refresh-defs-state
  shell: bash

# ... other deployment steps ...
  
```

For more information on Dagster+ deployment commands, see the [CI/CD deployment guide](/deployment/dagster-plus/deploying-code/configuring-ci-cd).

## Recipe: branch deployments for dbt changes

If a dbt project changes much faster than the rest of your Dagster code location — for example, a dedicated dbt team pushing changes throughout the day while the surrounding Dagster project only redeploys weekly — you can still give dbt iteration its own, faster branch-deployment loop. Pair [`DbtProjectComponent`](/integrations/libraries/dbt)'s state refresh with a Dagster+ branch deployment, one per code location, instead of redeploying the whole project.

`DbtProjectComponent` currently only supports the `LOCAL_FILESYSTEM` state management strategy — it doesn't yet expose a `defs_state` config to opt into `VERSIONED_STATE_STORAGE` the way some other state-backed components do. That means the refreshed manifest still has to travel inside the branch deployment's build artifact (see [Copying files into your Docker image](#copying-files-into-your-docker-image-local-filesystem)): this recipe doesn't remove the deploy, it avoids re-running `dbt parse` as part of it, since the manifest is already compiled and cached before the build step runs.

### How it fits together

1. A dbt change triggers a branch deployment for just that code location, rather than a deploy of the whole project.
2. `dg plus deploy refresh-defs-state` recompiles the dbt manifest once and caches it to `.local_defs_state`.
3. The build step that follows picks up that cached state along with the rest of the project, so the code server doesn't redo `dbt parse` on load.
4. Once the branch deployment is validated, promote to production on your normal release cadence.

#### Example: GitHub Actions steps

```yaml
- name: Refresh dbt manifest state
  run: |
    cd path/to/your/project
    uv run dg plus deploy refresh-defs-state
  shell: bash

- name: Deploy to branch deployment
  run: |
    uv run dg plus deploy \
      --deployment ${{ env.BRANCH_DEPLOYMENT_NAME }} \
      --location-name analytics \
      --module-name analytics_defs
  shell: bash
```

:::note Not using GitHub or GitLab?

If your CI isn't wired up via `dg scaffold github-actions` or `dg plus deploy configure`, do the same two steps with the lower-level `dagster-cloud` CLI: `dagster-cloud branch-deployment create-or-update` followed by `dagster-cloud deployment add-location`. See [Configuring branch deployments manually](/deployment/dagster-plus/deploying-code/branch-deployments/configuring-branch-deployments-cli).

:::

This keeps the dbt team's iteration loop independent of the rest of the project's deploy cadence — it's still a deploy, scoped to one code location, with the manifest-compile step already done by the time the build runs.

## Checking state status

After refreshing state, you can verify the update in the Dagster UI:

1. Navigate to the **Deployment** tab
2. Select your code location
3. View the **Defs state** section

You'll see:
- All registered defs state keys
- The last updated timestamp for each key
- The current version identifier for each key

## Handling state refresh failures

If your state refresh command fails (for example, due to API errors or network issues), the CLI exits with a non-zero status code. This typically causes your build process to fail, preventing deployment with stale or missing state.

:::tip Handling refresh failures

Common causes and solutions:
- **Invalid credentials**: Verify API keys and secrets are correct and not expired
- **Network connectivity**: Ensure your CI/CD environment can reach external APIs
- **Rate limiting**: Space out refreshes or request higher rate limits from providers
- **Service outages**: Monitor external service status pages
- **Transient errors**: Add retry logic with exponential backoff to your deployment scripts

:::

## Next steps

- Review how to [configure state-backed components](/guides/build/components/state-backed-components/configuring-state-backed-components)
- Learn about the [Components system](/guides/build/components) in general
