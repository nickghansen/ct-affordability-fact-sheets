#!/usr/bin/env bash
# Install the tools pinned in tools.lock into .tools/ (nothing system-wide).
set -euo pipefail
cd "$(dirname "$0")/.."

platform="$(uname -s)-$(uname -m)"
found=0
while read -r tool version plat sha url; do
  case "$tool" in ''|'#'*) continue ;; esac
  [ "$plat" = "$platform" ] || continue
  found=1
  dest=".tools/$tool-$version"
  if [ -x "$dest/$tool" ]; then echo "$tool $version already installed"; continue; fi
  tmp="$(mktemp -d)"
  echo "Downloading $tool $version"
  curl -fsSL --retry 3 -o "$tmp/archive" "$url"
  actual="$(shasum -a 256 "$tmp/archive" | cut -d' ' -f1)"
  if [ "$actual" != "$sha" ]; then
    echo "CHECKSUM MISMATCH for $url: expected $sha, got $actual" >&2
    exit 1
  fi
  mkdir -p "$dest"
  tar -xf "$tmp/archive" -C "$dest" --strip-components=1
  rm -rf "$tmp"
done < tools.lock
if [ "$found" = 0 ]; then echo "No pinned tools for $platform in tools.lock" >&2; exit 1; fi
