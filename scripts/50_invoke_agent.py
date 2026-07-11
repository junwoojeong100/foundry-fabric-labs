#!/usr/bin/env python3
"""
50 - Ask the Foundry agent a question (and let it call the Fabric data agent).

Uses the Responses API with an agent reference. When the agent has the Microsoft
Fabric tool, the call runs On-Behalf-Of the signed-in user, so THIS user must have
READ access to the Fabric data agent and its underlying lakehouse tables.

Env:    PROJECT_ENDPOINT, AGENT_NAME
Usage:  python3 scripts/50_invoke_agent.py "What is the top selling product by revenue?"
        python3 scripts/50_invoke_agent.py     # runs a few sample questions
"""
import json
import os
import sys
from decimal import Decimal

from azure.identity import AzureCliCredential
from azure.ai.projects import AIProjectClient
from azure.core.exceptions import AzureError
from dotenv import find_dotenv, load_dotenv
from openai import OpenAIError

load_dotenv(find_dotenv(usecwd=True) or os.path.join(os.path.dirname(__file__), "..", ".env"))

SAMPLES = [
    "What are the top 3 products by total revenue?",
    "Rank all regions by total revenue.",
    "How many sales transactions occurred in June 2026, and what was total revenue?",
]
SAMPLE_FORMATS = [
    (
        'Return only valid JSON with no markdown or commentary, using exactly this '
        'schema: {"rows":[{"rank":1,"product":"string","revenue":0.0}]}. '
        "Include exactly 3 rows."
    ),
    (
        'Return only valid JSON with no markdown or commentary, using exactly this '
        'schema: {"rows":[{"rank":1,"region":"string","revenue":0.0}]}. '
        "Include exactly 4 rows."
    ),
    (
        'Return only valid JSON with no markdown or commentary, using exactly this '
        'schema: {"transaction_count":0,"total_revenue":0.0}.'
    ),
]
RANKED_EXPECTATIONS = [
    (
        "product",
        [
            ("Contoso Ultrabook 14", Decimal("169059.00")),
            ("Contoso Ultrabook 16", Decimal("161096.00")),
            ("Contoso 4K Monitor", Decimal("58293.00")),
        ],
    ),
    (
        "region",
        [
            ("East", Decimal("181772.27")),
            ("West", Decimal("160484.48")),
            ("Central", Decimal("120712.67")),
            ("South", Decimal("79895.69")),
        ],
    ),
]


def _required_env(name):
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"Set {name} in .env.")
    return value


def _reject_json_constant(value):
    raise ValueError(f"Invalid JSON numeric constant: {value}")


def _unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON field: {key}")
        result[key] = value
    return result


