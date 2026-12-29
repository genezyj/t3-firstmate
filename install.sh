#!/bin/bash
# Install, upgrade and uninstall: ./install.sh   (options: ./install.sh --help)
set -euo pipefail
cd "$(dirname "$0")"

if [[ "$(uname)" != "Darwin" ]]; then
  echo "Only macOS is supported: the watcher runs under launchd." >&2
  exit 1
fi
if ! /usr/bin/python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' >/dev/null 2>&1; then
  echo "The system Python 3.9 or later is required. Run xcode-select --install first, then try again." >&2
  exit 1
fi
exec /usr/bin/python3 -B installer.py "$@"
