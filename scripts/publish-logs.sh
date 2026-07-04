#!/bin/sh
# Bundle the inspect viewer + all eval logs and publish them at
# henrilemoine.com/balenciaga-it/logs/ so transcripts are browsable online.
set -eu
cd "$(dirname "$0")/.."

set -a; . ./.env; set +a
export AWS_ACCESS_KEY_ID="$R2_ACCESS_KEY_ID" AWS_SECRET_ACCESS_KEY="$R2_SECRET_ACCESS_KEY"

BUNDLE=$(mktemp -d)
uv run inspect view bundle --log-dir logs --output-dir "$BUNDLE" --overwrite
aws s3 sync "$BUNDLE" s3://balenciaga-bench/logs --delete \
  --endpoint-url "https://$R2_ACCOUNT_ID.r2.cloudflarestorage.com"
rm -rf "$BUNDLE"
echo "$R2_PUBLIC_URL/logs/"
