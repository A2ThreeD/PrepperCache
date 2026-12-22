#!/usr/bin/env bash
# PrepperCache
# Copyright (c) 2026 Aaron Morris / A2ThreeD.
# Find the latest stable GitHub release as the checkout owner.
# SPDX-License-Identifier: MIT
set -euo pipefail

upgrade_preppercache() {
  if [[ $EUID == 0 ]]; then
    echo "Run this command as the user who cloned PrepperCache. It will request sudo when needed." >&2
    return 1
  fi
  if [[ ! -d .git || ! -f config/preppercache.env || ! -f VERSION || ! -f scripts/install_preppercache.sh ]]; then
    echo "Run this from the existing PrepperCache installation folder." >&2
    return 1
  fi
  local tag
  echo "Checking GitHub for the latest stable PrepperCache release…"
  tag="$(python3 -I - <<'PY'
import json
import re
import sys
from urllib.request import urlopen

try:
    with urlopen("https://api.github.com/repos/A2ThreeD/PrepperCache/releases/latest", timeout=30) as response:
        release = json.load(response)
    tag = release["tag_name"]
    if release["draft"] or release["prerelease"] or not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        sys.exit("GitHub did not return a stable PrepperCache version.")
    print(tag)
except (OSError, ValueError, KeyError, TypeError) as exc:
    sys.exit(f"Cannot check releases. Check the Pi's internet connection and try again. {exc}")
PY
)"
  echo "Latest stable release: $tag"
  # Do not trust a locally configured remote or replace an existing, conflicting tag.
  git fetch --no-tags --no-recurse-submodules https://github.com/A2ThreeD/PrepperCache.git "refs/tags/$tag:refs/tags/$tag"
  if [[ "$(git show "refs/tags/$tag:VERSION")" != "$tag" ]]; then
    echo "The release version does not match its tag. Stopping." >&2
    return 1
  fi
  if [[ "$(git rev-parse HEAD)" == "$(git rev-parse "refs/tags/$tag^{commit}")" ]]; then
    echo "This checkout is already at $tag."
    return 0
  fi
  if ! git cat-file -e "refs/tags/$tag:scripts/upgrade.py"; then
    echo "The latest published release does not yet include the updater." >&2
    return 1
  fi
  # Use the destination release's migration logic, including for future releases.
  worker="$(mktemp)"
  trap 'rm -f -- "$worker"' EXIT
  git show "refs/tags/$tag:scripts/upgrade.py" > "$worker"
  sudo /usr/bin/python3 -I "$worker" "$tag"
  rm -f -- "$worker"
  trap - EXIT
}
upgrade_preppercache
