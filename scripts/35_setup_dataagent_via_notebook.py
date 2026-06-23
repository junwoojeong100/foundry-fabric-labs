#!/usr/bin/env python3
"""
35 - (EXPERIMENTAL) Configure + publish the Fabric Data Agent by running the
     Data Agent SDK inside a Fabric notebook job.

⚠️ Requires a **Spark-capable capacity**. On a minimal **F2** capacity the Spark
job fails to run ("System cancelled the Spark session"), so this script does NOT
work on F2 — use the **portal** flow in guide/04 to configure + publish instead.
This script is kept as a reference for F4+ / Trial capacities where Spark runs.

The Data Agent SDK only runs in the Fabric runtime (synapse/sempy), so it must be
executed as a Fabric notebook job rather than from a laptop.

Env:    FABRIC_WORKSPACE_ID, FABRIC_LAKEHOUSE_NAME, FABRIC_DATA_AGENT_NAME
Usage:  python3 35_setup_dataagent_via_notebook.py
"""
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request

from azure.identity import DefaultAzureCredential
from azure.storage.filedatalake import DataLakeServiceClient

try:
    from dotenv import load_dotenv, find_dotenv
    load_dotenv(find_dotenv(usecwd=True) or os.path.join(os.path.dirname(__file__), "..", ".env"))
except Exception:  # noqa: BLE001
    pass

API = "https://api.fabric.microsoft.com/v1"
WS = os.environ["FABRIC_WORKSPACE_ID"]
LH = os.environ.get("FABRIC_LAKEHOUSE_NAME", "maf_lakehouse")
DA_NAME = os.environ.get("FABRIC_DATA_AGENT_NAME", "maf-onelake-dataagent")
TABLES = ["products", "customers", "sales"]
INSTR = ("You are the Contoso Retail analyst. Tables: products, customers, sales. "
         "Revenue = SUM(sales.TotalAmount); join products/customers by their IDs.")
RESULT_FILE = "_da_setup_result.txt"
import time as _t
NB_NAME = "maf-da-setup-%d" % int(_t.time())
_CRED = DefaultAzureCredential()


def _tok():
    return _CRED.get_token("https://api.fabric.microsoft.com/.default").token


def _call(method, url, body=None):
    data = (b"" if body is None else json.dumps(body).encode())
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {_tok()}")
    req.add_header("Content-Type", "application/json")
    try:
        r = urllib.request.urlopen(req)
        b = r.read().decode()
        return r.status, dict(r.getheaders()), (json.loads(b) if b else {})
    except urllib.error.HTTPError as e:
        b = e.read().decode()
        try:
            return e.code, dict(e.getheaders()), json.loads(b)
        except Exception:  # noqa: BLE001
            return e.code, dict(e.getheaders()), b


def _lakehouse_id():
    _, _, d = _call("GET", f"{API}/workspaces/{WS}/lakehouses")
    return next(lh["id"] for lh in d["value"] if lh["displayName"] == LH)


