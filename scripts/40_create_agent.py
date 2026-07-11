#!/usr/bin/env python3
"""
40 - Create (or version) the Foundry agent that queries Fabric OneLake data.

Uses the current Prompt-Agent API (azure-ai-projects >= 2.2):
    project.agents.create_version(agent_name=..., definition=PromptAgentDefinition(
        model=..., instructions=..., tools=[MicrosoftFabricPreviewTool(...)]))

Behavior:
  * Resolves FABRIC_CONNECTION_NAME and creates a version WITH the Microsoft
    Fabric data agent tool (OBO / identity passthrough).
  * Validates the CustomKeys type and any nonsecret Fabric IDs exposed through
    automation metadata or the connection target.
  * Fails clearly if the connection is missing. It never creates a misleading
    plain agent without the Fabric tool.

Each call creates a new *version* of AGENT_NAME; the latest version is served.

Env:    PROJECT_ENDPOINT, MODEL_DEPLOYMENT_NAME, AGENT_NAME,
        FABRIC_CONNECTION_NAME, FABRIC_WORKSPACE_ID, FABRIC_DATA_AGENT_ID
Usage:  python3 scripts/40_create_agent.py
"""
import os
import re
import sys

from azure.ai.projects import AIProjectClient
from azure.ai.projects.models import (
    FabricDataAgentToolParameters,
    MicrosoftFabricPreviewTool,
    PromptAgentDefinition,
    ToolProjectConnection,
)
from azure.core.exceptions import HttpResponseError
from azure.identity import AzureCliCredential
from dotenv import find_dotenv, load_dotenv

load_dotenv(find_dotenv(usecwd=True) or os.path.join(os.path.dirname(__file__), "..", ".env"))

INSTRUCTIONS = """\
You are the Contoso Retail data analyst. You answer questions about products,
customers, sales, revenue, orders, regions and segments.

For ANY question about this business data you MUST use the Microsoft Fabric tool
to query the lakehouse (tables: products, customers, sales). Never answer business
data questions from memory or assumptions.

If the user asks in a language other than English, translate the analytical intent
to English for the Fabric tool, then answer in the user's language.

The lakehouse schema is:
  products(ProductID, ProductName, Category, UnitPrice)
  customers(CustomerID, CustomerName, Region, Segment)
  sales(SaleID, OrderDate, CustomerID, ProductID, Quantity, UnitPrice, TotalAmount)

Be concise. Show key numbers, and briefly state how you derived them. If a request
is outside this data, say so instead of guessing.
"""
UUID_RE = re.compile(
    r"(?i)[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
)
WORKSPACE_METADATA_KEY = "fabric-workspace-id"
DATA_AGENT_METADATA_KEY = "fabric-data-agent-id"


def _required_env(name):
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"Set {name} in .env.")
    return value


def _validate_connection(conn, workspace_id, data_agent_id):
    raw_type = getattr(conn, "type", None)
    connection_type = getattr(raw_type, "value", raw_type)
    if connection_type != "CustomKeys":
        raise ValueError(f"expected type 'CustomKeys', got {connection_type!r}")

    expected_ids = {workspace_id.casefold(), data_agent_id.casefold()}
    metadata = getattr(conn, "metadata", None) or {}
    metadata_ids = {
        key: str(metadata.get(key, "")).strip().casefold()
        for key in (WORKSPACE_METADATA_KEY, DATA_AGENT_METADATA_KEY)
        if metadata.get(key)
    }
    if metadata_ids:
        if set(metadata_ids) != {WORKSPACE_METADATA_KEY, DATA_AGENT_METADATA_KEY}:
            raise ValueError(f"incomplete Fabric ID metadata: {metadata_ids}")
        if set(metadata_ids.values()) != expected_ids:
            raise ValueError(f"Fabric ID metadata doesn't match .env: {metadata_ids}")
        return "automation metadata"

    target = str(getattr(conn, "target", None) or "").rstrip("/")
    target_ids = {value.casefold() for value in UUID_RE.findall(target)}
    if target_ids:
        if not expected_ids.issubset(target_ids):
            raise ValueError(
                f"target IDs don't match .env: target={target!r}"
            )
        return "connection target"
    return None


def main():
    endpoint = _required_env("PROJECT_ENDPOINT")
    model = _required_env("MODEL_DEPLOYMENT_NAME")
    agent_name = (
        os.environ.get("AGENT_NAME", "").strip() or "fabric-onelake-analyst"
    )
    conn_name = _required_env("FABRIC_CONNECTION_NAME")
    workspace_id = _required_env("FABRIC_WORKSPACE_ID")
    data_agent_id = _required_env("FABRIC_DATA_AGENT_ID")

    with AIProjectClient(endpoint=endpoint, credential=AzureCliCredential()) as project:
        try:
            conn = project.connections.get(conn_name)
        except HttpResponseError as exc:
            print(
                f"Connection '{conn_name}' lookup failed: {exc}",
                file=sys.stderr,
            )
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

        try:
            verified_by = _validate_connection(conn, workspace_id, data_agent_id)
        except ValueError as exc:
            print(
                f"Connection '{conn_name}' doesn't match the configured Fabric "
                f"Data Agent: {exc}.",
                file=sys.stderr,
            )
            print(
                "Recreate it with ./scripts/32_create_fabric_connection.sh.",
                file=sys.stderr,
            )
            sys.exit(1)
        if verified_by:
            print(f"Verified Fabric connection IDs through {verified_by}.")
        else:
            print(
                "Connection is CustomKeys, but this portal-created connection does "
                "not expose its secret Fabric IDs. The scripts/50 E2E test is required "
                "to verify the selected Data Agent."
            )

        tools = [
            MicrosoftFabricPreviewTool(
                fabric_dataagent_preview=FabricDataAgentToolParameters(
                    project_connections=[ToolProjectConnection(project_connection_id=conn.id)]
                )
            )
        ]
        print(f"Attaching Fabric tool via connection '{conn_name}' ({conn.id})")

        agent = project.agents.create_version(
            agent_name=agent_name,
            definition=PromptAgentDefinition(
                model=model,
                instructions=INSTRUCTIONS,
                tools=tools,
            ),
        )
        print(f"Agent ready: name={agent.name} version={agent.version} id={agent.id}")
        print("Fabric tool attached: yes")


if __name__ == "__main__":
    main()
