import os
from pathlib import Path

import requests
from urllib3.util.retry import Retry

from dagster_cloud_cli.config_utils import (
    URL_ENV_VAR_NAME,
    get_deployment,
    get_organization,
    get_user_token,
)
from dagster_cloud_cli.core.graphql_client import (
    DEFAULT_BACKOFF_FACTOR,
    DEFAULT_RETRIES,
    DEFAULT_TIMEOUT,
    PRESIGNED_URL_PUT_RETRY_STATUS_CODES,
    create_graphql_requests_session,
)
from dagster_cloud_cli.core.headers.auth import DagsterCloudInstanceScope
from dagster_cloud_cli.core.headers.impl import get_dagster_cloud_api_headers
from dagster_cloud_cli.core.presigned_url import PresignedUrl
from dagster_cloud_cli.gql import url_from_config


def _retrying_session():
    # POST retries are safe: the API POSTs only mint URLs and the upload overwrites its key.
    return create_graphql_requests_session(
        adapter_kwargs={
            "max_retries": Retry(
                total=DEFAULT_RETRIES,
                backoff_factor=DEFAULT_BACKOFF_FACTOR,
                status_forcelist=PRESIGNED_URL_PUT_RETRY_STATUS_CODES,
                allowed_methods=["GET", "POST"],
                # surface exhausted retries as HTTPError from raise_for_status
                raise_on_status=False,
            )
        }
    )


def _dagster_cloud_http_client(session: requests.Session):
    # indirection for mocking the Dagster+ API calls
    return session


def download_artifact(
    *,
    url: str,
    api_token: str,
    scope: DagsterCloudInstanceScope,
    key: str,
    path: Path | str,
    deployment: str | None = None,
):
    with _retrying_session() as session:
        response = _dagster_cloud_http_client(session).post(
            url=f"{url}/gen_artifact_get",
            headers=get_dagster_cloud_api_headers(
                api_token,
                scope,
                deployment_name=deployment,
            ),
            json={"key": key},
            timeout=DEFAULT_TIMEOUT,
        )
        response.raise_for_status()

        payload = response.json()

        response = PresignedUrl(payload["url"]).request(
            "GET", session=session, timeout=DEFAULT_TIMEOUT
        )
        response.raise_for_status()
    Path(path).write_bytes(response.content)


def upload_artifact(
    *,
    url: str,
    api_token: str,
    scope: DagsterCloudInstanceScope,
    key: str,
    path: Path | str,
    deployment: str | None = None,
):
    upload_file = Path(path).resolve(strict=True)

    with _retrying_session() as session:
        response = _dagster_cloud_http_client(session).post(
            url=f"{url}/gen_artifact_post",
            headers=get_dagster_cloud_api_headers(
                api_token,
                scope,
                deployment_name=deployment,
            ),
            json={"key": key},
            timeout=DEFAULT_TIMEOUT,
        )
        response.raise_for_status()
        payload = response.json()

        with upload_file.open("rb") as f:
            response = session.post(
                payload["url"],
                data=payload["fields"],
                files={"file": f},
                timeout=DEFAULT_TIMEOUT,
            )
        response.raise_for_status()


def _resolve_org(passed_org: str | None) -> str:
    org = passed_org or get_organization()
    if org is None:
        raise Exception(
            "Unable to resolve organization, pass organization or set the "
            "DAGSTER_CLOUD_ORGANIZATION environment variable."
        )
    return org


def _resolve_token(passed_token: str | None) -> str:
    api_token = passed_token or get_user_token()
    if api_token is None:
        raise Exception(
            "Unable to resolve api_token, pass api_token or set the "
            "DAGSTER_CLOUD_API_TOKEN environment variable"
        )
    return api_token


def _resolve_deploy(passed_deploy: str | None) -> str:
    deploy = passed_deploy or get_deployment()
    if deploy is None:
        raise Exception(
            "Unable to resolve deployment, pass deployment or set the "
            "DAGSTER_CLOUD_DEPLOYMENT environment variable."
        )
    return deploy


def _resolve_url(organization: str, deployment: str | None = None) -> str:
    env_url = os.getenv(URL_ENV_VAR_NAME)
    if env_url:
        return env_url

    return url_from_config(organization, deployment)


def normalize_artifact_key_path(path: Path, key_prefix: str = "") -> str:
    """Normalize an artifact path so keys never retain '..' segments.

    Presigned HTTP URLs collapse '..' segments during requests, which breaks
    downloads when an artifact was uploaded under a key with literal '..'.
    """
    return f"{key_prefix}{os.fspath(_collapse_dotdot_preserving_symlinks(path))}"


def _collapse_dotdot_preserving_symlinks(path: Path) -> Path:
    if ".." not in path.parts:
        return path

    parts: list[str] = []
    anchor = path.anchor
    for part in path.parts:
        if part == ".":
            continue
        if part != "..":
            parts.append(part)
            continue
        if not parts or parts[-1] == ".." or parts[-1] == anchor:
            return path.resolve()
        candidate = Path(*parts)
        if candidate.is_symlink():
            resolved = candidate.resolve()
            anchor = resolved.anchor
            parts = list(resolved.parts)
            if not parts or parts[-1] == anchor:
                return path.resolve()
        parts.pop()

    return Path(*parts) if parts else Path(".")


def upload_organization_artifact(
    key: str,
    path: str | Path,
    organization: str | None = None,
    api_token: str | None = None,
):
    upload_artifact(
        url=_resolve_url(
            organization=_resolve_org(organization),
        ),
        api_token=_resolve_token(api_token),
        scope=DagsterCloudInstanceScope.ORGANIZATION,
        key=key,
        path=path,
    )


def upload_deployment_artifact(
    key: str,
    path: str | Path,
    organization: str | None = None,
    deployment: str | None = None,
    api_token: str | None = None,
):
    upload_artifact(
        url=_resolve_url(
            organization=_resolve_org(organization),
            deployment=_resolve_deploy(deployment),
        ),
        api_token=_resolve_token(api_token),
        scope=DagsterCloudInstanceScope.DEPLOYMENT,
        key=key,
        path=path,
    )


def download_organization_artifact(
    key: str,
    path: str | Path,
    organization: str | None = None,
    api_token: str | None = None,
):
    download_artifact(
        url=_resolve_url(
            organization=_resolve_org(organization),
        ),
        api_token=_resolve_token(api_token),
        scope=DagsterCloudInstanceScope.ORGANIZATION,
        key=key,
        path=path,
    )


def download_deployment_artifact(
    key: str,
    path: str | Path,
    organization: str | None = None,
    deployment: str | None = None,
    api_token: str | None = None,
):
    deployment = _resolve_deploy(deployment)
    download_artifact(
        url=_resolve_url(
            organization=_resolve_org(organization),
            deployment=deployment,
        ),
        api_token=_resolve_token(api_token),
        scope=DagsterCloudInstanceScope.DEPLOYMENT,
        key=key,
        path=path,
    )
