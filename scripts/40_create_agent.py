#!/usr/bin/env python3
"""
40 - Create (or version) the Foundry agent that queries Fabric OneLake data.

Uses the current Prompt-Agent API (azure-ai-projects >= 2.2):
    project.agents.create_version(agent_name=..., definition=PromptAgentDefinition(
        model=..., instructions=..., tools=[MicrosoftFabricPreviewTool(...)]))

Behavior:
  * If FABRIC_CONNECTION_NAME resolves to a connection -> creates a version WITH
    the Microsoft Fabric data agent tool (OBO / identity passthrough).
  * Otherwise -> creates a plain version and warns (lets you stand up the agent
    before the Fabric side exists; re-run after the connection is ready).

Each call creates a new *version* of AGENT_NAME; the latest version is served.

Env:    PROJECT_ENDPOINT, MODEL_DEPLOYMENT_NAME, AGENT_NAME, [FABRIC_CONNECTION_NAME]
Usage:  python3 40_create_agent.py
"""
import os
import sys

from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient
from azure.ai.projects.models import (
    PromptAgentDefinition,
    MicrosoftFabricPreviewTool,
    FabricDataAgentToolParameters,
    ToolProjectConnection,
)

try:  # auto-load .env from repo root if python-dotenv is installed
    from dotenv import load_dotenv, find_dotenv
    load_dotenv(find_dotenv(usecwd=True) or os.path.join(os.path.dirname(__file__), "..", ".env"))
except Exception:  # noqa: BLE001
    pass

INSTRUCTIONS = """\
You are the Contoso Retail data analyst. You answer questions about products,
customers, sales, revenue, orders, regions and segments.

For ANY question about this business data you MUST use the Microsoft Fabric tool
to query the lakehouse (tables: products, customers, sales). Never answer business
data questions from memory or assumptions.

The lakehouse schema is:
  products(ProductID, ProductName, Category, UnitPrice)
  customers(CustomerID, CustomerName, Region, Segment)
  sales(SaleID, OrderDate, CustomerID, ProductID, Quantity, UnitPrice, TotalAmount)

Be concise. Show key numbers, and briefly state how you derived them. If a request
is outside this data, say so instead of guessing.
"""


def main():
    endpoint = os.environ["PROJECT_ENDPOINT"]
    model = os.environ.get("MODEL_DEPLOYMENT_NAME", "gpt-5.4")
    agent_name = os.environ.get("AGENT_NAME", "fabric-onelake-analyst")
    conn_name = os.environ.get("FABRIC_CONNECTION_NAME")

    project = AIProjectClient(endpoint=endpoint, credential=DefaultAzureCredential())

    tools = []
    if conn_name:
        try:
            conn = project.connections.get(conn_name)
            tools = [
                MicrosoftFabricPreviewTool(
                    fabric_dataagent_preview=FabricDataAgentToolParameters(
                        project_connections=[ToolProjectConnection(project_connection_id=conn.id)]
                    )
                )
            ]
            print(f"Attaching Fabric tool via connection '{conn_name}' ({conn.id})")
        except Exception as e:  # noqa: BLE001
            print(f"WARNING: connection '{conn_name}' not found ({type(e).__name__}). "
                  f"Creating agent WITHOUT the Fabric tool.", file=sys.stderr)
    else:
        print("FABRIC_CONNECTION_NAME not set -> creating agent WITHOUT the Fabric tool.",
              file=sys.stderr)

    agent = project.agents.create_version(
        agent_name=agent_name,
        definition=PromptAgentDefinition(
            model=model,
            instructions=INSTRUCTIONS,
            tools=tools,
        ),
    )
    print(f"Agent ready: name={agent.name} version={agent.version} id={agent.id}")
    print(f"Fabric tool attached: {'yes' if tools else 'no'}")


if __name__ == "__main__":
    main()
