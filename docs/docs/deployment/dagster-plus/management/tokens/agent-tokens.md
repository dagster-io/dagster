---
description: Create, rotate, and revoke agent tokens for authenticating Dagster+ hybrid agents.
sidebar_position: 3200
title: Managing agent tokens in Dagster+
tags: [dagster-plus-feature]
---

In this guide, we'll walk you through creating, rotating, and revoking agent tokens in Dagster+.

:::note

To manage agent tokens, you need to be an [Organization Admin](/deployment/dagster-plus/authentication-and-access-control/rbac/user-roles-permissions#user-permissions-reference) in Dagster+.

:::

Agent tokens are used to authenticate [Hybrid agents](/deployment/dagster-plus/hybrid) with the Dagster+ Agents API. Some tokens are used without an agent, such as in CI/CD pipelines and scripts: `dg plus create ci-api-token` creates an agent token for CI/CD, and some branch deployment setups use one with the `dagster-cloud` CLI. For more information, see [Configuring CI/CD in Dagster+](/deployment/dagster-plus/deploying-code/configuring-ci-cd) and [Configuring branch deployments with the dagster-cloud CLI](/deployment/dagster-plus/deploying-code/branch-deployments/configuring-branch-deployments-cli).

In [Serverless](/deployment/dagster-plus/serverless) deployments, Dagster+ creates and manages the agent token, and it isn't listed on the **Tokens** tab. Agent tokens you create for CI/CD are listed there.

## Creating agent tokens

1. Sign in to your Dagster+ account.
2. Click the **user menu (your icon) > Organization Settings**.
3. Click the **Tokens** tab.
4. Click **+ Create agent token**.

After the token is created:

- **To view a token**, click **Reveal token**. Clicking on the token value will copy it to the clipboard.
- **To edit a token's description**, click the **pencil icon**.

## Assigning agent token permissions

1. Sign in to your Dagster+ account.
2. Click the **user menu (your icon) > Organization Settings**.
3. Click the **Tokens** tab.
4. Click **Edit** next to the agent token you'd like to change.

The permissions dialog allows you to edit a token's ability to access certain deployments. By default, agent tokens have permission to access any deployment in the organization including branch deployments. This is called **Org agent** and is set using the toggle in the top right of the dialog. To edit individual deployment permissions, **Org agent** has to first be toggled off.

## Checking when an agent token was last used

The **Last used** column on the **Tokens** tab shows when each agent token was last used.

- **Never** means the token hasn't been used since it was created.
- **Not used since** a date means the token hasn't been used since that date.

## Revoking agent tokens

To revoke a token:

1. Sign in to your Dagster+ account.
2. Click the **user menu (your icon) > Organization Settings**.
3. Click the **Tokens** tab.
4. Click **Edit** next to the agent token you'd like to change.
5. Click **Revoke** in the bottom left of the permissions dialog. When prompted, confirm to proceed with revoking the token.

## Rotating agent tokens

One agent token can be used by several agents and their replicas, by the code servers and runs those agents start, and by CI/CD pipelines and scripts. To replace it without interrupting any of these, update each one before you revoke the old token:

1. [Create a new agent token](#creating-agent-tokens). If you limited the old token to certain deployments, [give the new token the same permissions](#assigning-agent-token-permissions).
2. Update every agent that uses the old token, including each replica, to use the new token, then restart it. To find where your agent reads its token, see the setup guide for your [Hybrid agent](/deployment/dagster-plus/hybrid).
3. Update every CI/CD pipeline and script that uses the old token.
4. Redeploy each code location in Dagster+, including in branch deployments, using the **Redeploy** option in the menu next to the code location. A code server keeps the token it started with, so code servers that started before you updated the agent still use the old token.
5. Wait for runs that started before you updated the agent to finish. A run keeps the token it started with, and uses it to send its events to Dagster+.
6. Click **Deployment > Agents**, and check that each agent is running in the **Agent statuses** section.
7. Wait two hours after the runs from step 5 finish, since the [**Last used**](#checking-when-an-agent-token-was-last-used) column updates about once an hour. Then, on the **Tokens** tab, check that the new token was used within about the last hour, and the old token wasn't used in the last two hours. If something uses the token less often, such as a weekly job, wait until it has run.
8. [Revoke the old token](#revoking-agent-tokens).
