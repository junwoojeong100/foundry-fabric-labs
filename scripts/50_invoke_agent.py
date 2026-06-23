#!/usr/bin/env python3
"""
50 - Ask the Foundry agent a question (and let it call the Fabric data agent).

Uses the Responses API with an agent reference. When the agent has the Microsoft
Fabric tool, the call runs On-Behalf-Of the signed-in user, so THIS user must have
READ access to the Fabric data agent and its underlying lakehouse tables.

Env:    PROJECT_ENDPOINT, AGENT_NAME
Usage:  python3 50_invoke_agent.py "What is the top selling product by revenue?"
        python3 50_invoke_agent.py            # runs a few sample questions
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

SAMPLES = [
    "What are the top 3 products by total revenue?",
    "Which region has the highest sales, and by how much?",
    "How many orders were placed last month and what was the total amount?",
]


def ask(openai_client, agent_name, question, force_tool):
    extra = {"agent_reference": {"name": agent_name, "type": "agent_reference"}}
    kwargs = {"input": question, "extra_body": extra}
    if force_tool:
        kwargs["tool_choice"] = "required"  # force the Fabric tool to be used
    resp = openai_client.responses.create(**kwargs)
    return resp.output_text


def main():
    endpoint = os.environ["PROJECT_ENDPOINT"]
    agent_name = os.environ.get("AGENT_NAME", "fabric-onelake-analyst")
    # When the agent has the Fabric tool, force its use for reliable grounding.
    force_tool = os.environ.get("FORCE_TOOL", "0") == "1"

    questions = [" ".join(sys.argv[1:])] if len(sys.argv) > 1 else SAMPLES

    project = AIProjectClient(endpoint=endpoint, credential=DefaultAzureCredential())
    openai_client = project.get_openai_client()

    for q in questions:
        print(f"\nQ: {q}")
        try:
            print(f"A: {ask(openai_client, agent_name, q, force_tool)}")
        except Exception as e:  # noqa: BLE001
            print(f"!! call failed: {type(e).__name__}: {str(e)[:300]}")


if __name__ == "__main__":
    main()
