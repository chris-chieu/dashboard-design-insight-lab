#!/usr/bin/env bash
#
# Grant the app's service principal the Unity Catalog access it needs so business users
# can build dashboards on the given catalog(s). Run once per deployment.
#
# Usage:
#   scripts/grant_app_access.sh <app-name> <warehouse-id> <catalog> [catalog ...] [--apply] [-p <profile>]
#
# Without --apply it prints the exact GRANT statements (dry run). With --apply it runs them
# on the given SQL warehouse. -p selects a Databricks CLI profile.
#
# Example:
#   scripts/grant_app_access.sh ddil-app-standalone 92c59e15a0fdb8f0 christophe_chieu --apply -p my-profile
#
set -euo pipefail

APPLY=0
PROFILE=""
APP=""
WAREHOUSE=""
CATALOGS=()

usage() {
  echo "Usage: $0 <app-name> <warehouse-id> <catalog> [catalog ...] [--apply] [-p <profile>]" >&2
  exit 1
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --apply) APPLY=1; shift ;;
    -p) PROFILE="${2:-}"; shift 2 ;;
    -h|--help) usage ;;
    *)
      if [[ -z "$APP" ]]; then APP="$1"
      elif [[ -z "$WAREHOUSE" ]]; then WAREHOUSE="$1"
      else CATALOGS+=("$1"); fi
      shift ;;
  esac
done

[[ -z "$APP" || -z "$WAREHOUSE" || ${#CATALOGS[@]} -eq 0 ]] && usage

PROFILE_ARG=()
[[ -n "$PROFILE" ]] && PROFILE_ARG=(-p "$PROFILE")

# Resolve the app's service principal (application/client id) from the app definition.
SP=$(databricks apps get "$APP" "${PROFILE_ARG[@]}" -o json \
  | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('service_principal_client_id') or d.get('service_principal_id') or '')")

if [[ -z "$SP" ]]; then
  echo "Could not resolve the service principal id from 'databricks apps get $APP'." >&2
  exit 1
fi
echo "App service principal: $SP"
echo

for CAT in "${CATALOGS[@]}"; do
  STMT="GRANT USE CATALOG, USE SCHEMA, SELECT ON CATALOG \`$CAT\` TO \`$SP\`"
  if [[ "$APPLY" -eq 1 ]]; then
    echo "Applying on $CAT ..."
    databricks api post /api/2.0/sql/statements "${PROFILE_ARG[@]}" \
      --json "{\"warehouse_id\":\"$WAREHOUSE\",\"statement\":\"$STMT\",\"wait_timeout\":\"30s\"}" \
      | python3 -c "import sys,json; s=json.load(sys.stdin).get('status',{}); print('  ->', s.get('state'), (s.get('error',{}) or {}).get('message','')[:200])"
  else
    echo "$STMT;"
  fi
done

if [[ "$APPLY" -eq 0 ]]; then
  echo
  echo "(dry run — re-run with --apply to execute, or paste the statements into a SQL editor)"
fi
