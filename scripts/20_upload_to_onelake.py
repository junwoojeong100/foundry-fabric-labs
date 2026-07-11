#!/usr/bin/env python3
"""
20 - Upload the demo CSVs to OneLake (the Lakehouse 'Files' area).

OneLake speaks the ADLS Gen2 (DFS) protocol, so we use the standard
azure-storage-file-datalake SDK against the OneLake endpoint:

    account url : workspace API oneLakeEndpoints.dfsEndpoint
    file system : <workspace GUID>
    path        : <lakehouse GUID>/Files/<folder>/<file>

We resolve the workspace + lakehouse GUIDs via the Fabric REST API because some
tenants disable friendly-name paths ("FriendlyNameSupportDisabled"), so the
"<name>.Lakehouse" form fails -- GUIDs always work.

After upload, run `python3 scripts/26_load_tables_direct.py` (official Fabric
Load Table REST API), notebook script 25, or the portal "Load to tables" to
create Delta tables.

Auth: AzureCliCredential (az login). The signed-in user must have a Fabric license
and write access to the target lakehouse (typically workspace Contributor+).

Env (see .env):  FABRIC_WORKSPACE_ID (or _NAME), FABRIC_LAKEHOUSE_NAME
Usage:           python3 scripts/20_upload_to_onelake.py
"""
import json
import os
import sys
import urllib.error
import urllib.request

from azure.core.exceptions import ResourceExistsError
from azure.identity import AzureCliCredential
from azure.storage.filedatalake import DataLakeServiceClient
from dotenv import find_dotenv, load_dotenv

load_dotenv(find_dotenv(usecwd=True) or os.path.join(os.path.dirname(__file__), "..", ".env"))

DEFAULT_ONELAKE_URL = "https://onelake.dfs.fabric.microsoft.com"
FABRIC_API = "https://api.fabric.microsoft.com/v1"
HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(HERE, "..", "data")
DEST_FOLDER = "raw"  # Files/raw/*.csv
CSV_FILES = ("products.csv", "customers.csv", "sales.csv")


def _fabric_get(path, cred):
    token = cred.get_token("https://api.fabric.microsoft.com/.default").token
    url = path if path.startswith("http") else f"{FABRIC_API}{path}"
    req = urllib.request.Request(url)
    req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"Fabric API GET failed ({exc.code}) for {url}: {detail}"
        ) from exc


def _fabric_list(path, cred):
    items = []
    next_path = path
    while next_path:
        data = _fabric_get(next_path, cred)
        items.extend(data.get("value", []))
        next_path = data.get("continuationUri")
    return items


def _resolve_workspace_id(cred):
    wsid = os.environ.get("FABRIC_WORKSPACE_ID", "").strip()
    if wsid:
        return wsid
    name = os.environ.get("FABRIC_WORKSPACE_NAME", "").strip()
    if not name:
        sys.exit("Set FABRIC_WORKSPACE_ID or FABRIC_WORKSPACE_NAME.")
    matches = [
        w for w in _fabric_list("/workspaces", cred)
        if w.get("displayName") == name
    ]
    if len(matches) == 1:
        return matches[0]["id"]
    if len(matches) > 1:
        sys.exit(
            f"Multiple workspaces named '{name}' were found. "
            "Set FABRIC_WORKSPACE_ID to the intended workspace GUID."
        )
    sys.exit(f"Workspace '{name}' not found; set FABRIC_WORKSPACE_ID.")


def _resolve_lakehouse_id(workspace_id, cred):
    name = os.environ.get("FABRIC_LAKEHOUSE_NAME", "").strip() or "maf_lakehouse"
    matches = [
        lh
        for lh in _fabric_list(f"/workspaces/{workspace_id}/lakehouses", cred)
        if lh.get("displayName") == name
    ]
    if len(matches) == 1:
        return matches[0]["id"]
    if len(matches) > 1:
        sys.exit(
            f"Multiple lakehouses named '{name}' were found in workspace "
            f"{workspace_id}; use a unique item name."
        )
    sys.exit(
        f"Lakehouse '{name}' not found in workspace {workspace_id}. "
        "Run python3 scripts/15_setup_fabric_workspace.py first."
    )


def _resolve_onelake_url(workspace_id, cred):
    configured = os.environ.get("ONELAKE_DFS_URL", "").strip()
    if configured:
        return configured.rstrip("/")
    workspace = _fabric_get(f"/workspaces/{workspace_id}", cred)
    return (
        workspace.get("oneLakeEndpoints", {}).get("dfsEndpoint")
        or DEFAULT_ONELAKE_URL
    ).rstrip("/")


def main():
    csvs = [os.path.join(DATA_DIR, name) for name in CSV_FILES]
    missing = [path for path in csvs if not os.path.isfile(path)]
    if missing:
        sys.exit(
            f"Missing demo CSVs: {[os.path.basename(path) for path in missing]}. "
            "Run: python3 data/generate_data.py"
        )

    cred = AzureCliCredential()
    workspace_id = _resolve_workspace_id(cred)
    lakehouse_id = _resolve_lakehouse_id(workspace_id, cred)
    onelake_url = _resolve_onelake_url(workspace_id, cred)

    svc = DataLakeServiceClient(account_url=onelake_url, credential=cred)
    fs = svc.get_file_system_client(workspace_id)
    directory = fs.get_directory_client(f"{lakehouse_id}/Files/{DEST_FOLDER}")
    try:
        directory.create_directory()
    except ResourceExistsError:
        pass

    print(f"OneLake endpoint: {onelake_url}")
    print(f"Uploading {len(csvs)} files to "
          f"{workspace_id}/{lakehouse_id}/Files/{DEST_FOLDER}/ ...")
    for path in csvs:
        name = os.path.basename(path)
        with open(path, "rb") as f:
            directory.get_file_client(name).upload_data(f.read(), overwrite=True)
        print(f"  ok  {name}  ->  Files/{DEST_FOLDER}/{name}")

    print("\nDone. Next: python3 scripts/26_load_tables_direct.py")
    print("This uses the Fabric Load Table API to create Delta tables.")


if __name__ == "__main__":
    main()
