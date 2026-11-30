#!/usr/bin/env bash
# Copy tester screenshots (var/qa/walkthrough/shots/*.png) into a report folder as small JPEGs with ASCII names.
# Phone shots (name contains "phone") go to 420px wide, others to 1280px. Korean words in names become ASCII.
#
#   .claude/skills/guildops-walkthrough-qa/scripts/shots-to-jpg.sh <report-dir> [first-shot-number]
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../../../.." && pwd)
DEST=${1:?report folder}; FROM=${2:-0}
mkdir -p "$DEST/shots"
cd "$ROOT/var/qa/walkthrough/shots"
for f in *.png; do
  num=${f%%-*}; [ "$num" -ge "$FROM" ] 2>/dev/null || continue
  out=$(python3 -c "import sys,unicodedata as u;print(u.normalize('NFC',sys.argv[1]).replace('처리중','pending').replace('엔빵','equal'))" "${f%.png}")
  case "$f" in *phone*) w=420;; *) w=1280;; esac
  sips -s format jpeg -s formatOptions 72 --resampleWidth "$w" "$f" --out "$DEST/shots/$out.jpg" >/dev/null
done
ls "$DEST/shots" | wc -l | xargs echo "shots in report folder:"
