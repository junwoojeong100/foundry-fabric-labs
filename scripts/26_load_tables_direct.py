#!/usr/bin/env python3
"""
26 - Load uploaded OneLake CSV files into Lakehouse Delta tables.

Uses the official Fabric Lakehouse Load Table REST API (preview), the
programmatic equivalent of the portal's "Load to tables" action. Run
`python3 scripts/20_upload_to_onelake.py` first so these files exist:

    Files/raw/products.csv
    Files/raw/customers.csv
    Files/raw/sales.csv

The operation overwrites the three managed tables, waits for every
long-running operation to finish, and refreshes the Lakehouse SQL endpoint
metadata before returning.

Permissions: Workspace Contributor or higher and write access to the lakehouse.
Env:         FABRIC_WORKSPACE_ID (or _NAME), FABRIC_LAKEHOUSE_NAME
Usage:       python3 scripts/26_load_tables_direct.py
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

from azure.identity import AzureCliCredential
from dotenv import find_dotenv, load_dotenv

load_dotenv(find_dotenv(usecwd=True) or os.path.join(os.path.dirname(__file__), "..", ".env"))

FABRIC_API = "https://api.fabric.microsoft.com/v1"
TABLES = ("products", "customers", "sales")
_CRED = AzureCliCredential()


def _request(method, path, body=None):
    url = path if path.startswith("http") else f"{FABRIC_API}{path}"
    token = _CRED.get_token("https://api.fabric.microsoft.com/.default").token
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            raw = response.read().decode()
            return (
                response.status,
                dict(response.headers.items()),
                json.loads(raw) if raw else {},
            )
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode()
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            parsed = {"raw": raw}
        return exc.code, dict(exc.headers.items()), parsed


def _header(headers, name):
    return next((value for key, value in headers.items() if key.lower() == name.lower()), None)


def _list(path):
    items = []
    next_path = path
    while next_path:
        status, _, body = _request("GET", next_path)
        if status != 200:
            sys.exit(f"Fabric API list failed (HTTP {status}, {next_path}): {body}")
        items.extend(body.get("value", body.get("data", [])))
        next_path = body.get("continuationUri")
    return items


def _resolve_ids():
    workspace_id = os.environ.get("FABRIC_WORKSPACE_ID", "").strip()
    if not workspace_id:
        workspace_name = os.environ.get("FABRIC_WORKSPACE_NAME", "").strip()
        if not workspace_name:
            sys.exit("Set FABRIC_WORKSPACE_ID or FABRIC_WORKSPACE_NAME.")
        matches = [
            workspace
            for workspace in _list("/workspaces")
            if workspace.get("displayName") == workspace_name
        ]
        if len(matches) > 1:
            sys.exit(
                f"Multiple workspaces named '{workspace_name}' were found. "
                "Set FABRIC_WORKSPACE_ID to the intended workspace GUID."
            )
        if not matches:
            sys.exit(f"Workspace '{workspace_name}' not found; set FABRIC_WORKSPACE_ID.")
        workspace_id = matches[0]["id"]

    lakehouse_name = (
        os.environ.get("FABRIC_LAKEHOUSE_NAME", "").strip() or "maf_lakehouse"
    )
    matches = [
        lakehouse
        for lakehouse in _list(f"/workspaces/{workspace_id}/lakehouses")
        if lakehouse.get("displayName") == lakehouse_name
    ]
    if len(matches) > 1:
        sys.exit(
            f"Multiple lakehouses named '{lakehouse_name}' were found in workspace "
            f"{workspace_id}; use a unique item name."
        )
    if not matches:
        sys.exit(
            f"Lakehouse '{lakehouse_name}' not found. "
            "Run python3 scripts/15_setup_fabric_workspace.py first."
        )
    lakehouse_id = matches[0]["id"]
    return workspace_id, lakehouse_id


def _wait_operation(headers, label):
    location = _header(headers, "Location")
    if not location:
        sys.exit(f"{label} returned no Location header.")
    delay = int(_header(headers, "Retry-After") or 5)
    for _ in range(120):
        time.sleep(max(delay, 1))
        status, next_headers, body = _request("GET", location)
        if status not in (200, 201, 202):
            sys.exit(f"{label} polling failed (HTTP {status}): {body}")
        state = body.get("status", body.get("Status"))
        normalized = str(state).lower()
        if normalized in ("succeeded", "completed", "3"):
            return body, next_headers
        if normalized in ("failed", "cancelled", "canceled", "4"):
            sys.exit(f"{label} failed: {body}")
        delay = int(_header(next_headers, "Retry-After") or delay)
    sys.exit(f"{label} did not finish within the expected time.")


def _refresh_sql_endpoint(workspace_id, lakehouse_id):
    sql_endpoint = None
    for _ in range(60):
        status, _, lakehouse = _request(
            "GET", f"/workspaces/{workspace_id}/lakehouses/{lakehouse_id}"
        )
        if status != 200:
            sys.exit(f"Lakehouse lookup failed (HTTP {status}): {lakehouse}")
        sql_endpoint = (
            lakehouse.get("properties", {}).get("sqlEndpointProperties", {})
        )
        state = str(sql_endpoint.get("provisioningStatus", "")).lower()
        if state == "success" and sql_endpoint.get("id"):
            break
        if state in ("failed", "error"):
            sys.exit(f"SQL endpoint provisioning failed: {sql_endpoint}")
        time.sleep(5)
    else:
        sys.exit("SQL endpoint did not become ready within 5 minutes.")

    status, headers, response = _request(
        "POST",
        (
            f"/workspaces/{workspace_id}/sqlEndpoints/{sql_endpoint['id']}"
            "/refreshMetadata?preview=true"
        ),
        {
            "recreateTables": False,
            "timeout": {"value": 15, "timeUnit": "Minutes"},
        },
    )
    if status == 202:
        response, final_headers = _wait_operation(
            headers, "SQL endpoint metadata refresh"
        )
        result_url = _header(final_headers, "Location")
        if not result_url or not result_url.rstrip("/").endswith("/result"):
            operation_id = _header(headers, "x-ms-operation-id")
            if operation_id:
                result_url = f"{FABRIC_API}/operations/{operation_id}/result"
        if result_url:
            status, _, response = _request("GET", result_url)
        if not result_url or status != 200:
            sys.exit(
                "SQL endpoint metadata refresh completed without a readable "
                f"result (HTTP {status if result_url else 'n/a'}): {response}"
            )
    elif status != 200:
        sys.exit(
            f"SQL endpoint metadata refresh failed (HTTP {status}): {response}"
        )

    statuses = {
        item.get("tableName"): item
        for item in response.get("value", [])
        if item.get("tableName") in TABLES
    }
    if set(statuses) != set(TABLES):
        sys.exit(
            "SQL endpoint metadata refresh did not report every target table: "
            f"{statuses}"
        )
    invalid = {
        name: item
        for name, item in statuses.items()
        if item.get("status") != "Success"
        and not (
            item.get("status") == "NotRun"
            and item.get("lastSuccessfulSyncDateTime")
        )
    }
    if invalid:
        sys.exit(f"SQL endpoint metadata refresh reported failures: {invalid}")
    print("SQL endpoint metadata refresh completed.")


def main():
    workspace_id, lakehouse_id = _resolve_ids()

    for table in TABLES:
        body = {
            "relativePath": f"Files/raw/{table}.csv",
            "pathType": "File",
            "mode": "Overwrite",
            "recursive": False,
            "formatOptions": {
                "format": "Csv",
                "header": True,
                "delimiter": ",",
            },
        }
        status, headers, response = _request(
            "POST",
            f"/workspaces/{workspace_id}/lakehouses/{lakehouse_id}/tables/{table}/load",
            body,
        )
        if status != 202:
            sys.exit(f"Failed to start load for '{table}' (HTTP {status}): {response}")
        print(f"Loading '{table}' ...")
        _wait_operation(headers, f"Load operation for '{table}'")
        print(f"  loaded '{table}'")

    for _ in range(24):
        discovered = {
            item.get("name")
            for item in _list(f"/workspaces/{workspace_id}/lakehouses/{lakehouse_id}/tables")
        }
        missing = set(TABLES) - discovered
        if not missing:
            _refresh_sql_endpoint(workspace_id, lakehouse_id)
            print("\nDone. Managed Delta tables products, customers, and sales are ready.")
            return
        time.sleep(5)
    sys.exit(f"Load completed, but these tables weren't discovered: {sorted(missing)}")


if __name__ == "__main__":
    main()
