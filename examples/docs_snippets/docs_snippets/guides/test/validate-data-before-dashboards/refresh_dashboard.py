import requests

import dagster as dg


class DashboardClient(dg.ConfigurableResource):
    base_url: str

    def refresh(self, dashboard_id: str) -> None:
        response = requests.post(f"{self.base_url}/dashboards/{dashboard_id}/refresh")
        response.raise_for_status()


@dg.asset(deps=["daily_revenue"])
def revenue_dashboard(dashboard_client: DashboardClient) -> None:
    dashboard_client.refresh("revenue")
