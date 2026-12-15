#!/usr/bin/env bash
# Rebuild the image and redeploy only the public page and API (Cloud Run service powerfc-web).
# The daily job, its image, the stored forecasts and the live model are not touched.
#   bash deploy/update_page.sh <PROJECT_ID>
set -euo pipefail
PROJECT="${1:?usage: bash deploy/update_page.sh PROJECT_ID}"
REGION=us-central1
IMAGE="${REGION}-docker.pkg.dev/${PROJECT}/powerfc/app:$(date +%Y%m%d-%H%M)"
gcloud config set project "$PROJECT" >/dev/null
gcloud builds submit --tag "$IMAGE" .
gcloud run deploy powerfc-web --region="$REGION" --image="$IMAGE" \
  --service-account="powerfc-web@${PROJECT}.iam.gserviceaccount.com" \
  --set-env-vars="POWERFC_BUCKET=${PROJECT}-powerfc" --allow-unauthenticated \
  --max-instances=1 --memory=512Mi --cpu=1 --concurrency=40
