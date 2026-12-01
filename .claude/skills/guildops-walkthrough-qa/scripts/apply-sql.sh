#!/usr/bin/env bash
# Apply guildops_v07 migrations to the linked ax-guildops project, each in its own transaction, then print counts.
# Only after the PR is merged and the person running GuildOps (min) has agreed to remote SQL in this session.
#
#   .claude/skills/guildops-walkthrough-qa/scripts/apply-sql.sh 047 048
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../../../.." && pwd)
TMP=$(mktemp); trap 'rm -f "$TMP"' EXIT
for n in "$@"; do
  f=$(ls "$ROOT"/product/db/v07/"$n"_*.sql 2>/dev/null | head -1)
  [ -n "$f" ] || { echo "no migration $n" >&2; exit 2; }
  if grep -qiE '^\s*(begin|commit)\s*;' "$f"; then echo "$f has its own begin/commit; apply it by hand" >&2; exit 2; fi
  { echo "begin;"; cat "$f"; echo; echo "commit;"; } > "$TMP"
  # The CLI's exit code and its text both count: with pipefail a failed CLI used to fall through to "applied".
  if ! OUT=$("$ROOT/product/bin/guildops-supabase" db query --linked --agent=yes --yes --workdir "$ROOT/product/db" --file "$TMP" 2>&1) \
     || printf '%s' "$OUT" | grep -qiE '"_tag":"Error"|error|exception'; then
    printf '%s\n' "$OUT" | grep -iE 'error|exception|message' | head -3 >&2
    echo "FAILED $(basename "$f") (rolled back)" >&2; exit 1
  fi
  echo "applied $(basename "$f")"
done
cat > "$TMP" <<'EOF'
select json_build_object(
 'tables',(select count(*) from pg_tables where schemaname='guildops_v07'),
 'functions',(select count(*) from pg_proc p join pg_namespace n on n.oid=p.pronamespace where n.nspname='guildops_v07'),
 'tables_without_rls',(select count(*) from pg_tables where schemaname='guildops_v07' and not rowsecurity)) r;
EOF
"$ROOT/product/bin/guildops-supabase" db query --linked --agent=yes --yes --workdir "$ROOT/product/db" --file "$TMP" 2>/dev/null | tr -d '\n ' | grep -oE '"r":\{[^}]*\}'
