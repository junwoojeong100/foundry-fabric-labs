#!/usr/bin/env python3
"""
20 - Upload the demo CSVs to OneLake (the Lakehouse 'Files' area).

OneLake speaks the ADLS Gen2 (DFS) protocol, so we use the standard
azure-storage-file-datalake SDK against the OneLake endpoint:

    account url : https://onelake.dfs.fabric.microsoft.com
    file system : <workspace GUID>
    path        : <lakehouse GUID>/Files/<folder>/<file>

We resolve the workspace + lakehouse GUIDs via the Fabric REST API because some
tenants disable friendly-name paths ("FriendlyNameSupportDisabled"), so the
"<name>.Lakehouse" form fails -- GUIDs always work.

After upload, run notebook script 25 (or use the portal "Load to tables") to
turn the CSVs into Delta tables that the Fabric Data Agent can query.

Auth: DefaultAzureCredential (az login). The signed-in user must have a Fabric
license and at least Contributor on the target workspace.

Env (see .env):  FABRIC_WORKSPACE_ID (or _NAME), FABRIC_LAKEHOUSE_NAME
Usage:           python3 20_upload_to_onelake.py
"""
import glob
import json
import os
import sys
import urllib.request

from azure.identity import DefaultAzureCredential
from azure.storage.filedatalake import DataLakeServiceClient

try:  # auto-load .env from repo root if python-dotenv is installed
    from dotenv import load_dotenv, find_dotenv
    load_dotenv(find_dotenv(usecwd=True) or os.path.join(os.path.dirname(__file__), "..", ".env"))
except Exception:  # noqa: BLE001
    pass

ONELAKE_URL = "https://onelake.dfs.fabric.microsoft.com"
FABRIC_API = "https://api.fabric.microsoft.com/v1"
HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(HERE, "..", "data")
DEST_FOLDER = "raw"  # Files/raw/*.csv


def _fabric_get(path, cred):
    token = cred.get_token("https://api.fabric.microsoft.com/.default").token
    req = urllib.request.Request(f"{FABRIC_API}{path}")
    req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read().decode())


def _resolve_workspace_id(cred):
    wsid = os.environ.get("FABRIC_WORKSPACE_ID")
    if wsid:
        return wsid
    name = os.environ.get("FABRIC_WORKSPACE_NAME")
    for w in _fabric_get("/workspaces", cred).get("value", []):
        if w.get("displayName") == name:
            return w["id"]
    sys.exit(f"Workspace '{name}' not found; set FABRIC_WORKSPACE_ID.")


def _resolve_lakehouse_id(workspace_id, cred):
    name = os.environ.get("FABRIC_LAKEHOUSE_NAME", "maf_lakehouse")
    for lh in _fabric_get(f"/workspaces/{workspace_id}/lakehouses", cred).get("value", []):
        if lh.get("displayName") == name:
            return lh["id"]
    sys.exit(f"Lakehouse '{name}' not found in workspace {workspace_id}. "
             f"Run 15_setup_fabric_workspace.py first.")


def main():
    csvs = sorted(glob.glob(os.path.join(DATA_DIR, "*.csv")))
    if not csvs:
        sys.exit(f"No CSVs found in {DATA_DIR}. Run: python3 ../data/generate_data.py")

    cred = DefaultAzureCredential()
    workspace_id = _resolve_workspace_id(cred)
    lakehouse_id = _resolve_lakehouse_id(workspace_id, cred)

    svc = DataLakeServiceClient(account_url=ONELAKE_URL, credential=cred)
    fs = svc.get_file_system_client(workspace_id)

    print(f"Uploading {len(csvs)} files to "
          f"{workspace_id}/{lakehouse_id}/Files/{DEST_FOLDER}/ ...")
    for path in csvs:
        name = os.path.basename(path)
        dest = f"{lakehouse_id}/Files/{DEST_FOLDER}/{name}"
        with open(path, "rb") as f:
            fs.get_file_client(dest).upload_data(f.read(), overwrite=True)
        print(f"  ok  {name}  ->  Files/{DEST_FOLDER}/{name}")

    print("\nDone. Next: run script 25 in a Fabric notebook (or portal 'Load to tables')")
    print("to create Delta tables 'products', 'customers', 'sales'.")


if __name__ == "__main__":
    main()
