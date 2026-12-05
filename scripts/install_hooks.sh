#!/bin/sh
# Enable the committed pre-push gate for the checkout rooted in the current directory.
# It never replaces hooks that are already in use, and never configures an enclosing repository.
set -eu
unset $(git rev-parse --local-env-vars 2>/dev/null) 2>/dev/null || true
top=$(git rev-parse --show-toplevel 2>/dev/null) || top=
if [ -z "$top" ] || [ "$(cd "$top" && pwd -P)" != "$(pwd -P)" ]; then
    echo "hooks: this directory is not the root of a git checkout; nothing installed"
    exit 0
fi
current=$(git config --get core.hooksPath || true)
if [ "$current" = .githooks ]; then
    echo "hooks: core.hooksPath is already .githooks"
    exit 0
fi
if [ -n "$current" ]; then
    echo "hooks: refused: core.hooksPath is already '$current'; left unchanged, the pre-push gate is NOT enabled" >&2
    exit 0
fi
for hook in "$(git rev-parse --git-path hooks)"/*; do
    case "$hook" in *.sample) continue ;; esac
    if [ -e "$hook" ]; then
        echo "hooks: refused: $hook exists; left unchanged, the pre-push gate is NOT enabled" >&2
        exit 0
    fi
done
git config core.hooksPath .githooks
echo "hooks: core.hooksPath set to .githooks"
