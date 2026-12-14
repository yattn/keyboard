#!/bin/sh
set -eu
# Official KiCad 9.0.9 image, version and contents fixed. No GUI.
export KEYBOARD_IMAGE="ghcr.io/kicad/kicad@sha256:e638b79b0321f29395a5b783e94bb9f3c73303e8da15da27b8f5cb4b67a37729"
module=${1:-scripts.kicad_probe}
if [ "$#" -gt 0 ]; then shift; fi
exec sh "$(dirname "$0")/run-container.sh" env HOME=/tmp python3 -u -X faulthandler -m "$module" "$@"
