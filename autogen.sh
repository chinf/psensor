#!/bin/sh
# Regenerates the autotools build system. Requires autoconf, automake,
# gettext (autopoint) and pkg-config.
set -e
cd "$(dirname "$0")"
autoreconf -fi
echo "Now run: ./configure && make"
