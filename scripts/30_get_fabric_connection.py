#!/usr/bin/env python3
"""
30 - Resolve the Foundry "Microsoft Fabric" connection and print its connection ID.

Create the connection either:
  * in the agent UI: Add knowledge > Microsoft Fabric > New connection, or
  * with scripts/32_create_fabric_connection.sh.

Use these custom keys and select "Is Secret" in the UI:
    workspace-id = <FABRIC_WORKSPACE_ID>
    artifact-id  = <FABRIC_DATA_AGENT_ID>
Both GUIDs come from the *published* data agent URL:
    https://fabric.microsoft.com/groups/<workspace-id>/aiskills/<artifact-id>

This helper looks the connection up by name and prints its full resource ID.

Env:    PROJECT_ENDPOINT, FABRIC_CONNECTION_NAME
Usage:  python3 scripts/30_get_fabric_connection.py
"""
import os
import sys

from azure.ai.projects import AIProjectClient
from azure.core.exceptions import HttpResponseError
from azure.identity import AzureCliCredential
from dotenv import find_dotenv, load_dotenv

load_dotenv(find_dotenv(usecwd=True) or os.path.join(os.path.dirname(__file__), "..", ".env"))


def _required_env(name):
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"Set {name} in .env.")
    return value


def main():
    endpoint = _required_env("PROJECT_ENDPOINT")
    name = os.environ.get("FABRIC_CONNECTION_NAME", "").strip() or "fabric-onelake-conn"

    with AIProjectClient(endpoint=endpoint, credential=AzureCliCredential()) as project:
        try:
            conn = project.connections.get(name)
        except HttpResponseError as exc:
            print(f"Connection '{name}' lookup failed: {exc}", file=sys.stderr)
            if exc.status_code == 404:
                print(
                    "Create it through Add knowledge or run "
                    "./scripts/32_create_fabric_connection.sh.",
                    file=sys.stderr,
                )
            else:
                print(
                    "Verify PROJECT_ENDPOINT, Azure CLI user login, and Foundry RBAC.",
                    file=sys.stderr,
                )
            sys.exit(1)

        print(f"name      : {conn.name}")
        print(f"id        : {conn.id}")
        print(f"category  : {getattr(conn, 'category', getattr(conn, 'type', '?'))}")
        print("\nOptional export for direct REST examples:")
        print(f'  export FABRIC_PROJECT_CONNECTION_ID="{conn.id}"')


if __name__ == "__main__":
    main()
