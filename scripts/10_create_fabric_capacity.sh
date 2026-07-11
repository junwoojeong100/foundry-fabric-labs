#!/usr/bin/env bash
# 10 - Create a Microsoft Fabric capacity (paid F-SKU path).
#
# Prereq: az login; resource-group Contributor for deployment. If Microsoft.Fabric
#         isn't registered, the caller also needs provider registration permission.
# Cost:   Pricing varies by region. F SKUs bill per second (one-minute minimum).
#         PAUSE or DELETE the capacity when not in use (see bottom of file).
#
# Usage:  ./scripts/10_create_fabric_capacity.sh
set -euo pipefail
cd "$(dirname "$0")"

# auto-load repo-root .env (exporting each var) if present
set -a; [ -f ../.env ] && . ../.env; set +a

: "${AZURE_SUBSCRIPTION_ID:?set in .env}"
: "${AZURE_RESOURCE_GROUP:?set in .env}"
: "${FABRIC_CAPACITY_NAME:?set in .env}"
: "${FABRIC_CAPACITY_SKU:=F2}"
: "${FABRIC_CAPACITY_LOCATION:?set in .env}"
: "${FABRIC_CAPACITY_ADMIN:?set in .env}"

if [[ ! "$FABRIC_CAPACITY_NAME" =~ ^[a-z][a-z0-9]{2,62}$ ]]; then
  echo "FABRIC_CAPACITY_NAME must match ^[a-z][a-z0-9]{2,62}$." >&2
  exit 1
fi

az account set --subscription "$AZURE_SUBSCRIPTION_ID"
if ! az group show --name "$AZURE_RESOURCE_GROUP" >/dev/null 2>&1; then
  echo "Resource group '$AZURE_RESOURCE_GROUP' does not exist." >&2
  echo "Create it first or set AZURE_RESOURCE_GROUP to the Foundry resource group." >&2
  exit 1
fi

provider_state=$(az provider show -n Microsoft.Fabric --query registrationState -o tsv)
if [ "$provider_state" != "Registered" ]; then
  echo "==> Registering Microsoft.Fabric provider..."
  az provider register -n Microsoft.Fabric >/dev/null
  for _ in $(seq 1 60); do
    [ "$(az provider show -n Microsoft.Fabric --query registrationState -o tsv)" = "Registered" ] && break
    echo "    waiting for provider registration..."; sleep 10
  done
  if [ "$(az provider show -n Microsoft.Fabric --query registrationState -o tsv)" != "Registered" ]; then
    echo "Microsoft.Fabric provider registration did not finish within 10 minutes." >&2
    exit 1
  fi
else
  echo "==> Microsoft.Fabric provider is already registered."
fi

echo "==> Creating $FABRIC_CAPACITY_SKU capacity '$FABRIC_CAPACITY_NAME' in ${FABRIC_CAPACITY_LOCATION}..."
az deployment group create \
  --resource-group "$AZURE_RESOURCE_GROUP" \
  --name "fabric-capacity-deployment" \
  --template-file bicep/fabric-capacity.bicep \
  --parameters name="$FABRIC_CAPACITY_NAME" \
               location="$FABRIC_CAPACITY_LOCATION" \
               skuName="$FABRIC_CAPACITY_SKU" \
               adminMembers="[\"$FABRIC_CAPACITY_ADMIN\"]" \
  --query "properties.outputs" -o jsonc

cat <<EOF

Done. Next:
  python3 scripts/15_setup_fabric_workspace.py
  (creates/assigns workspace '${FABRIC_WORKSPACE_NAME:-<name>}' and creates the Lakehouse)

Cost control (capacity bills while Active; suspend or delete when idle):
  Suspend: az rest --method post --url "https://management.azure.com/subscriptions/$AZURE_SUBSCRIPTION_ID/resourceGroups/$AZURE_RESOURCE_GROUP/providers/Microsoft.Fabric/capacities/$FABRIC_CAPACITY_NAME/suspend?api-version=2023-11-01"
  Resume:  az rest --method post --url "https://management.azure.com/subscriptions/$AZURE_SUBSCRIPTION_ID/resourceGroups/$AZURE_RESOURCE_GROUP/providers/Microsoft.Fabric/capacities/$FABRIC_CAPACITY_NAME/resume?api-version=2023-11-01"
  Delete:  az resource delete --subscription "$AZURE_SUBSCRIPTION_ID" --resource-group "$AZURE_RESOURCE_GROUP" --resource-type Microsoft.Fabric/capacities --name "$FABRIC_CAPACITY_NAME" --api-version 2023-11-01

Pricing: https://azure.microsoft.com/pricing/details/microsoft-fabric/
EOF
