#!/usr/bin/env bash
# Copy fixture 's11-existing-infra' into the empty run workspace as a git repo.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
src="$here/../../tests/fixtures/s11-existing-infra"
cp -R "$src"/. .

git init -q -b main
git -c user.name=eval -c user.email=eval@example.invalid add -A
git -c user.name=eval -c user.email=eval@example.invalid commit -qm fixture
