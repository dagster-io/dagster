---
description: Viewing, creating, editing, rotating, and revoking user tokens in Dagster+.
sidebar_position: 3100
title: Managing user tokens in Dagster+
tags: [dagster-plus-feature]
---

import ThemedImage from '@theme/ThemedImage';

In this guide, we'll walk you through creating, viewing, editing, rotating, and revoking user tokens in Dagster+. The below guide applies to both human users and [service users](/deployment/dagster-plus/authentication-and-access-control/rbac/users#service-users).

## Creating and revoking your own user tokens

1. Sign in to your Dagster+ account.
2. Click the **user menu (your icon) > Organization Settings**.
   ![Organization settings link in user menu](/images/dagster-plus/deployment/management/user-token-management/organization-settings-link.png)
3. Click the **Tokens** tab.
   ![Tokens tab](/images/dagster-plus/deployment/management/user-token-management/tokens-tab.png)

4. Click **+ Create user token**.
   ![Create user token button](/images/dagster-plus/deployment/management/user-token-management/create-user-token.png)

After the token is created:

- **To edit a token's description**, click the **pencil icon** under the "Description" header.
- **To view a token**, click **Reveal token**. Clicking on the token value will copy it to the clipboard.
- **To revoke your own token**, click **Revoke**.

## Checking when a user token was last used

The **Last used** column on the **Tokens** tab shows when each user token or service token was last used.

- **Never** means the token hasn't been used since it was created.
- **Not used since** a date means the token hasn't been used since that date.

## Rotating user tokens

To replace your own user token or a service user's token:

1. Create a new token:
   - **For your own token:** [Create a new user token](#creating-and-revoking-your-own-user-tokens).
   - **For a service user's token:** This requires the **Manage service users** permission. On the **Tokens** tab, select the service user from the **Manage tokens for** dropdown, then click **Create service token**.
2. Update every place that uses the old token, such as CI/CD secrets, scripts, and `dagster-cloud` and `dg` CLI configuration.
3. Check that each updated pipeline or script works with the new token, for example by running it once.
4. Wait two hours after finishing step 2, since the [**Last used**](#checking-when-a-user-token-was-last-used) column updates about once an hour. Then, on the **Tokens** tab, check that the new token shows a recent use, and the old token wasn't used in the last two hours. If something uses the token less often, such as a weekly job, wait until it has run.
5. [Revoke the old token](#creating-and-revoking-your-own-user-tokens). To revoke a service user's token, see [Revoking another user's tokens](#revoking-another-users-tokens).

## Revoking another user's tokens

:::info

**Organization Admin** permissions are required to revoke another user's tokens. **Nobody, including Organization Admins, can create a user token for another user or view the value of a user token for another user.** To create, view, or revoke a service user's tokens, you need the **Manage service users** permission.

:::

To revoke an existing token for another user, select the user from the **Manage tokens for** dropdown, then click **Revoke**:

![User token page showing tokens for selected user](/images/dagster-plus/deployment/management/user-token-management/manage-user-tokens-for.png)