def _notebook_ipynb(lh_id):
    out_rel = f"Files/{RESULT_FILE}"
    src = [
        f"WS={WS!r}; LH={LH!r}; DA_NAME={DA_NAME!r}; TABLES={TABLES!r}; INSTR={INSTR!r}",
        f"OUT={out_rel!r}",
        "log=[]",
        "def w(m): log.append(str(m))",
        "try:",
        "    try:",
        "        from fabric.dataagent.client import FabricDataAgentManagement; w('import: preinstalled')",
        "    except Exception:",
        "        import subprocess,sys",
        "        subprocess.check_call([sys.executable,'-m','pip','install','-q','fabric-data-agent-sdk'])",
        "        from fabric.dataagent.client import FabricDataAgentManagement; w('import: pip')",
        "    da=FabricDataAgentManagement(DA_NAME, workspace=WS)",
        "    da.update_configuration(instructions=INSTR); w('update_configuration ok')",
        "    dss=da.get_datasources(); w('existing datasources: %d'%len(dss))",
        "    ds = dss[0] if dss else da.add_datasource(LH, workspace_id_or_name=WS, type='lakehouse')",
        "    w('datasource ready')",
        "    for tbl in TABLES:",
        "        try: ds.select('dbo', tbl); w('select dbo.%s ok'%tbl)",
        "        except Exception as e: w('select %s ERR: %r'%(tbl,e))",
        "    da.publish(description='MAF OneLake demo data agent'); w('PUBLISHED ok')",
        "except Exception:",
        "    import traceback; w('FATAL:\\n'+traceback.format_exc())",
        "content='\\n'.join(log)",
        "try:",
        "    import notebookutils; notebookutils.fs.put(OUT, content, True)",
        "except Exception:",
        "    import mssparkutils; mssparkutils.fs.put(OUT, content, True)",
        "print(content)",
    ]
    nb = {"cells": [{"cell_type": "code", "source": src, "metadata": {}, "outputs": [], "execution_count": None}],
          "metadata": {"language_info": {"name": "python"},
                       "kernelspec": {"name": "synapse_pyspark", "display_name": "Synapse PySpark"},
                       "dependencies": {"lakehouse": {
                           "default_lakehouse": lh_id,
                           "default_lakehouse_name": LH,
                           "default_lakehouse_workspace_id": WS,
                           "known_lakehouses": [{"id": lh_id}]}}},
          "nbformat": 4, "nbformat_minor": 5}
    return base64.b64encode(json.dumps(nb).encode()).decode()


def _wait_lro(headers):
    loc = headers.get("Location") or headers.get("location")
    if not loc:
        return
    for _ in range(60):
        time.sleep(int(headers.get("Retry-After", 5)) or 5)
        _, _, body = _call("GET", loc)
        if (body or {}).get("status") in ("Succeeded", "Completed"):
            return
        if (body or {}).get("status") in ("Failed", "Cancelled"):
            sys.exit(f"LRO {body}")


def _read_result(lh_id):
    try:
        svc = DataLakeServiceClient("https://onelake.dfs.fabric.microsoft.com", credential=_CRED)
        fc = svc.get_file_system_client(WS).get_file_client(f"{lh_id}/Files/{RESULT_FILE}")
        return fc.download_file().readall().decode()
    except Exception as e:  # noqa: BLE001
        return f"(could not read result file: {e})"


def main():
    lh_id = _lakehouse_id()
    # idempotency: remove stale setup notebook
    _, _, existing = _call("GET", f"{API}/workspaces/{WS}/notebooks")
    for i in (existing or {}).get("value", []):
        if str(i.get("displayName","")).startswith("maf-da-setup"):
            _call("DELETE", f"{API}/workspaces/{WS}/notebooks/{i['id']}")

    print(f"Creating setup notebook ...")
    st, h, body = _call("POST", f"{API}/workspaces/{WS}/notebooks", {
        "displayName": NB_NAME,
        "definition": {"format": "ipynb",
                       "parts": [{"path": "notebook-content.ipynb",
                                  "payload": _notebook_ipynb(lh_id), "payloadType": "InlineBase64"}]}})
    if st == 202:
        _wait_lro(h)
        _, _, items = _call("GET", f"{API}/workspaces/{WS}/notebooks")
        nb_id = next(i["id"] for i in items["value"] if i["displayName"] == NB_NAME)
    elif st in (200, 201):
        nb_id = body["id"]
    else:
        sys.exit(f"Notebook create failed (HTTP {st}): {body}")
    print(f"Notebook {nb_id}. Running job (Spark start can take minutes) ...")

    st, h, body = _call("POST", f"{API}/workspaces/{WS}/items/{nb_id}/jobs/instances?jobType=RunNotebook", {})
    if st != 202:
        sys.exit(f"Run failed (HTTP {st}): {body}")
    job_url = h.get("Location") or h.get("location")
    final = "Unknown"
    for _ in range(80):
        time.sleep(15)
        _, _, jb = _call("GET", job_url)
        final = (jb or {}).get("status")
        print(f"  job status: {final}")
        if final in ("Completed", "Failed", "Cancelled", "Deduped"):
            break

    print("\n===== notebook result (from OneLake) =====")
    print(_read_result(lh_id))
    if final != "Completed":
        sys.exit(f"\nJob ended: {final}")


if __name__ == "__main__":
    main()
