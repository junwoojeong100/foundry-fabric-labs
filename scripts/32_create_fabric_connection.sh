#!/usr/bin/env bash
# 32 - Create the Foundry "Microsoft Fabric" connection (CODE-ONLY).
#
# The Microsoft Fabric data agent connection is NOT creatable in the Foundry
# portal UI (the docs list it as "Connection creation is supported only through
# code"). This script creates it via the ARM control plane.
#
# Verified working schema: category=CustomKeys, authType=CustomKeys, with
# workspace-id + artifact-id stored as keys. The Fabric tool reads these keys
# and calls the published Fabric data agent On-Behalf-Of the signed-in user.
#
# Requires: Foundry User / Contributor on the project (connection write).
# Env (.env): AZURE_SUBSCRIPTION_ID, AZURE_RESOURCE_GROUP, FOUNDRY_ACCOUNT_NAME,
#             FOUNDRY_PROJECT_NAME, FABRIC_CONNECTION_NAME,
#             FABRIC_WORKSPACE_ID, FABRIC_DATA_AGENT_ID
# Usage:      ./32_create_fabric_connection.sh
set -euo pipefail
cd "$(dirname "$0")"
set -a; [ -f ../.env ] && . ../.env; set +a

: "${AZURE_SUBSCRIPTION_ID:?}"; : "${AZURE_RESOURCE_GROUP:?}"
: "${FOUNDRY_ACCOUNT_NAME:?}";  : "${FOUNDRY_PROJECT_NAME:?}"
: "${FABRIC_CONNECTION_NAME:?}"
: "${FABRIC_WORKSPACE_ID:?Set FABRIC_WORKSPACE_ID (Fabric workspace GUID)}"
: "${FABRIC_DATA_AGENT_ID:?Set FABRIC_DATA_AGENT_ID (published data agent artifact GUID)}"

URL="https://management.azure.com/subscriptions/${AZURE_SUBSCRIPTION_ID}/resourceGroups/${AZURE_RESOURCE_GROUP}/providers/Microsoft.CognitiveServices/accounts/${FOUNDRY_ACCOUNT_NAME}/projects/${FOUNDRY_PROJECT_NAME}/connections/${FABRIC_CONNECTION_NAME}?api-version=2025-04-01-preview"

BODY=$(cat <<JSON
{
  "properties": {
    "category": "CustomKeys",
    "authType": "CustomKeys",
    "target": "https://fabric.microsoft.com/groups/${FABRIC_WORKSPACE_ID}/aiskills/${FABRIC_DATA_AGENT_ID}",
    "isSharedToAll": false,
    "credentials": { "keys": { "workspace-id": "${FABRIC_WORKSPACE_ID}", "artifact-id": "${FABRIC_DATA_AGENT_ID}" } },
    "metadata": {}
  }
}
JSON
)

echo "Creating Microsoft Fabric connection '${FABRIC_CONNECTION_NAME}' on ${FOUNDRY_PROJECT_NAME} ..."
echo "$BODY" | az rest --method put --url "$URL" --body @- \
  --query "{name:name, category:properties.category, authType:properties.authType}" -o jsonc

echo "Done. Next: python3 40_create_agent.py  (attaches the Fabric tool)"
