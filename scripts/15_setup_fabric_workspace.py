#!/usr/bin/env python3
"""
15 - Finish the Fabric workspace setup once a Fabric-capable capacity exists.

Run this AFTER you have created an F2+ Fabric capacity.
It does, via the Fabric REST API (as your az-login identity):
  1. select the requested Active F2+ capacity (or the only eligible capacity),
  2. create the workspace (FABRIC_WORKSPACE_NAME) if it doesn't exist,
  3. assign the workspace to that capacity,
  4. create the lakehouse (FABRIC_LAKEHOUSE_NAME) if it doesn't exist.

Then run `python3 scripts/20_upload_to_onelake.py` to load the demo data.

Why a separate step? Lakehouse creation needs the workspace to sit on a Fabric
capacity. A brand-new workspace (or one on Power BI Free/PPU) returns
'FeatureNotAvailable' until a supported capacity is assigned.

Permissions: permission to create a Fabric workspace when it doesn't exist;
             workspace Admin plus capacity Admin/Contributor for assignment;
             workspace Contributor or higher for lakehouse creation.
Env:    FABRIC_WORKSPACE_ID (or _NAME), FABRIC_LAKEHOUSE_NAME,
        [FABRIC_CAPACITY_NAME]
Usage:  python3 scripts/15_setup_fabric_workspace.py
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

FABRIC = "https://api.fabric.microsoft.com/v1"
SCOPE = "https://api.fabric.microsoft.com/.default"
_CRED = AzureCliCredential()
_ACCESS_TOKEN = None


def _token():
    global _ACCESS_TOKEN
    if _ACCESS_TOKEN is None or _ACCESS_TOKEN.expires_on - time.time() < 300:
        _ACCESS_TOKEN = _CRED.get_token(SCOPE)
    return _ACCESS_TOKEN.token


def _req(method, path, body=None):
    url = path if path.startswith("http") else f"{FABRIC}{path}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {_token()}")
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read().decode()
            return r.status, dict(r.headers.items()), (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            parsed = {"raw": raw}
        return e.code, dict(e.headers.items()), parsed


def _header(headers, name):
    return next((value for key, value in headers.items() if key.lower() == name.lower()), None)


def _wait_lro(headers, label):
    location = _header(headers, "Location")
    if not location:
        sys.exit(f"{label} returned HTTP 202 without a Location header.")
    delay = int(_header(headers, "Retry-After") or 5)
    for _ in range(120):
        time.sleep(max(delay, 1))
        status, next_headers, body = _req("GET", location)
        if status not in (200, 201, 202):
            sys.exit(f"{label} polling failed (HTTP {status}): {body}")
        state = str((body or {}).get("status", "")).lower()
        if state in ("succeeded", "completed"):
            return body
        if state in ("failed", "cancelled", "canceled"):
            sys.exit(f"{label} failed: {body}")
        delay = int(_header(next_headers, "Retry-After") or delay)
    sys.exit(f"{label} did not finish within the expected time.")


def _list(path):
    items = []
    next_path = path
    while next_path:
        status, _, data = _req("GET", next_path)
        if status != 200:
            sys.exit(f"Fabric API list failed (HTTP {status}, {next_path}): {data}")
        items.extend(data.get("value", data.get("data", [])))
        next_path = data.get("continuationUri")
    return items


def _ensure_workspace():
    wsid = os.environ.get("FABRIC_WORKSPACE_ID", "").strip()
    if wsid:
        return wsid
    name = os.environ.get("FABRIC_WORKSPACE_NAME", "").strip()
    if not name:
        sys.exit("Set FABRIC_WORKSPACE_NAME or FABRIC_WORKSPACE_ID.")
    matches = [
        w for w in _list("/workspaces")
        if w.get("displayName") == name
    ]
    if len(matches) == 1:
        return matches[0]["id"]
    if len(matches) > 1:
        sys.exit(
            f"Multiple workspaces named '{name}' were found. "
            "Set FABRIC_WORKSPACE_ID to the intended workspace GUID."
        )
    st, headers, created = _req(
        "POST",
        "/workspaces",
        {"displayName": name, "description": "Foundry-Fabric OneLake lab"},
    )
    if st in (200, 201) and created.get("id"):
        print(f"Created workspace '{name}' ({created['id']})")
        return created["id"]
    if st == 202:
        _wait_lro(headers, f"Workspace creation for '{name}'")
        matches = [
            w for w in _list("/workspaces")
            if w.get("displayName") == name
        ]
        if len(matches) == 1:
            print(f"Created workspace '{name}' ({matches[0]['id']})")
            return matches[0]["id"]
        if len(matches) > 1:
            sys.exit(
                f"Workspace '{name}' was created, but multiple matches are visible. "
                "Set FABRIC_WORKSPACE_ID to the new workspace GUID."
            )
    sys.exit(f"Failed to create workspace '{name}': {created}")


def _pick_capacity():
    caps = _list("/capacities")
    eligible = []
    for c in caps:
        sku = str(c.get("sku", "")).upper()
        paid_size = int(sku[1:]) if sku.startswith("F") and sku[1:].isdigit() else 0
        if c.get("state") == "Active" and paid_size >= 2:
            eligible.append(c)

    preferred = os.environ.get("FABRIC_CAPACITY_NAME", "").strip()
    if preferred:
        for c in eligible:
            if preferred in (c.get("displayName"), c.get("name")):
                return c
        available = [(c.get("displayName"), c.get("sku"), c.get("state")) for c in caps]
        sys.exit(
            f"Active F2+ capacity '{preferred}' was not eligible for this automation. "
            f"Available: {available or 'none'}. If this is a Fabric-enabled P1+ "
            "capacity, assign it through the portal path in guide/02 section 2.4."
        )

    if len(eligible) == 1:
        return eligible[0]
    if len(eligible) > 1:
        choices = [(c.get("displayName"), c.get("sku")) for c in eligible]
        sys.exit(
            "Multiple eligible Fabric capacities found. Set FABRIC_CAPACITY_NAME in .env "
            f"to one of: {choices}"
        )
    return None


def _wait_capacity_assignment(workspace_id, capacity_id):
    for _ in range(120):
        status, _, workspace = _req("GET", f"/workspaces/{workspace_id}")
        if status != 200:
            sys.exit(f"Workspace status check failed (HTTP {status}): {workspace}")
        progress = workspace.get("capacityAssignmentProgress")
        if workspace.get("capacityId") == capacity_id and progress == "Completed":
            return
        if progress == "Failed":
            sys.exit(f"Workspace capacity assignment failed: {workspace}")
        time.sleep(5)
    sys.exit("Workspace capacity assignment did not finish within 10 minutes.")


def main():
    cap = _pick_capacity()
    if not cap:
        sys.exit(
            "No active F2+ capacity was found for this automation. Fabric Trial and "
            "PPU don't support Fabric Data Agent. Create/resume an F2+ capacity, or "
            "assign a Fabric-enabled P1+ capacity through guide/02 section 2.4."
        )
    print(f"Using capacity: {cap.get('displayName')} (sku={cap.get('sku')})")

    wsid = _ensure_workspace()
    lh_name = os.environ.get("FABRIC_LAKEHOUSE_NAME", "").strip() or "maf_lakehouse"
    print(f"Using workspace: {wsid}")

    st, _, workspace = _req("GET", f"/workspaces/{wsid}")
    if st != 200:
        sys.exit(f"Workspace lookup failed (HTTP {st}): {workspace}")
    if not (
        workspace.get("capacityId") == cap["id"]
        and workspace.get("capacityAssignmentProgress") == "Completed"
    ):
        st, _, resp = _req(
            "POST",
            f"/workspaces/{wsid}/assignToCapacity",
            {"capacityId": cap["id"]},
        )
        print(f"assignToCapacity -> HTTP {st}")
        if st != 202:
            sys.exit(
                f"Failed to assign capacity (HTTP {st}): {resp}\n"
                "The caller must be workspace Admin and capacity Admin/Contributor."
            )
        _wait_capacity_assignment(wsid, cap["id"])
    print("Workspace capacity assignment completed.")

    lakehouse_matches = [
        item
        for item in _list(f"/workspaces/{wsid}/lakehouses")
        if item.get("displayName") == lh_name
    ]
    if len(lakehouse_matches) > 1:
        sys.exit(
            f"Multiple lakehouses named '{lh_name}' were found in workspace {wsid}; "
            "use a unique item name."
        )
    if lakehouse_matches:
        print(
            f"Lakehouse '{lh_name}' already exists. "
            "Next: python3 scripts/20_upload_to_onelake.py"
        )
        print(f"Set FABRIC_WORKSPACE_ID={wsid} in .env before creating the Foundry connection.")
        return

    st, headers, resp = _req(
        "POST", f"/workspaces/{wsid}/lakehouses", {"displayName": lh_name}
    )
    if st == 202:
        _wait_lro(headers, f"Lakehouse creation for '{lh_name}'")
    elif st not in (200, 201):
        sys.exit(f"Lakehouse create failed (HTTP {st}): {resp}")

    for _ in range(60):
        matches = [
            item
            for item in _list(f"/workspaces/{wsid}/lakehouses")
            if item.get("displayName") == lh_name
        ]
        if len(matches) > 1:
            sys.exit(
                f"Lakehouse '{lh_name}' was created, but multiple matches are visible. "
                "Use a unique item name."
            )
        if matches:
            print(f"Created lakehouse '{lh_name}'. Next: python3 scripts/20_upload_to_onelake.py")
            print(f"Set FABRIC_WORKSPACE_ID={wsid} in .env before creating the Foundry connection.")
            return
        time.sleep(5)
    sys.exit(f"Lakehouse '{lh_name}' was not visible after creation completed.")


if __name__ == "__main__":
    main()
