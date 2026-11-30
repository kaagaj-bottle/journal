#!/usr/bin/env bash
# Deploy the current commit to a VPS with Docker Compose.
#
# Usage: scripts/deploy.sh user@host
#
# On the VPS, ~/journal/.env must exist (copy of backend/sample.env, filled in).
# The source is copied fresh to ~/journal/src on every deploy; .env and the
# database volume are kept.
set -euo pipefail

SSH_TARGET="${1:-${SSH_TARGET:-}}"
if [ -z "$SSH_TARGET" ]; then
  echo "usage: $0 user@host  (or set SSH_TARGET)" >&2
  exit 1
fi

echo "==> Uploading $(git rev-parse --short HEAD) to $SSH_TARGET:~/journal/src"
git archive --format=tar HEAD | ssh "$SSH_TARGET" '
  set -e
  test -f journal/.env || { echo "missing ~/journal/.env on the server" >&2; exit 1; }
  rm -rf journal/src && mkdir -p journal/src
  tar -x -C journal/src
  cp journal/.env journal/src/.env
'

echo "==> Building and starting containers"
ssh "$SSH_TARGET" '
  set -e
  cd journal/src
  docker compose -p journal up -d --build --remove-orphans
  docker image prune -f
  docker compose -p journal ps
'
