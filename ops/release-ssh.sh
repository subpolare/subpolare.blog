#!/usr/bin/bash
set -euo pipefail

command=${SSH_ORIGINAL_COMMAND:-}
if [[ $command == check ]]; then
    exec /usr/bin/sudo -n -- /usr/local/libexec/blog-deploy --check
fi
if [[ ! $command =~ ^(prepare|activate|migrate|media|abort|finish)\ [0-9a-f]{40}\ sha256:[0-9a-f]{64}$ ]]; then
    printf '%s\n' 'Invalid blog release request' >&2
    exit 2
fi
{ printf '%s\n' "$command"; /usr/bin/cat; } |
    /usr/bin/sudo -n -- /usr/local/libexec/blog-deploy --ci
