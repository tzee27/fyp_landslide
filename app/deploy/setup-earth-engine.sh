#!/usr/bin/env bash
# Run in Google Cloud Shell as an administrator of the registered EE project.
set -euo pipefail
project="${1:?Usage: bash setup-earth-engine.sh REGISTERED_PROJECT_ID}"
pool="landslide-refresh"
provider="github-main"
account="landslide-ee-reader"
service_account="$account@$project.iam.gserviceaccount.com"
repo="tzee27/fyp_landslide"
workflow="$repo/.github/workflows/environment-refresh.yml@refs/heads/main"
number=$(gcloud projects describe "$project" --format='value(projectNumber)')
gcloud services enable earthengine.googleapis.com iam.googleapis.com iamcredentials.googleapis.com sts.googleapis.com --project="$project"
if ! gcloud iam service-accounts describe "$service_account" --project="$project" >/dev/null 2>&1; then
  gcloud iam service-accounts create "$account" --project="$project" --display-name="Landslide environmental data reader"
fi
for role in roles/earthengine.viewer roles/serviceusage.serviceUsageConsumer; do
  gcloud projects add-iam-policy-binding "$project" --member="serviceAccount:$service_account" --role="$role" --condition=None --quiet >/dev/null
done
if ! gcloud iam workload-identity-pools describe "$pool" --project="$project" --location=global >/dev/null 2>&1; then
  gcloud iam workload-identity-pools create "$pool" --project="$project" --location=global --display-name="Landslide refresh"
fi
provider_path="projects/$number/locations/global/workloadIdentityPools/$pool/providers/$provider"
condition="assertion.repository_id=='1468274436' && assertion.repository_owner_id=='167950247' && assertion.ref=='refs/heads/main' && assertion.workflow_ref=='$workflow' && assertion.event_name=='workflow_dispatch'"
mapping="google.subject=assertion.sub,attribute.repository_id=assertion.repository_id"
if gcloud iam workload-identity-pools providers describe "$provider" --workload-identity-pool="$pool" --location=global --project="$project" >/dev/null 2>&1; then
  verb=update-oidc
else
  verb=create-oidc
fi
gcloud iam workload-identity-pools providers "$verb" "$provider" --project="$project" --location=global --workload-identity-pool="$pool" --issuer-uri=https://token.actions.githubusercontent.com --attribute-mapping="$mapping" --attribute-condition="$condition"
gcloud iam service-accounts add-iam-policy-binding "$service_account" --project="$project" --role=roles/iam.workloadIdentityUser --member="principalSet://iam.googleapis.com/projects/$number/locations/global/workloadIdentityPools/$pool/attribute.repository_id/1468274436" --quiet >/dev/null
printf 'GitHub Actions repository variables\nEARTH_ENGINE_PROJECT=%s\nGCP_WIF_PROVIDER=%s\nGCP_EE_SERVICE_ACCOUNT=%s\nCLOUD_REFRESH_URL=%s\n' "$project" "$provider_path" "$service_account" "https://landslide-collector-test.limtzejiun.workers.dev"
