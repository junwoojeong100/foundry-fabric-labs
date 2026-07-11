// Microsoft Fabric capacity (F-SKU). This is the paid path that makes a workspace
// "Fabric-enabled" so it can host a Lakehouse + Data Agent.
//
// F2 is the smallest paid SKU that supports Fabric Data Agents. Billing is per-second;
// PAUSE or DELETE the capacity when you are not using the lab to avoid charges.
//
// Deploy:
//   az deployment group create -g <rg> -f fabric-capacity.bicep \
//     -p name=<capName> location=eastus2 skuName=F2 \
//        adminMembers='["you@tenant"]'

@description('Globally-unique, lowercase Fabric capacity name (letters/numbers).')
param name string

@description('Azure region that supports Microsoft Fabric.')
param location string = resourceGroup().location

@description('Fabric SKU. F2 is the minimum that supports Data Agents.')
@allowed([ 'F2', 'F4', 'F8', 'F16', 'F32', 'F64', 'F128', 'F256', 'F512', 'F1024', 'F2048' ])
param skuName string = 'F2'

@description('Capacity administrator user identities (UPNs in the capacity tenant).')
param adminMembers array

resource capacity 'Microsoft.Fabric/capacities@2023-11-01' = {
  name: name
  location: location
  sku: {
    name: skuName
    tier: 'Fabric'
  }
  properties: {
    administration: {
      members: adminMembers
    }
  }
}

output capacityId string = capacity.id
output capacityName string = capacity.name
output portalHint string = 'Assign your workspace to this capacity: Workspace settings > License info > Capacity.'
