#!/bin/bash
# Cleanup Cloud Run services older than CUTOFF_DAYS
PROJECT="YOUR_GCP_PROJECT"
REGION="asia-southeast1"
CUTOFF_DAYS=7

gcloud run services list \
  --region=$REGION \
  --project=$PROJECT \
  --format="value(metadata.name,metadata.creationTimestamp)" \
  2>/dev/null | while read name created; do

  created_epoch=$(date -d "$created" +%s 2>/dev/null || date -j -f '%Y-%m-%dT%H:%M:%SZ' "$created" +%s 2>/dev/null)
  now_epoch=$(date +%s)
  age_days=$(( (now_epoch - created_epoch) / 86400 ))

  if [ "$age_days" -gt "$CUTOFF_DAYS" ]; then
    echo "Deleting $name (${age_days} days old)"
    gcloud run services delete "$name" \
      --region=$REGION --project=$PROJECT --quiet
    psql "$DATABASE_URL" -c \
      "UPDATE deployed_apps SET status='deleted', deleted_at=NOW() WHERE app_name='$name';" 2>/dev/null
  fi
done
