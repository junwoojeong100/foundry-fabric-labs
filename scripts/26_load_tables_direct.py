#!/usr/bin/env python3
"""
26 - Load the demo CSVs into OneLake **Delta tables** directly (no Spark notebook).

Alternative to the notebook in 25_load_tables_notebook.py. Writes managed Delta
tables straight into the lakehouse 'Tables/' area using delta-rs, so the Fabric
Data Agent can query products / customers / sales immediately.

How: Delta tables placed under <lakehouse>/Tables/<name> are auto-discovered by
Fabric as managed tables. We address OneLake by GUID (friendly names may be
disabled) and authenticate with an az-login storage token.

Prereq: lakehouse exists (run 15) and CSVs uploaded is NOT required (this reads
local data/*.csv directly). Needs: pip install deltalake pyarrow

Env:    FABRIC_WORKSPACE_ID (or _NAME), FABRIC_LAKEHOUSE_NAME
Usage:  python3 26_load_tables_direct.py
"""
import json
import os
import sys
import urllib.request

import pyarrow as pa
import pyarrow.csv as pacsv
from azure.identity import DefaultAzureCredential
from deltalake import write_deltalake

try:
    from dotenv import load_dotenv, find_dotenv
    load_dotenv(find_dotenv(usecwd=True) or os.path.join(os.path.dirname(__file__), "..", ".env"))
except Exception:  # noqa: BLE001
    pass

FABRIC_API = "https://api.fabric.microsoft.com/v1"
HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(HERE, "..", "data")

# Per-table column types (others are inferred). Dates -> date32 for clean
# time-based questions in the Data Agent.
COLUMN_TYPES = {
    "sales": {"OrderDate": pa.date32()},
}


def _fabric_get(path, cred):
    token = cred.get_token("https://api.fabric.microsoft.com/.default").token
    req = urllib.request.Request(f"{FABRIC_API}{path}")
    req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read().decode())


def _resolve_ids(cred):
    wsid = os.environ.get("FABRIC_WORKSPACE_ID")
    if not wsid:
        name = os.environ.get("FABRIC_WORKSPACE_NAME")
        wsid = next((w["id"] for w in _fabric_get("/workspaces", cred).get("value", [])
                     if w.get("displayName") == name), None)
        if not wsid:
            sys.exit(f"Workspace '{name}' not found; set FABRIC_WORKSPACE_ID.")
    lh_name = os.environ.get("FABRIC_LAKEHOUSE_NAME", "maf_lakehouse")
    lhid = next((lh["id"] for lh in _fabric_get(f"/workspaces/{wsid}/lakehouses", cred).get("value", [])
                 if lh.get("displayName") == lh_name), None)
    if not lhid:
        sys.exit(f"Lakehouse '{lh_name}' not found. Run 15_setup_fabric_workspace.py first.")
    return wsid, lhid


def main():
    import glob
    cred = DefaultAzureCredential()
    wsid, lhid = _resolve_ids(cred)
    storage_token = cred.get_token("https://storage.azure.com/.default").token
    opts = {"bearer_token": storage_token, "account_name": "onelake"}

    csvs = sorted(glob.glob(os.path.join(DATA_DIR, "*.csv")))
    if not csvs:
        sys.exit("No CSVs found. Run: python3 ../data/generate_data.py")

    for path in csvs:
        table = os.path.splitext(os.path.basename(path))[0]
        convert = None
        if table in COLUMN_TYPES:
            convert = pacsv.ConvertOptions(column_types=COLUMN_TYPES[table])
        data = pacsv.read_csv(path, convert_options=convert)
        uri = f"abfss://{wsid}@onelake.dfs.fabric.microsoft.com/{lhid}/Tables/{table}"
        write_deltalake(uri, data, mode="overwrite", storage_options=opts)
        print(f"  loaded Delta table '{table}': {data.num_rows} rows")

    print("\nDone. Tables/products, Tables/customers, Tables/sales are ready.")
    print("In the lakehouse, click 'Refresh' on Tables if they don't show immediately.")


if __name__ == "__main__":
    main()
