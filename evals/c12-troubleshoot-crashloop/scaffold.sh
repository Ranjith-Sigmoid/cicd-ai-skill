#!/usr/bin/env bash
# Copy fixture 's13-fastapi-worker' into the empty run workspace as a git repo.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
src="$here/../../tests/fixtures/s13-fastapi-worker"
cp -R "$src"/. .
mkdir -p incident && cp "$here/../incident-fixtures/crashloop/"* incident/
git init -q -b main
git -c user.name=eval -c user.email=eval@example.invalid add -A
git -c user.name=eval -c user.email=eval@example.invalid commit -qm fixture
