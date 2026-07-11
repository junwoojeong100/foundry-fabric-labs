#!/usr/bin/env bash
# 32 - Create the Foundry "Microsoft Fabric" connection through ARM.
#
# The Foundry agent UI can create this connection through:
# Add knowledge > Microsoft Fabric > New connection.
# This script is the repeatable automation alternative.
#
# Verified working schema: category=CustomKeys, authType=CustomKeys, with
# workspace-id + artifact-id stored as keys. The Fabric tool reads these keys
# and calls the published Fabric data agent On-Behalf-Of the signed-in user.
#
# Requires: Foundry User for project data-plane use, plus management-plane write
# permission on the project connection resource (for example, Azure Contributor
# or Foundry Owner) for this ARM PUT operation.
# Env (.env): AZURE_SUBSCRIPTION_ID, AZURE_RESOURCE_GROUP, FOUNDRY_ACCOUNT_NAME,
#             FOUNDRY_PROJECT_NAME, FABRIC_CONNECTION_NAME,
#             FABRIC_WORKSPACE_ID, FABRIC_DATA_AGENT_ID
# Usage:      ./scripts/32_create_fabric_connection.sh
set -euo pipefail
cd "$(dirname "$0")"
set -a; [ -f ../.env ] && . ../.env; set +a

: "${AZURE_SUBSCRIPTION_ID:?}"; : "${AZURE_RESOURCE_GROUP:?}"
: "${FOUNDRY_ACCOUNT_NAME:?}";  : "${FOUNDRY_PROJECT_NAME:?}"
: "${FABRIC_CONNECTION_NAME:?}"
: "${FABRIC_WORKSPACE_ID:?Set FABRIC_WORKSPACE_ID (Fabric workspace GUID)}"
: "${FABRIC_DATA_AGENT_ID:?Set FABRIC_DATA_AGENT_ID (published data agent artifact GUID)}"

UUID_RE='^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$'
for value in "$AZURE_SUBSCRIPTION_ID" "$FABRIC_WORKSPACE_ID" "$FABRIC_DATA_AGENT_ID"; do
  if [[ ! "$value" =~ $UUID_RE ]]; then
    echo "Subscription, workspace, and artifact IDs must be GUIDs: $value" >&2
    exit 1
  fi
done

API_VERSION=2025-06-01
URL="https://management.azure.com/subscriptions/${AZURE_SUBSCRIPTION_ID}/resourceGroups/${AZURE_RESOURCE_GROUP}/providers/Microsoft.CognitiveServices/accounts/${FOUNDRY_ACCOUNT_NAME}/projects/${FOUNDRY_PROJECT_NAME}/connections/${FABRIC_CONNECTION_NAME}?api-version=${API_VERSION}"

BODY=$(cat <<JSON
{
  "properties": {
    "category": "CustomKeys",
    "authType": "CustomKeys",
    "target": "https://fabric.microsoft.com/groups/${FABRIC_WORKSPACE_ID}/aiskills/${FABRIC_DATA_AGENT_ID}",
    "isSharedToAll": false,
    "credentials": { "keys": { "workspace-id": "${FABRIC_WORKSPACE_ID}", "artifact-id": "${FABRIC_DATA_AGENT_ID}" } },
    "metadata": {
      "fabric-workspace-id": "${FABRIC_WORKSPACE_ID}",
      "fabric-data-agent-id": "${FABRIC_DATA_AGENT_ID}"
    }
  }
}
JSON
)

echo "Creating Microsoft Fabric connection '${FABRIC_CONNECTION_NAME}' on ${FOUNDRY_PROJECT_NAME} ..."
az rest --method put --url "$URL" --body "$BODY" \
  --query "{name:name, category:properties.category, authType:properties.authType}" -o jsonc

echo "Done. Next: python3 scripts/40_create_agent.py  (attaches the Fabric tool)"
