#!/usr/bin/env python3
"""
30 - Resolve the Foundry "Microsoft Fabric" connection and print its connection ID.

The connection itself is created once in the Foundry portal (verified path):
    Foundry portal > your project > Management center > Connected resources
    > + New connection > Microsoft Fabric
        workspace-id = <FABRIC_WORKSPACE_ID>   (Is secret)
        artifact-id  = <FABRIC_DATA_AGENT_ID>  (Is secret)
        name         = <FABRIC_CONNECTION_NAME>
Both GUIDs come from the *published* data agent URL:
    https://fabric.microsoft.com/groups/<workspace-id>/aiskills/<artifact-id>

This helper just looks the connection up by name and prints the full ID that
scripts 40/50 need (FABRIC_PROJECT_CONNECTION_ID).

Env:    PROJECT_ENDPOINT, FABRIC_CONNECTION_NAME
Usage:  python3 30_get_fabric_connection.py
"""
import os
import sys

from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient

try:  # auto-load .env from repo root if python-dotenv is installed
    from dotenv import load_dotenv, find_dotenv
    load_dotenv(find_dotenv(usecwd=True) or os.path.join(os.path.dirname(__file__), "..", ".env"))
except Exception:  # noqa: BLE001
    pass


def main():
    endpoint = os.environ["PROJECT_ENDPOINT"]
    name = os.environ.get("FABRIC_CONNECTION_NAME", "fabric-onelake-conn")

    project = AIProjectClient(endpoint=endpoint, credential=DefaultAzureCredential())
    try:
        conn = project.connections.get(name)
    except Exception as e:  # noqa: BLE001
        print(f"Connection '{name}' not found ({type(e).__name__}).")
        print("Create it in the portal first (see the docstring at the top of this file).")
        sys.exit(1)

    print(f"name      : {conn.name}")
    print(f"id        : {conn.id}")
    print(f"category  : {getattr(conn, 'category', getattr(conn, 'type', '?'))}")
    print("\nExport it for the next scripts:")
    print(f'  export FABRIC_PROJECT_CONNECTION_ID="{conn.id}"')


if __name__ == "__main__":
    main()
