#!/usr/bin/env bash
# Contract testing: detect breaking API changes by diffing OpenAPI schemas.
# Usage: ./scripts/openapi-diff.sh
#
# Requires: curl, diff
# In CI: run before the TypeScript build step to catch API contract breaks early.

set -euo pipefail

SCHEMA_URL="${API_URL:-http://127.0.0.1:7680}/openapi.json"
SNAPSHOT_FILE="openapi-snapshot.json"
TEMP_FILE=$(mktemp)

echo "Fetching current OpenAPI schema from ${SCHEMA_URL}..."
if ! curl -sf "${SCHEMA_URL}" -o "${TEMP_FILE}"; then
  echo "WARNING: Could not fetch OpenAPI schema (is the server running?)"
  exit 0
fi

if [ ! -f "${SNAPSHOT_FILE}" ]; then
  echo "No existing snapshot found. Creating initial snapshot."
  cp "${TEMP_FILE}" "${SNAPSHOT_FILE}"
  echo "Snapshot saved to ${SNAPSHOT_FILE}"
  exit 0
fi

echo "Comparing against snapshot..."
if diff -u "${SNAPSHOT_FILE}" "${TEMP_FILE}" > /dev/null 2>&1; then
  echo "No schema changes detected."
else
  echo ""
  echo "=== OpenAPI Schema Diff ==="
  diff -u "${SNAPSHOT_FILE}" "${TEMP_FILE}" || true
  echo ""
  echo "API schema has changed. Review the diff above."
  echo "To accept these changes, run: cp ${TEMP_FILE} ${SNAPSHOT_FILE}"

  if [ "${CI:-}" = "true" ]; then
    echo "ERROR: Breaking API change detected in CI. Update the snapshot and re-run codegen."
    exit 1
  fi
fi

rm -f "${TEMP_FILE}"
