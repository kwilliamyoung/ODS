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
grep -q 'ghcr.io/librechat-ai/librechat-admin-panel:latest@sha256:82b854f1fac63543b93ec0c8e80bd51fd0b1ed9a5cf6aefbbab6fafd0be77367' "$compose"
grep -q 'ghcr.io/librechat-ai/librechat-admin-panel:latest@sha256:82b854f1fac63543b93ec0c8e80bd51fd0b1ed9a5cf6aefbbab6fafd0be77367' "$ROOT/installers/phases/08-images.sh"
grep -q 'LIBRECHAT_ADMIN_PORT:-3090' "$compose"
grep -q 'ADMIN_SSO_ENABLED: "false"' "$compose"
grep -q 'header_down -Strict-Transport-Security' "$ROOT/extensions/services/librechat/admin-Caddyfile"
grep -q 'LIBRECHAT_ADMIN_SESSION_SECRET' "$ROOT/installers/phases/06-directories.sh"
grep -q 'ALLOW_ADMIN_USER_DELETE=${ALLOW_ADMIN_USER_DELETE:-true}' "$ROOT/installers/phases/06-directories.sh"
grep -q 'ALLOW_ADMIN_USER_DELETE: ${ALLOW_ADMIN_USER_DELETE:-true}' "$compose"
grep -q 'ADMIN_LOCAL_USERS: ${ADMIN_LOCAL_USERS:-true}' "$compose"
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
