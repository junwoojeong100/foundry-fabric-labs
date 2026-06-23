#!/usr/bin/env bash
# 10 - Create a Microsoft Fabric capacity (paid F-SKU path).
#
# Prereq: az login; the Microsoft.Fabric provider registered (this script does it).
# Cost:   F2 bills per second (~US$0.36/hr ≈ US$262/mo if left running 24x7).
#         PAUSE or DELETE the capacity when not in use (see bottom of file).
#
# Usage:  source ../.env  &&  ./10_create_fabric_capacity.sh
set -euo pipefail
cd "$(dirname "$0")"

# auto-load repo-root .env (exporting each var) if present
set -a; [ -f ../.env ] && . ../.env; set +a

: "${AZURE_SUBSCRIPTION_ID:?set in .env}"
: "${AZURE_RESOURCE_GROUP:?set in .env}"
: "${FABRIC_CAPACITY_NAME:?set in .env}"
: "${FABRIC_CAPACITY_SKU:=F2}"
: "${FABRIC_CAPACITY_LOCATION:=eastus2}"
: "${FABRIC_CAPACITY_ADMIN:?set in .env}"

az account set --subscription "$AZURE_SUBSCRIPTION_ID"

echo "==> Registering Microsoft.Fabric provider (idempotent)…"
az provider register -n Microsoft.Fabric >/dev/null
until [ "$(az provider show -n Microsoft.Fabric --query registrationState -o tsv)" = "Registered" ]; do
  echo "    waiting for provider registration…"; sleep 10
done

echo "==> Creating $FABRIC_CAPACITY_SKU capacity '$FABRIC_CAPACITY_NAME' in $FABRIC_CAPACITY_LOCATION…"
az deployment group create \
  --resource-group "$AZURE_RESOURCE_GROUP" \
  --name "fabric-capacity-$FABRIC_CAPACITY_NAME" \
  --template-file bicep/fabric-capacity.bicep \
  --parameters name="$FABRIC_CAPACITY_NAME" \
               location="$FABRIC_CAPACITY_LOCATION" \
               skuName="$FABRIC_CAPACITY_SKU" \
               adminMembers="[\"$FABRIC_CAPACITY_ADMIN\"]" \
  --query "properties.outputs" -o jsonc

cat <<EOF

Done. Next:
  1) In the Fabric portal create workspace '${FABRIC_WORKSPACE_NAME:-<name>}'.
  2) Workspace settings > License info > set License mode = Fabric capacity,
     and pick capacity '$FABRIC_CAPACITY_NAME'.

Cost control (capacity bills while Active; suspend or delete when idle):
  Suspend: az rest --method post --url "https://management.azure.com/subscriptions/$AZURE_SUBSCRIPTION_ID/resourceGroups/$AZURE_RESOURCE_GROUP/providers/Microsoft.Fabric/capacities/$FABRIC_CAPACITY_NAME/suspend?api-version=2023-11-01"
  Resume:  az rest --method post --url "https://management.azure.com/subscriptions/$AZURE_SUBSCRIPTION_ID/resourceGroups/$AZURE_RESOURCE_GROUP/providers/Microsoft.Fabric/capacities/$FABRIC_CAPACITY_NAME/resume?api-version=2023-11-01"
  Delete:  az resource delete -g $AZURE_RESOURCE_GROUP --resource-type Microsoft.Fabric/capacities -n $FABRIC_CAPACITY_NAME --api-version 2023-11-01
EOF
