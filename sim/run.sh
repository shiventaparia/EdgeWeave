#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
# The default suite includes V2 streaming, service, peripherals and sensor loader.
exec python3 -B verify.py "$@"
