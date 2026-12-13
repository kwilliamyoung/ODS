#!/usr/bin/env bash
# LibreChat account seeding is wired into the installer and the history
# agent stays limited to United States history.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
yaml="$ROOT/extensions/services/librechat/librechat.yaml"
compose="$ROOT/extensions/services/librechat/compose.yaml"
phase="$ROOT/installers/phases/13-summary.sh"
seed="$ROOT/extensions/services/librechat/seed-accounts.py"

grep -q 'familyai-ods-agent' "$yaml"
grep -q 'permissions.AGENTS.CREATE": false' "$seed"
grep -q 'familyai-usa-history-agent' "$yaml"
grep -q 'MIN_PASSWORD_LENGTH: "5"' "$compose"
grep -q 'ghcr.io/librechat-ai/librechat:v0.8.9@sha256:51550d041e298f0740d98743a3ffdeac9be4cf6dcb1bcd938e6db8779c420fc4' "$compose"
grep -q 'ghcr.io/librechat-ai/librechat:v0.8.9@sha256:51550d041e298f0740d98743a3ffdeac9be4cf6dcb1bcd938e6db8779c420fc4' "$ROOT/installers/phases/08-images.sh"
if grep -q 'librechat-dev' "$compose" "$ROOT/installers/phases/08-images.sh"; then
  echo "the LibreChat dev image must not be pulled" >&2
  exit 1
fi
grep -q 'seed-accounts.py' "$phase"
grep -q -- '--docker-cmd' "$phase"
grep -q -- '--models-key' "$phase"
grep -q 'ods/current' "$seed"
python3 "$seed" --self-check
echo "librechat accounts ok"
