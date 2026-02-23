#!/usr/bin/env sh
set -eu

# Ensure persistent dirs exist
mkdir -p "$(dirname "${RAIL_DB_PATH}")"
mkdir -p "${RAIL_IMPORT_DIR}"

# Populate imports (if empty) from defaults
if [ -d "/app/imports_default" ]; then
  # copy missing
  for f in /app/imports_default/*.sql; do
    base="$(basename "$f")"
    if [ ! -f "${RAIL_IMPORT_DIR}/${base}" ]; then
      cp "$f" "${RAIL_IMPORT_DIR}/${base}"
    fi
  done
fi

# Init DB if missing
if [ ! -f "${RAIL_DB_PATH}" ]; then
  echo "Init DB: ${RAIL_DB_PATH}"
  python /app/init_db.py
fi

exec uvicorn app.main:app --host 0.0.0.0 --port 8000
