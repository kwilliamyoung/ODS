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
grep -q 'seed-accounts.py' "$phase"
grep -q -- '--docker-cmd' "$phase"
grep -q -- '--models-key' "$phase"
grep -q 'ods/current' "$seed"
python3 "$seed" --self-check
echo "librechat accounts ok"
