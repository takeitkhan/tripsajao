#!/usr/bin/env bash
# Packs every template into dist/<name>.zip (core files copied in, so each zip is self-contained).
set -e
cd "$(dirname "$0")"; rm -rf dist; mkdir dist
for t in voyage compass haven tide; do
  mkdir -p "dist/$t"; cp -r "$t"/. "dist/$t/"; cp -r core "dist/$t/core"; sed -i.bak 's#"\.\./core/#"core/#g' "dist/$t/index.html"; rm -f "dist/$t/index.html.bak"
  (cd dist && zip -qr "$t.zip" "$t" && rm -rf "$t")
done
ls -1 dist
