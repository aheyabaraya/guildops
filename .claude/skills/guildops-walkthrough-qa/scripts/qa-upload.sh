#!/usr/bin/env bash
# Upload a synthetic workbook to g-zeus as an operator, the way the face's 시트 넣기 form does, then wait for the job.
# Used because the built-in browser pane cannot open a file picker. Never pass a real guild workbook.
#
#   .claude/skills/guildops-walkthrough-qa/scripts/qa-upload.sh operator-r7c var/qa/synthetic-zeus-power.xlsx [port]
#
# Prints the job id, its status changes, and the node lines from var/remote-run/job.log (secret-looking lines dropped).
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../../../.." && pwd)
INVITE_NAME=${1:?invite name from var/qa/haiku-invites.txt, e.g. operator-r7c}
FILE=${2:?synthetic .xlsx}
PORT=${3:-3466}
case "$FILE" in *var/qa/*|*examples/*) ;; *) echo "refusing: upload only synthetic files under var/qa/ or examples/" >&2; exit 2;; esac
URL=$(awk -v n="$INVITE_NAME" '$1 == n {print $2}' "$ROOT/var/qa/haiku-invites.txt")
[ -n "$URL" ] || { echo "no invite named $INVITE_NAME" >&2; exit 2; }
JAR=$(mktemp); OUT=$(mktemp); SQL=$(mktemp)
trap 'rm -f "$JAR" "$OUT" "$SQL"' EXIT
BASE="http://localhost:$PORT"

curl -s -c "$JAR" -o /dev/null "$URL"
code=$(curl -s -b "$JAR" -c "$JAR" -o /dev/null -w "%{http_code}" -X POST -H "Origin: null" -H "Sec-Fetch-Site: same-origin" "$BASE/invite")
[ "$code" = 303 ] || { echo "join failed: HTTP $code (invite used or expired?)" >&2; exit 1; }
code=$(curl -s -b "$JAR" -o "$OUT" -w "%{http_code}" -X POST -H "Origin: $BASE" -H "Accept: application/json" \
  -F "file=@$FILE;type=application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" "$BASE/g/g-zeus/intake")
[ "$code" = 202 ] || { echo "upload failed: HTTP $code $(head -c 200 "$OUT")" >&2; exit 1; }
JOB=$(grep -oE '"id":"[0-9a-f-]{36}"' "$OUT" | head -1 | cut -d'"' -f4)
echo "job $JOB queued (wake: $(grep -oE '"wake":"[a-z]+"' "$OUT" | cut -d'"' -f4))"

echo "select json_build_object('status',status,'step',step,'runner',runner,'ran_on',summary->>'ran_on') r from guildops_v07.ingest_jobs where id='$JOB';" > "$SQL"
last=""
for _ in $(seq 1 60); do
  r=$(supabase db query --linked --agent=yes --workdir "$ROOT/product/db" --file "$SQL" 2>/dev/null | tr -d '\n ' | grep -oE '"r":\{[^}]*\}' || true)
  [ "$r" != "$last" ] && echo "$(date +%H:%M:%S) $r" && last=$r
  echo "$r" | grep -qE '"status":"(confirmed|needs_review|failed|unchanged|done)"' && break
  sleep 10
done
grep -F "$JOB" "$ROOT/var/remote-run/job.log" 2>/dev/null | grep -viE "postgres://|password|token=|key=" \
  | sed -E 's/.*"event": "([a-z_]+)".*"node": "([a-z_]+)".*"seconds": ([0-9.]+).*"model_calls": ([0-9]+).*/\1 \2 \3s calls=\4/' || true
