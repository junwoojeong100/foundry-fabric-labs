import importlib.util
import json
import sys
import time
import unittest
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1]


def load_script(relative_path):
    path = ROOT / relative_path
    module_name = "test_" + "_".join(path.with_suffix("").parts[-2:])
    spec = importlib.util.spec_from_file_location(module_name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


class FakeResponse:
    def __init__(self, body=None, status=200, headers=None):
        self.status = status
        self.headers = headers or {}
        self._body = json.dumps(body or {}).encode()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def read(self):
        return self._body


class FabricRestAuthenticationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.setup_workspace = load_script("scripts/15_setup_fabric_workspace.py")
        cls.upload = load_script("scripts/20_upload_to_onelake.py")
        cls.load_tables = load_script("scripts/26_load_tables_direct.py")
        cls.data_agent = load_script("scripts/35_create_data_agent.py")

    def assert_bearer_header(self, request, token):
        self.assertEqual(request.get_header("Authorization"), f"Bearer {token}")

    def test_workspace_requests_use_access_token(self):
        module = self.setup_workspace
        module._ACCESS_TOKEN = SimpleNamespace(
            token="workspace-token",
            expires_on=time.time() + 3600,
        )
        with patch.object(
            module.urllib.request,
            "urlopen",
            return_value=FakeResponse(),
        ) as urlopen:
            module._req("GET", "/workspaces")
        self.assert_bearer_header(urlopen.call_args.args[0], "workspace-token")

    def test_onelake_lookup_uses_access_token(self):
        credential = Mock()
        credential.get_token.return_value.token = "onelake-token"
        module = self.upload
        with patch.object(
            module.urllib.request,
            "urlopen",
            return_value=FakeResponse({"value": []}),
        ) as urlopen:
            module._fabric_get("/workspaces", credential)
        self.assert_bearer_header(urlopen.call_args.args[0], "onelake-token")

    def test_load_table_requests_use_access_token(self):
        module = self.load_tables
        with patch.object(module._CRED, "get_token") as get_token, patch.object(
            module.urllib.request,
            "urlopen",
            return_value=FakeResponse(),
        ) as urlopen:
            get_token.return_value.token = "load-token"
            module._request("GET", "/workspaces")
        self.assert_bearer_header(urlopen.call_args.args[0], "load-token")

    def test_data_agent_requests_use_access_token(self):
        module = self.data_agent
        with patch.object(module, "_token", return_value="agent-token"), patch.object(
            module.urllib.request,
            "urlopen",
            return_value=FakeResponse(),
        ) as urlopen:
            module._request("GET", "/workspaces")
        self.assert_bearer_header(urlopen.call_args.args[0], "agent-token")

    def test_sql_endpoint_refresh_acknowledges_preview_api(self):
        module = self.load_tables
        statuses = {
            "value": [
                {
                    "tableName": table,
                    "status": "Success",
                    "lastSuccessfulSyncDateTime": "2026-07-11T00:00:00Z",
                }
                for table in module.TABLES
            ]
        }
        request = Mock(
            side_effect=[
                (
                    200,
                    {},
                    {
                        "properties": {
                            "sqlEndpointProperties": {
                                "id": "sql-endpoint-id",
                                "provisioningStatus": "Success",
                            }
                        }
                    },
                ),
                (200, {}, statuses),
            ]
        )
        with patch.object(module, "_request", request):
            module._refresh_sql_endpoint("workspace-id", "lakehouse-id")

        self.assertEqual(
            request.call_args_list[1].args[1],
            (
                "/workspaces/workspace-id/sqlEndpoints/sql-endpoint-id/"
                "refreshMetadata?preview=true"
            ),
        )


class DeterministicDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.generator = load_script("data/generate_data.py")

    def test_default_dataset_matches_documented_totals(self):
        products, customers, sales = self.generator.build_rows(300)
        product_names = {
            str(product["ProductID"]): product["ProductName"]
            for product in products
        }
        customer_regions = {
            str(customer["CustomerID"]): customer["Region"]
            for customer in customers
        }
        by_product = {}
        by_region = {}
        for sale in sales:
            amount = Decimal(sale["TotalAmount"])
            product_id = str(sale["ProductID"])
            region = customer_regions[str(sale["CustomerID"])]
            by_product[product_id] = by_product.get(product_id, Decimal()) + amount
            by_region[region] = by_region.get(region, Decimal()) + amount

        top_products = [
            (product_names[product_id], amount)
            for product_id, amount in sorted(
                by_product.items(),
                key=lambda item: (-item[1], product_names[item[0]]),
            )[:3]
        ]
        june_sales = [
            sale for sale in sales if sale["OrderDate"].startswith("2026-06-")
        ]

        self.assertEqual(
            sum(Decimal(sale["TotalAmount"]) for sale in sales),
            Decimal("542865.11"),
        )
        self.assertEqual(
            top_products,
            [
                ("Contoso Ultrabook 14", Decimal("169059.00")),
                ("Contoso Ultrabook 16", Decimal("161096.00")),
                ("Contoso 4K Monitor", Decimal("58293.00")),
            ],
        )
        self.assertEqual(
            sorted(by_region.items(), key=lambda item: -item[1]),
            [
                ("East", Decimal("181772.27")),
                ("West", Decimal("160484.48")),
                ("Central", Decimal("120712.67")),
                ("South", Decimal("79895.69")),
            ],
        )
        self.assertEqual(len(june_sales), 29)
        self.assertEqual(
            sum(Decimal(sale["TotalAmount"]) for sale in june_sales),
            Decimal("50334.88"),
        )


class StaticApiContractTests(unittest.TestCase):
    def test_foundry_connection_uses_stable_management_api(self):
        script = (ROOT / "scripts/32_create_fabric_connection.sh").read_text()
        self.assertIn("API_VERSION=2025-06-01", script)
        self.assertNotIn("2025-04-01-preview", script)


if __name__ == "__main__":
    unittest.main()
