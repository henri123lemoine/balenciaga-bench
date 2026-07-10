#!/bin/sh
# Bundle the inspect viewer + the logs of published submissions (newest log
# per submission URL) and host them at henrilemoine.com/balenciaga-it/logs/.
set -eu
cd "$(dirname "$0")/.."

set -a; . ./.env; set +a
export AWS_ACCESS_KEY_ID="$R2_ACCESS_KEY_ID" AWS_SECRET_ACCESS_KEY="$R2_SECRET_ACCESS_KEY"

SELECT=$(mktemp -d)
BUNDLE=$(mktemp -d)
trap 'rm -rf "$SELECT" "$BUNDLE"' EXIT

uv run python - "$SELECT" <<'EOF'
import shutil
import sys
from pathlib import Path

from inspect_ai.log import read_eval_log

best: dict[str, tuple[str, Path]] = {}
for p in Path("logs").glob("*.eval"):
    try:
        log = read_eval_log(str(p))
        score = log.samples[0].scores["publish"]
        url = score.metadata["url"]
    except Exception:
        continue
    started = log.stats.started_at or ""
    if url not in best or started > best[url][0]:
        best[url] = (started, p)
for _, p in best.values():
    shutil.copy(p, Path(sys.argv[1]) / p.name)
EOF

uv run inspect view bundle --log-dir "$SELECT" --output-dir "$BUNDLE" --overwrite
aws s3 sync "$BUNDLE" s3://balenciaga-bench/logs --delete \
  --endpoint-url "https://$R2_ACCOUNT_ID.r2.cloudflarestorage.com"
echo "$R2_PUBLIC_URL/logs/"
