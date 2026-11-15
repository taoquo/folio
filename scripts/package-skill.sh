#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${1:-"$ROOT/dist/folio.zip"}"

mkdir -p "$(dirname "$OUT")"
rm -f "$OUT"

cd "$ROOT"

MANIFEST="$(mktemp)"
FILTERED_MANIFEST="$(mktemp)"
ZIP_MANIFEST="$(mktemp)"
MISSING_MANIFEST="$(mktemp)"
EXTRA_MANIFEST="$(mktemp)"
trap 'rm -f "$MANIFEST" "$FILTERED_MANIFEST" "$ZIP_MANIFEST" "$MISSING_MANIFEST" "$EXTRA_MANIFEST"' EXIT

{
  # Only keep tracked paths that still exist on disk. A tracked file can be
  # deleted or moved in the worktree before the deletion is staged, and the
  # archive can only ever contain real files.
  git ls-files | while IFS= read -r tracked; do
    if [ -f "$tracked" ]; then
      printf '%s\n' "$tracked"
    fi
  done
  for source in \
    assets/diagrams/generated/catalog/png \
    assets/templates/web \
    references/web \
    references/profiles/web \
    scripts/drawing \
    scripts/renderers \
    scripts/diagram_catalog.py \
    scripts/pdf_metadata.py \
    scripts/drawing_host_integration.py \
    scripts/build_web.py \
    scripts/check_web.py \
    scripts/web_contracts.py \
    scripts/web_figures.py \
    scripts/web_geometry.py \
    CHANGELOG.md \
    references/decisions \
    references/schemas \
    references/fixtures \
    tests; do
    if [ -d "$source" ]; then
      find "$source" -type f
    elif [ -f "$source" ]; then
      printf '%s\n' "$source"
    fi
  done
  find references -maxdepth 1 -type f -name 'drawing-*.md'
  find references/archive -maxdepth 1 -type f -name '*.md'
  find . -maxdepth 1 -type f -name 'RELEASE_NOTES_*.md' -print | sed 's#^\./##'
  find docs/releases -maxdepth 1 -type f -name 'RELEASE_NOTES_*.md'
} | LC_ALL=C sort -u > "$MANIFEST"
awk '
  /^\.font-libs\// { next }
  /^assets\/fonts\/LXGWWenKai-(Regular|Medium)\.ttf$/ { next }
  /^assets\/fonts\/(HuiwenMincho-Regular|CormorantGaramond-Variable)\.ttf$/ { next }
  /^assets\/demos\// { next }
  /^assets\/examples\// { next }
  /^assets\/illustrations\// { next }
  /^assets\/quote\// { next }
  # Exploration keeps its notes and their conclusions; the comparison sheets
  # beside them are working renders, and two of them alone weigh 1.3MB.
  /^docs\/exploration\/.*\.png$/ { next }
  /^dist\// { next }
  /^docs\/audits\// { next }
  /^docs\/acceptance\// { next }
  /^scripts\/(repair_evidence|build_repair_report)\.py$/ { next }
  /^scripts\/templates\/repair-comparison\.html$/ { next }
  /^\.vercel\// { next }
  /(^|\/)__pycache__\// { next }
  /\.pyc$/ { next }
  /(^|\/)\.DS_Store$/ { next }
  { print }
' "$MANIFEST" > "$FILTERED_MANIFEST"

# -X drops extra file attributes (uid/gid, extended timestamps) so the archive
# only depends on file contents, names, and the normalized mtime below.
zip -qX "$OUT" -@ < "$FILTERED_MANIFEST"

zipinfo -1 "$OUT" | sort > "$ZIP_MANIFEST"
sort "$FILTERED_MANIFEST" -o "$FILTERED_MANIFEST"
comm -23 "$FILTERED_MANIFEST" "$ZIP_MANIFEST" > "$MISSING_MANIFEST"
comm -13 "$FILTERED_MANIFEST" "$ZIP_MANIFEST" > "$EXTRA_MANIFEST"

if [ -s "$MISSING_MANIFEST" ]; then
  echo "ERROR: package missing tracked source file(s):" >&2
  sed 's/^/  /' "$MISSING_MANIFEST" >&2
  exit 1
fi

if [ -s "$EXTRA_MANIFEST" ]; then
  echo "ERROR: package contains unexpected file(s):" >&2
  sed 's/^/  /' "$EXTRA_MANIFEST" >&2
  exit 1
fi

# The listing is a variable rather than a pipe for every check below: under
# `set -o pipefail`, `zipinfo | grep -q` is a race between grep exiting early
# and zipinfo taking SIGPIPE, which makes the result depend on archive size.
ARCHIVE_LISTING="$(zipinfo -1 "$OUT")"

if grep -qE 'assets/fonts/LXGWWenKai-(Regular|Medium)\.ttf$' <<<"$ARCHIVE_LISTING"; then
  echo "ERROR: bundled LXGWWenKai TTF found in $OUT" >&2
  exit 1
fi

# The quote card's two faces are 24MB of Chinese plus a Latin old-style. They
# stay in the repository, which is where a card is built from; the archive is
# capped well below their size.
if grep -qE 'assets/fonts/(HuiwenMincho-Regular|CormorantGaramond-Variable)\.ttf$' <<<"$ARCHIVE_LISTING"; then
  echo "ERROR: bundled quote card TTF found in $OUT" >&2
  exit 1
fi

if grep -qE '^assets/quote/' <<<"$ARCHIVE_LISTING"; then
  echo "ERROR: published quote cards found in $OUT" >&2
  exit 1
fi

if grep -qE '^\.font-libs/' <<<"$ARCHIVE_LISTING"; then
  echo "ERROR: bundled .font-libs found in $OUT" >&2
  exit 1
fi

# English body text renders from this font. A package without it cannot set an
# English document correctly, and no other step in the pipeline would notice.
if ! grep -q 'assets/fonts/SourceSerif4Variable-Roman\.ttf' <<<"$ARCHIVE_LISTING"; then
  echo "ERROR: English body font missing from $OUT (assets/fonts/SourceSerif4Variable-Roman.ttf)" >&2
  exit 1
fi

MAX_BYTES=$((5 * 1024 * 1024))
SIZE_BYTES="$(wc -c < "$OUT" | tr -d '[:space:]')"
if [ "$SIZE_BYTES" -ge "$MAX_BYTES" ]; then
  echo "ERROR: $OUT exceeds 5MB (${SIZE_BYTES} bytes)" >&2
  exit 1
fi

echo "OK: wrote $OUT"
