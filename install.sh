#!/usr/bin/env sh
# Install the toolkit into a target repo's .claude/ (project scope) or ~/.claude (user scope).
# Usage: ./install.sh <target-repo>      # project scope, adds .claude to .git/info/exclude
#        ./install.sh --user              # user scope (~/.claude)
set -e
SRC=$(cd "$(dirname "$0")" && pwd)
if [ "$1" = "--user" ]; then DEST="$HOME/.claude"; else DEST="$1/.claude"; fi
mkdir -p "$DEST/skills" "$DEST/agents"
cp -r "$SRC"/skills/* "$DEST/skills/"
cp "$SRC"/agents/*.md "$DEST/agents/"
if [ "$1" != "--user" ] && [ -d "$1/.git" ]; then
  grep -qx '.claude/' "$1/.git/info/exclude" 2>/dev/null || echo '.claude/' >> "$1/.git/info/exclude"
fi
echo "Installed $(ls "$SRC/skills" | wc -l) skills and $(ls "$SRC/agents" | wc -l) agents into $DEST"
