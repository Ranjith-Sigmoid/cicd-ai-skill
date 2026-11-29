#!/usr/bin/env bash
# Print the path of an actionlint binary, fetching a pinned official release on first use.
#
# Order: $ACTIONLINT, then actionlint on PATH, then the cached copy, then download.
# The download is the official GitHub release for this OS/CPU, checked against the
# SHA-256 below before it is used. Nothing is installed system-wide; no sudo.
# Progress goes to stderr; only the binary path goes to stdout.
set -euo pipefail

VERSION="1.7.7"
CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/gating-pipelines/actionlint-$VERSION"

if [ -n "${ACTIONLINT:-}" ] && [ -x "$ACTIONLINT" ]; then echo "$ACTIONLINT"; exit 0; fi
if command -v actionlint >/dev/null 2>&1; then command -v actionlint; exit 0; fi
if [ -x "$CACHE/actionlint" ]; then echo "$CACHE/actionlint"; exit 0; fi

case "$(uname -s)" in
  Darwin) os=darwin ;;
  Linux) os=linux ;;
  *) echo "Unsupported OS $(uname -s): install actionlint manually (https://github.com/rhysd/actionlint/blob/main/docs/install.md)" >&2; exit 1 ;;
esac
case "$(uname -m)" in
  x86_64|amd64) arch=amd64 ;;
  arm64|aarch64) arch=arm64 ;;
  *) echo "Unsupported CPU $(uname -m): install actionlint manually" >&2; exit 1 ;;
esac

# Official checksums from actionlint_${VERSION}_checksums.txt (GitHub release v$VERSION).
case "${os}_${arch}" in
  darwin_amd64) sum=28e5de5a05fc558474f638323d736d822fff183d2d492f0aecb2b73cc44584f5 ;;
  darwin_arm64) sum=2693315b9093aeacb4ebd91a993fea54fc215057bf0da2659056b4bc033873db ;;
  linux_amd64)  sum=023070a287cd8cccd71515fedc843f1985bf96c436b7effaecce67290e7e0757 ;;
  linux_arm64)  sum=401942f9c24ed71e4fe71b76c7d638f66d8633575c4016efd2977ce7c28317d0 ;;
esac

file="actionlint_${VERSION}_${os}_${arch}.tar.gz"
url="https://github.com/rhysd/actionlint/releases/download/v${VERSION}/${file}"
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT

echo "actionlint not found: fetching pinned v$VERSION ($os/$arch) into $CACHE ..." >&2
command -v curl >/dev/null 2>&1 || { echo "curl is required to fetch actionlint" >&2; exit 1; }
curl -fsSL --retry 2 -o "$tmp/$file" "$url" || { echo "download failed: $url" >&2; exit 1; }

if command -v sha256sum >/dev/null 2>&1; then got="$(sha256sum "$tmp/$file" | awk '{print $1}')"
else got="$(shasum -a 256 "$tmp/$file" | awk '{print $1}')"; fi
if [ "$got" != "$sum" ]; then
  echo "checksum mismatch for $file (got $got, expected $sum); not using it" >&2; exit 1
fi

tar -xzf "$tmp/$file" -C "$tmp" actionlint
mkdir -p "$CACHE"
mv "$tmp/actionlint" "$CACHE/actionlint"
chmod +x "$CACHE/actionlint"
echo "actionlint v$VERSION ready (checksum verified)" >&2
echo "$CACHE/actionlint"