def _load_json_answer(answer):
    try:
        payload = json.loads(
            answer,
            parse_float=Decimal,
            parse_constant=_reject_json_constant,
            object_pairs_hook=_unique_json_object,
        )
    except (TypeError, ValueError) as exc:
        raise RuntimeError(f"Deterministic answer is not strict JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise RuntimeError("Deterministic answer must be a JSON object.")
    return payload


def _decimal_field(value, field):
    if isinstance(value, bool) or not isinstance(value, (int, Decimal)):
        raise RuntimeError(f"Deterministic field '{field}' must be a JSON number.")
    return Decimal(value)


def _validate_ranked_answer(payload, label_key, expected):
    if set(payload) != {"rows"} or not isinstance(payload["rows"], list):
        raise RuntimeError("Deterministic ranked answer must contain only a rows array.")
    rows = payload["rows"]
    if len(rows) != len(expected):
        raise RuntimeError(
            f"Deterministic ranked answer returned {len(rows)} rows; "
            f"expected {len(expected)}."
        )

    required_keys = {"rank", label_key, "revenue"}
    for rank, (row, (label, revenue)) in enumerate(zip(rows, expected), start=1):
        if not isinstance(row, dict) or set(row) != required_keys:
            raise RuntimeError(
                f"Deterministic row {rank} must contain exactly {sorted(required_keys)}."
            )
        if type(row["rank"]) is not int or row["rank"] != rank:
            raise RuntimeError(f"Deterministic row {rank} has an invalid rank.")
        if type(row[label_key]) is not str or row[label_key] != label:
            raise RuntimeError(
                f"Deterministic row {rank} expected {label_key}={label!r}."
            )
        actual_revenue = _decimal_field(row["revenue"], "revenue")
        if actual_revenue != revenue:
            raise RuntimeError(
                f"Deterministic row {rank} expected revenue {revenue}, "
                f"got {actual_revenue}."
            )


def _validate_sample_answer(index, answer):
    payload = _load_json_answer(answer)
    if index < len(RANKED_EXPECTATIONS):
        label_key, expected = RANKED_EXPECTATIONS[index]
        _validate_ranked_answer(payload, label_key, expected)
        return
    required_keys = {"transaction_count", "total_revenue"}
    if set(payload) != required_keys:
        raise RuntimeError(
            f"Deterministic June answer must contain exactly {sorted(required_keys)}."
        )
    if type(payload["transaction_count"]) is not int or payload["transaction_count"] != 29:
        raise RuntimeError("Deterministic June transaction_count must equal 29.")
    total_revenue = _decimal_field(payload["total_revenue"], "total_revenue")
    if total_revenue != Decimal("50334.88"):
        raise RuntimeError(
            "Deterministic June total_revenue must equal 50334.88, "
            f"got {total_revenue}."
        )


def _validate_fabric_tool_output(items):
    calls = {}
    outputs = {}
    for item in items:
        item_type = getattr(item, "type", "")
        call_id = getattr(item, "call_id", None)
        if not call_id:
            continue
        if item_type == "fabric_dataagent_preview_call":
            calls[call_id] = getattr(item, "status", None)
        elif item_type == "fabric_dataagent_preview_call_output":
            outputs[call_id] = getattr(item, "status", None)

    if any(
        status == "completed" and outputs.get(call_id) == "completed"
        for call_id, status in calls.items()
    ):
        return
    raise RuntimeError(
        "The response completed without a matching completed Fabric tool call/output "
        f"(calls={calls}, outputs={outputs})."
    )


def ask(openai_client, agent_name, question, force_tool):
    conversation = openai_client.conversations.create()
    extra = {"agent_reference": {"name": agent_name, "type": "agent_reference"}}
    kwargs = {
        "input": question,
        "conversation": conversation.id,
        "extra_body": extra,
    }
    try:
        if force_tool:
            kwargs["tool_choice"] = "required"  # force the Fabric tool to be used
        resp = openai_client.responses.create(**kwargs)
        if getattr(resp, "status", None) != "completed":
            raise RuntimeError(
                "The agent response did not complete "
                f"(status={getattr(resp, 'status', None)!r})."
            )
        if force_tool:
            _validate_fabric_tool_output(resp.output)
        if not resp.output_text:
            raise RuntimeError("The agent returned no text output.")
        return resp.output_text
    finally:
        openai_client.conversations.delete(conversation.id)


def main():
    endpoint = _required_env("PROJECT_ENDPOINT")
    agent_name = (
        os.environ.get("AGENT_NAME", "").strip() or "fabric-onelake-analyst"
    )
    # When the agent has the Fabric tool, force its use for reliable grounding.
    force_tool = os.environ.get("FORCE_TOOL", "0") == "1"

    if len(sys.argv) > 1:
        question = " ".join(sys.argv[1:]).strip()
        if not question:
            sys.exit("Question must not be empty.")
        questions = [(question, question, None)]
    else:
        if not force_tool:
            sys.exit("Set FORCE_TOOL=1 when running the deterministic sample suite.")
        questions = [
            (question, f"{question} {SAMPLE_FORMATS[index]}", index)
            for index, question in enumerate(SAMPLES)
        ]

    failed = False
    with AIProjectClient(endpoint=endpoint, credential=AzureCliCredential()) as project:
        with project.get_openai_client() as openai_client:
            for display_question, request, sample_index in questions:
                print(f"\nQ: {display_question}", flush=True)
                try:
                    answer = ask(openai_client, agent_name, request, force_tool)
                    if sample_index is not None:
                        _validate_sample_answer(sample_index, answer)
                    print(f"A: {answer}")
                except (AzureError, OpenAIError, RuntimeError) as exc:
                    failed = True
                    print(
                        f"!! call failed: {type(exc).__name__}: {str(exc)[:500]}",
                        file=sys.stderr,
                    )
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
