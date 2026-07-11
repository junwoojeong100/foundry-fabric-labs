#!/usr/bin/env python3
"""
35 - Create, configure, and publish the Fabric Data Agent through the public
     Fabric REST API.

This path works on F2 and does not require a Fabric notebook, Spark session, or
the preview fabric-data-agent-sdk package.

It:
  1. creates or resolves FABRIC_DATA_AGENT_NAME,
  2. adds FABRIC_LAKEHOUSE_NAME as a LakehouseTables datasource,
  3. selects products, customers, and sales,
  4. applies the lab's English instructions,
  5. publishes and verifies the configuration.

Env:    FABRIC_WORKSPACE_ID (or _NAME), FABRIC_LAKEHOUSE_NAME,
        FABRIC_DATA_AGENT_NAME, [FABRIC_DATA_AGENT_ID]
Auth:   AzureCliCredential; workspace Contributor or higher.
Usage:  python3 scripts/35_create_data_agent.py
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from azure.identity import AzureCliCredential
from dotenv import find_dotenv, load_dotenv

load_dotenv(find_dotenv(usecwd=True) or os.path.join(os.path.dirname(__file__), "..", ".env"))

FABRIC_API = "https://api.fabric.microsoft.com/v1"
SCOPE = "https://api.fabric.microsoft.com/.default"
TABLES = ("products", "customers", "sales")
INSTRUCTIONS = """\
This is Contoso retail sales data.
Revenue means SUM(sales.TotalAmount).
Join sales to products by ProductID and to customers by CustomerID.
Use OrderDate for date filters. Return only data supported by the selected tables.
"""
_CRED = AzureCliCredential()


def _token():
    return _CRED.get_token(SCOPE).token


def _request(method, path, body=None, expected=(200,)):
    url = path if path.startswith("http") else f"{FABRIC_API}{path}"
    data = json.dumps(body).encode() if body is not None else None
    for attempt in range(5):
        request = urllib.request.Request(url, data=data, method=method)
        request.add_header("Authorization", f"Bearer {_token()}")
        request.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                raw = response.read().decode()
                payload = json.loads(raw) if raw else {}
                if response.status not in expected:
                    sys.exit(
                        f"Fabric API {method} failed (HTTP {response.status}, {url}): "
                        f"{payload}"
                    )
                return response.status, dict(response.headers.items()), payload
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode(errors="replace")
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                payload = {"raw": raw}
            headers = dict(exc.headers.items())
            if exc.code in expected:
                return exc.code, headers, payload
            if (exc.code == 429 or exc.code >= 500) and attempt < 4:
                time.sleep(int(_header(headers, "Retry-After") or 2 ** attempt))
                continue
            sys.exit(
                f"Fabric API {method} failed (HTTP {exc.code}, {url}): {payload}"
            )
        except urllib.error.URLError as exc:
            if attempt < 4:
                time.sleep(2 ** attempt)
                continue
            sys.exit(f"Fabric API {method} failed ({url}): {exc.reason}")
    raise AssertionError("unreachable")


def _header(headers, name):
    return next((value for key, value in headers.items() if key.lower() == name.lower()), None)


def _list(path):
    items = []
    next_path = path
    while next_path:
        status, _, payload = _request("GET", next_path)
        if status != 200:
            sys.exit(f"Fabric API list failed (HTTP {status}, {next_path}): {payload}")
        items.extend(payload.get("value", payload.get("data", [])))
        next_path = payload.get("continuationUri")
    return items


def _wait_lro(headers, label):
    location = _header(headers, "Location")
    if not location:
        sys.exit(f"{label} returned HTTP 202 without a Location header.")
    delay = int(_header(headers, "Retry-After") or 5)
    for _ in range(120):
        time.sleep(max(delay, 1))
        status, next_headers, payload = _request(
            "GET", location, expected=(200, 201, 202)
        )
        state = str(payload.get("status", "")).lower()
        if state in ("succeeded", "completed"):
            return
        if state in ("failed", "cancelled", "canceled"):
            sys.exit(f"{label} failed: {payload}")
        delay = int(_header(next_headers, "Retry-After") or delay)
    sys.exit(f"{label} did not finish within the expected time.")


def _one(matches, label):
    if len(matches) != 1:
        sys.exit(f"Expected one {label}, found {len(matches)}: {matches}")
    return matches[0]


def _resolve_workspace_id():
    workspace_id = os.environ.get("FABRIC_WORKSPACE_ID", "").strip()
    if workspace_id:
        status, _, workspace = _request("GET", f"/workspaces/{workspace_id}")
        if status != 200:
            sys.exit(f"Workspace lookup failed (HTTP {status}): {workspace}")
        return workspace_id

    name = os.environ.get("FABRIC_WORKSPACE_NAME", "").strip()
    if not name:
        sys.exit("Set FABRIC_WORKSPACE_ID or FABRIC_WORKSPACE_NAME.")
    return _one(
        [item for item in _list("/workspaces") if item.get("displayName") == name],
        f"workspace named '{name}'",
    )["id"]


def _resolve_lakehouse(workspace_id):
    name = os.environ.get("FABRIC_LAKEHOUSE_NAME", "").strip() or "maf_lakehouse"
    return _one(
        [
            item
            for item in _list(f"/workspaces/{workspace_id}/lakehouses")
            if item.get("displayName") == name
        ],
        f"lakehouse named '{name}'",
    )


def _resolve_or_create_agent(workspace_id):
    name = os.environ.get("FABRIC_DATA_AGENT_NAME", "").strip()
    if not name:
        sys.exit("Set FABRIC_DATA_AGENT_NAME.")

    items = _list(f"/workspaces/{workspace_id}/items")
    data_agents = [item for item in items if item.get("type") == "DataAgent"]
    configured_id = os.environ.get("FABRIC_DATA_AGENT_ID", "").strip()
    if configured_id:
        id_matches = [item for item in data_agents if item.get("id") == configured_id]
        if id_matches:
            agent = _one(id_matches, f"Data Agent ID '{configured_id}'")
            if agent.get("displayName") != name:
                sys.exit(
                    f"FABRIC_DATA_AGENT_ID points to '{agent.get('displayName')}', "
                    f"not '{name}'."
                )
            return agent
        print(f"Ignoring stale FABRIC_DATA_AGENT_ID={configured_id}.")

    name_matches = [item for item in data_agents if item.get("displayName") == name]
    if name_matches:
        return _one(name_matches, f"Data Agent named '{name}'")

    status, headers, created = _request(
        "POST",
        f"/workspaces/{workspace_id}/dataAgents",
        {
            "displayName": name,
            "description": "Foundry-Fabric OneLake lab data agent",
        },
        expected=(200, 201, 202, 409),
    )
    if status == 202:
        _wait_lro(headers, f"Data Agent creation for '{name}'")
    elif status == 409:
        for _ in range(12):
            matches = [
                item
                for item in _list(f"/workspaces/{workspace_id}/items")
                if item.get("type") == "DataAgent"
                and item.get("displayName") == name
            ]
            if len(matches) == 1:
                return matches[0]
            if len(matches) > 1:
                sys.exit(f"Multiple Data Agents named '{name}' were found: {matches}")
            time.sleep(5)
        sys.exit(
            f"Data Agent name '{name}' is already reserved but no active item is "
            "visible. Permanently delete the same-name item from the workspace "
            "recycle bin (hardDelete=true), or choose another name."
        )

    if created.get("id"):
        return created
    for _ in range(60):
        matches = [
            item
            for item in _list(f"/workspaces/{workspace_id}/items")
            if item.get("type") == "DataAgent" and item.get("displayName") == name
        ]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            sys.exit(f"Multiple Data Agents named '{name}' were found: {matches}")
        time.sleep(5)
    sys.exit(f"Data Agent '{name}' was not visible after creation.")


def _resolve_or_create_datasource(base, workspace_id, lakehouse_id):
    datasources = _list(f"{base}/staging/datasources")
    matches = [
        item
        for item in datasources
        if item.get("lakehouseReference", {}).get("itemId") == lakehouse_id
    ]
    extras = [item for item in datasources if item not in matches]
    if extras:
        sys.exit(
            "The Data Agent already has other datasources. Use a dedicated agent "
            f"name or remove them before running this lab: {extras}"
        )
    if not matches:
        status, headers, _ = _request(
            "POST",
            f"{base}/staging/datasources",
            {
                "type": "LakehouseTables",
                "lakehouseReference": {
                    "referenceType": "ById",
                    "itemId": lakehouse_id,
                    "workspaceId": workspace_id,
                },
            },
            expected=(200, 201, 202, 409),
        )
        if status == 202:
            _wait_lro(headers, "Lakehouse datasource provisioning")
        for _ in range(60):
            datasources = _list(f"{base}/staging/datasources")
            matches = [
                item
                for item in datasources
                if item.get("lakehouseReference", {}).get("itemId") == lakehouse_id
            ]
            if matches:
                break
            time.sleep(5)
    extras = [item for item in datasources if item not in matches]
    if extras:
        sys.exit(f"Unexpected staging datasources were found: {extras}")
    return _one(matches, "Lakehouse datasource")


def _elements(path, root_id=None):
    if root_id is not None:
        path = f"{path}?{urllib.parse.urlencode({'rootId': root_id})}"
    return _list(path)


def _find_tables(elements_path):
    found = {}
    pending = [None]
    visited = set()
    while pending:
        root_id = pending.pop()
        if root_id in visited:
            continue
        visited.add(root_id)
        for element in _elements(elements_path, root_id):
            if element.get("type") == "Table":
                found[element.get("displayName")] = element
            elif element.get("hasSubElements"):
                pending.append(element["id"])
    return found


def main():
    workspace_id = _resolve_workspace_id()
    lakehouse = _resolve_lakehouse(workspace_id)
    agent = _resolve_or_create_agent(workspace_id)
    agent_id = agent["id"]
    base = f"/workspaces/{workspace_id}/dataAgents/{agent_id}"

    _request(
        "PATCH",
        f"{base}/staging/settings",
        {"aiInstructions": INSTRUCTIONS.strip()},
    )
    datasource = _resolve_or_create_datasource(
        base, workspace_id, lakehouse["id"]
    )
    datasource_id = datasource["id"]
    _request(
        "PATCH",
        f"{base}/staging/datasources/{datasource_id}",
        {
            "description": "Contoso retail products, customers, and sales tables.",
            "instructions": INSTRUCTIONS.strip(),
        },
    )

    staging_elements = f"{base}/staging/datasources/{datasource_id}/elements"
    tables = _find_tables(staging_elements)
    missing = set(TABLES) - set(tables)
    if missing:
        sys.exit(
            f"Data Agent cannot see these Lakehouse tables: {sorted(missing)}. "
            f"Discovered: {sorted(tables)}"
        )
    unavailable = {
        name: tables[name].get("state")
        for name in TABLES
        if tables[name].get("state") != "Available"
    }
    if unavailable:
        sys.exit(f"Data Agent tables are not available: {unavailable}")
    selected_extras = sorted(
        name
        for name, element in tables.items()
        if name not in TABLES and element.get("isSelected")
    )
    if selected_extras:
        sys.exit(
            "The Data Agent has additional selected tables. Deselect them or use "
            f"a dedicated agent name: {selected_extras}"
        )
    for table_name in TABLES:
        element = tables[table_name]
        if not element.get("isSelected"):
            element_id = urllib.parse.quote(element["id"], safe="")
            _request(
                "PATCH",
                f"{staging_elements}?id={element_id}",
                {"isSelected": True},
            )
        print(f"Selected dbo.{table_name}")

    status, headers, _ = _request(
        "POST",
        f"{base}/staging/publish",
        {
            "publishedDescription": (
                "Validated Contoso retail data agent for the Foundry-Fabric lab."
            )
        },
        expected=(200, 201, 202),
    )
    if status == 202:
        _wait_lro(headers, "Data Agent publish")

    _, _, published_settings = _request("GET", f"{base}/settings")
    if published_settings.get("aiInstructions") != INSTRUCTIONS.strip():
        sys.exit(f"Published Data Agent instructions don't match: {published_settings}")

    all_published_sources = _list(f"{base}/datasources")
    published_sources = [
        item
        for item in all_published_sources
        if item.get("lakehouseReference", {}).get("itemId") == lakehouse["id"]
    ]
    published_extras = [
        item for item in all_published_sources if item not in published_sources
    ]
    if published_extras:
        sys.exit(f"Published Data Agent has unexpected datasources: {published_extras}")
    published_datasource = _one(published_sources, "published Lakehouse datasource")
    published_tables = _find_tables(
        f"{base}/datasources/{published_datasource['id']}/elements"
    )
    unselected = [
        name
        for name in TABLES
        if name not in published_tables
        or not published_tables[name].get("isSelected")
        or published_tables[name].get("state") != "Available"
    ]
    if unselected:
        sys.exit(
            "Published Data Agent did not expose these selected, available tables: "
            f"{unselected}"
        )
    published_selected_extras = sorted(
        name
        for name, element in published_tables.items()
        if name not in TABLES and element.get("isSelected")
    )
    if published_selected_extras:
        sys.exit(
            "Published Data Agent has unexpected selected tables: "
            f"{published_selected_extras}"
        )

    print(f"Published Data Agent '{agent.get('displayName')}' ({agent_id}).")
    print(
        "Published URL: "
        f"https://fabric.microsoft.com/groups/{workspace_id}/aiskills/{agent_id}"
    )
    print(f"Set FABRIC_WORKSPACE_ID={workspace_id} in .env before creating the connection.")
    print(f"Set FABRIC_DATA_AGENT_ID={agent_id} in .env before creating the connection.")


if __name__ == "__main__":
    main()
