#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
exec podman run --rm --network=none --userns=keep-id --user "$(id -u):$(id -g)" \
    -v "$PWD:/work:Z" -w /work  "${KEYBOARD_IMAGE:-localhost/keyboard-dev:phase0}" "$@"
