#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -ne 1 ]; then
  echo "Usage: $0 <path-to-Dockerfile>" >&2
  exit 2
fi

dockerfile="$1"
if [ ! -f "$dockerfile" ]; then
  echo "Dockerfile not found: $dockerfile" >&2
  exit 1
fi

matches=()
while IFS= read -r line; do
  matches+=("$line")
done < <(
  awk '
    /^[[:space:]]*ARG[[:space:]]+VERSION=/ {
      val = $0
      sub(/\r$/, "", val)
      sub(/^[[:space:]]*ARG[[:space:]]+VERSION=/, "", val)
      sub(/[[:space:]]*(#.*)?$/, "", val)
      if ((val ~ /^".*"$/) || (val ~ /^'\''.*'\''$/)) {
        val = substr(val, 2, length(val) - 2)
      }
      print val
    }
  ' "$dockerfile"
)

if [ "${#matches[@]}" -ne 1 ]; then
  echo "Expected exactly one 'ARG VERSION=...' in $dockerfile, found ${#matches[@]}" >&2
  exit 1
fi

version="${matches[0]}"
if [[ ! "$version" =~ ^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$ ]]; then
  echo "Invalid VERSION '$version' in $dockerfile" >&2
  exit 1
fi

printf '%s\n' "$version"
