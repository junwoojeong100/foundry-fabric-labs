#!/usr/bin/env python3
"""
15 - Finish the Fabric workspace setup once a Fabric-capable capacity exists.

Run this AFTER you have started the free **Fabric trial** (or created an F2+ capacity).
It does, via the Fabric REST API (as your az-login identity):
  1. create the workspace (FABRIC_WORKSPACE_NAME) if it doesn't exist,
  2. find an Active, Fabric-capable capacity (Trial 'FT*' or 'F*'; ignores PPU 'PP*'),
  3. assign the workspace to that capacity,
  4. create the lakehouse (FABRIC_LAKEHOUSE_NAME) if it doesn't exist.

Then run `20_upload_to_onelake.py` to load the demo data.

Why a separate step? Lakehouse creation needs the workspace to sit on a Fabric
capacity. A brand-new workspace (or one on Power BI Free/PPU) returns
'FeatureNotAvailable' until a Trial/F capacity is assigned.

Env:    FABRIC_WORKSPACE_ID (or _NAME), FABRIC_LAKEHOUSE_NAME
Usage:  python3 15_setup_fabric_workspace.py
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

from azure.identity import DefaultAzureCredential

try:
    from dotenv import load_dotenv, find_dotenv
    load_dotenv(find_dotenv(usecwd=True) or os.path.join(os.path.dirname(__file__), "..", ".env"))
except Exception:  # noqa: BLE001
    pass

FABRIC = "https://api.fabric.microsoft.com/v1"
SCOPE = "https://api.fabric.microsoft.com/.default"


def _token():
    return DefaultAzureCredential().get_token(SCOPE).token


def _req(method, path, token, body=None):
    url = path if path.startswith("http") else f"{FABRIC}{path}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req) as r:
            raw = r.read().decode()
            return r.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        try:
            return e.code, json.loads(raw)
        except Exception:  # noqa: BLE001
            return e.code, {"raw": raw}


def _ensure_workspace(token):
    wsid = os.environ.get("FABRIC_WORKSPACE_ID")
    if wsid:
        return wsid
    name = os.environ.get("FABRIC_WORKSPACE_NAME")
    if not name:
        sys.exit("Set FABRIC_WORKSPACE_NAME or FABRIC_WORKSPACE_ID.")
    _, data = _req("GET", "/workspaces", token)
    for w in data.get("value", []):
        if w.get("displayName") == name:
            return w.get("id")
    # not found -> create it
    st, created = _req("POST", "/workspaces", token,
                       {"displayName": name, "description": "Foundry-Fabric OneLake lab"})
    if st in (200, 201) and created.get("id"):
        print(f"Created workspace '{name}' ({created['id']})")
        return created["id"]
    sys.exit(f"Failed to create workspace '{name}': {created}")


def _pick_capacity(token):
    _, data = _req("GET", "/capacities", token)
    caps = data.get("value", [])
    for c in caps:
        sku = str(c.get("sku", "")).upper()
        if c.get("state") == "Active" and (sku.startswith("FT") or
                                           (sku.startswith("F") and sku[1:2].isdigit())):
            return c
    print("Available capacities:", [(c.get("sku"), c.get("state")) for c in caps] or "none")
    return None


def main():
    token = _token()
    wsid = _ensure_workspace(token)
    lh_name = os.environ.get("FABRIC_LAKEHOUSE_NAME", "maf_lakehouse")

    cap = _pick_capacity(token)
    if not cap:
        sys.exit(
            "No Fabric-capable capacity found (need a Trial 'FT*' or 'F2+' capacity; PPU 'PP*' "
            "does not work for Lakehouse/Data Agent).\n"
            "Start the free Fabric trial first: app.fabric.microsoft.com > Account manager > "
            "Start trial (Microsoft Fabric), then re-run this script."
        )
    print(f"Using capacity: {cap.get('displayName')} (sku={cap.get('sku')})")

    st, _ = _req("POST", f"/workspaces/{wsid}/assignToCapacity", token,
                 {"capacityId": cap["id"]})
    print(f"assignToCapacity -> HTTP {st}")
    if st not in (200, 202):
        sys.exit("Failed to assign capacity. Check that you are an admin of the capacity.")
    time.sleep(5)  # assignment propagation

    # Skip if the lakehouse already exists
    _, items = _req("GET", f"/workspaces/{wsid}/lakehouses", token)
    if any(i.get("displayName") == lh_name for i in items.get("value", [])):
        print(f"Lakehouse '{lh_name}' already exists. Done.")
        return

    st, resp = _req("POST", f"/workspaces/{wsid}/lakehouses", token,
                    {"displayName": lh_name})
    if st in (200, 201, 202):
        print(f"Created lakehouse '{lh_name}'. Next: python3 20_upload_to_onelake.py")
    else:
        sys.exit(f"Lakehouse create failed (HTTP {st}): {resp}")


if __name__ == "__main__":
    main()
