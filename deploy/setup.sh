#!/usr/bin/env bash
# One-time setup of the Google Cloud side, run in Cloud Shell from the unzipped folder:
#   bash deploy/setup.sh <PROJECT_ID>
# Safe to run again: steps that already exist are skipped.
# Sized for the free tiers: region us-central1, one bucket, one small BigQuery dataset,
# one image repository (only the 2 newest images kept), one job, one service (max 1 instance),
# one scheduler job.
set -euo pipefail

PROJECT="${1:?usage: bash deploy/setup.sh PROJECT_ID}"
REGION=us-central1
BUCKET="${PROJECT}-powerfc"
DATASET=powerfc
REPO=powerfc
IMAGE="${REGION}-docker.pkg.dev/${PROJECT}/${REPO}/app:$(date +%Y%m%d-%H%M)"
JOB_SA="powerfc-job@${PROJECT}.iam.gserviceaccount.com"
WEB_SA="powerfc-web@${PROJECT}.iam.gserviceaccount.com"

step() { echo; echo "=== $*"; }

step "1/9 project and services"
gcloud config set project "$PROJECT" >/dev/null
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
  cloudscheduler.googleapis.com bigquery.googleapis.com storage.googleapis.com iam.googleapis.com

step "2/9 storage bucket (US region, free tier)"
gcloud storage buckets describe "gs://${BUCKET}" >/dev/null 2>&1 || \
  gcloud storage buckets create "gs://${BUCKET}" --location="$REGION" --uniform-bucket-level-access
# the live model is uploaded once and never replaced (train it first: python scripts/train_live.py)
gcloud storage objects describe "gs://${BUCKET}/models/live_M_v1.txt" >/dev/null 2>&1 || \
  gcloud storage cp data/models/live_M_v1.txt "gs://${BUCKET}/models/live_M_v1.txt"

step "3/9 BigQuery dataset"
bq --location=US show "${PROJECT}:${DATASET}" >/dev/null 2>&1 || bq --location=US mk -d "${PROJECT}:${DATASET}"

step "4/9 service accounts (one for the job, one read-only for the page)"
gcloud iam service-accounts describe "$JOB_SA" >/dev/null 2>&1 || \
  gcloud iam service-accounts create powerfc-job --display-name="powerfc daily job"
gcloud iam service-accounts describe "$WEB_SA" >/dev/null 2>&1 || \
  gcloud iam service-accounts create powerfc-web --display-name="powerfc public page"
sleep 10
gcloud storage buckets add-iam-policy-binding "gs://${BUCKET}" \
  --member="serviceAccount:${JOB_SA}" --role=roles/storage.objectAdmin >/dev/null
gcloud storage buckets add-iam-policy-binding "gs://${BUCKET}" \
  --member="serviceAccount:${WEB_SA}" --role=roles/storage.objectViewer >/dev/null
for role in roles/bigquery.dataEditor roles/bigquery.jobUser; do
  gcloud projects add-iam-policy-binding "$PROJECT" --member="serviceAccount:${JOB_SA}" \
    --role="$role" --condition=None >/dev/null
done

step "5/9 image repository, keeping only the 2 newest images"
gcloud artifacts repositories describe "$REPO" --location="$REGION" >/dev/null 2>&1 || \
  gcloud artifacts repositories create "$REPO" --repository-format=docker --location="$REGION"
gcloud artifacts repositories set-cleanup-policies "$REPO" --location="$REGION" \
  --policy=deploy/cleanup-policy.json --no-dry-run >/dev/null

step "6/9 build the image (Cloud Build)"
gcloud builds submit --tag "$IMAGE" .

step "7/9 daily job"
ENV="POWERFC_BUCKET=${BUCKET},POWERFC_BQ_DATASET=${DATASET},POWERFC_MODEL=gs://${BUCKET}/models/live_M_v1.txt"
if gcloud run jobs describe powerfc-daily --region="$REGION" >/dev/null 2>&1; then
  gcloud run jobs update powerfc-daily --region="$REGION" --image="$IMAGE" --set-env-vars="$ENV"
else
  gcloud run jobs create powerfc-daily --region="$REGION" --image="$IMAGE" \
    --service-account="$JOB_SA" --command=python --args=scripts/daily_job.py \
    --set-env-vars="$ENV" --memory=2Gi --cpu=1 --task-timeout=900 --max-retries=1
fi

step "8/9 public page and API (max 1 instance)"
gcloud run deploy powerfc-web --region="$REGION" --image="$IMAGE" --service-account="$WEB_SA" \
  --set-env-vars="POWERFC_BUCKET=${BUCKET}" --allow-unauthenticated \
  --max-instances=1 --memory=512Mi --cpu=1 --concurrency=40

step "9/9 schedule: every day at 10:00 Paris time"
gcloud run jobs add-iam-policy-binding powerfc-daily --region="$REGION" \
  --member="serviceAccount:${JOB_SA}" --role=roles/run.invoker >/dev/null
URI="https://run.googleapis.com/v2/projects/${PROJECT}/locations/${REGION}/jobs/powerfc-daily:run"
if gcloud scheduler jobs describe powerfc-10h --location="$REGION" >/dev/null 2>&1; then
  gcloud scheduler jobs update http powerfc-10h --location="$REGION" --schedule="0 10 * * *" \
    --time-zone="Europe/Paris" --uri="$URI" --http-method=POST --oauth-service-account-email="$JOB_SA"
else
  gcloud scheduler jobs create http powerfc-10h --location="$REGION" --schedule="0 10 * * *" \
    --time-zone="Europe/Paris" --uri="$URI" --http-method=POST --oauth-service-account-email="$JOB_SA"
fi

echo
echo "Done. Page: $(gcloud run services describe powerfc-web --region="$REGION" --format='value(status.url)')"
