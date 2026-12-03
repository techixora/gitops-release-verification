#!/usr/bin/env bash
set -euo pipefail
umask 077
here=$(cd -- "$(dirname -- "$0")" && pwd)
temp=$(mktemp -d)
trap 'rm -rf -- "$temp"' EXIT
for f in Dockerfile gate.py collect_job.py extract_reports.py launch_gate.py; do cp "$here/$f" "$temp/"; done
cd "$temp"
while read -r url expected name; do
 [[ "$url" == https://* && "$expected" =~ ^[0-9a-f]{64}$ && "$name" =~ ^[A-Za-z0-9._-]+$ && "$name" != '.' && "$name" != '..' ]]
 curl -fsSL --connect-timeout 10 --max-time 180 "$url" -o "$name"
 printf '%s  %s\n' "$expected" "$name" | sha256sum -c -
done < "$here/BUILD-DEPS.lock"
docker build --platform linux/amd64 --network none -t "ixora-enterprise-gate:v0.1.0-pilot.1-local" .
