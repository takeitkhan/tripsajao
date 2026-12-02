#!/usr/bin/env bash
# Publish one ready-made website for one agency, on its own domain.
#   ./scripts/add_website.sh <template> <domain> <website-key> [--api https://api.tripsajao.com]
#   ./scripts/add_website.sh voyage bongtrip.tripsajao.com web_AbC123...
#   ./scripts/add_website.sh haven nobodol.com web_XyZ789...
# template: voyage | compass | haven | tide.  The website key is in the agency's admin: API access > Website key.
# Add --to /www/wwwroot/<domain> when the site is served by aaPanel/Apache (copies the finished site there).
# Run on the server, inside the project folder. Safe to run again (it updates the site).
set -euo pipefail
T="${1:?template}"; D="${2:?domain}"; K="${3:?website key}"; API="https://api.tripsajao.com"
TO=""
while [ $# -ge 5 ] || [ "${4:-}" != "" ]; do case "$4" in --api) API="${5:?api address}"; shift 2;; --to) TO="${5:?folder}"; shift 2;; *) echo "Unknown option $4"; exit 1;; esac; done
cd "$(dirname "$0")/.."
[ -d "templates/$T" ] || { echo "No template named $T (use voyage, compass, haven or tide)"; exit 1; }
[[ "$K" == web_* ]] || { echo "That is not a website key (it starts with web_)"; exit 1; }
[[ "$D" =~ ^[a-z0-9.-]+$ ]] || { echo "Domain: lowercase letters, numbers, dots and hyphens only"; exit 1; }
OUT="websites/$D"; rm -rf "$OUT"; mkdir -p "$OUT"
cp -r "templates/$T/." "$OUT/"; cp -r templates/core "$OUT/core"
sed -i 's#"\.\./core/#"core/#g' "$OUT/index.html"
cat > "$OUT/config.js" <<CFG
window.TS_CONFIG = { api: '$API', key: '$K', lang: 'en', currency: 'BDT' };
CFG
# Behind aaPanel/Apache: copy the finished site into the aaPanel site folder, Apache serves it (no Caddy file needed).
if [ -n "$TO" ]; then
  [ -d "$TO" ] || { echo "Folder $TO does not exist. Add the site in aaPanel first."; exit 1; }
  if [ -n "$(ls -A "$TO" | grep -v -E '^(index\.html|404\.html|\.user\.ini|\.htaccess|\.well-known)$' || true)" ] && [ "${FORCE:-}" != "1" ]; then
    echo "$TO already has other files. If you really want to replace that website, run again with FORCE=1 (make a backup first)."; exit 1; fi
  find "$TO" -mindepth 1 -maxdepth 1 ! -name .user.ini ! -name .well-known -exec rm -rf {} + 2>/dev/null || true
  cp -r "$OUT"/. "$TO"/ && echo "Published to $TO (served by aaPanel/Apache)."; exit 0
fi
WWW=""; [[ "$D" == *.*.* ]] || WWW=", www.$D"          # apex domains also answer on www; subdomains do not
cat > "deploy/websites/$D.caddy" <<CADDY
$D$WWW {
	encode zstd gzip
	root * /srv/websites/$D
	header Cache-Control "no-cache"
	file_server
}
CADDY
echo "Website files: $OUT   Caddy file: deploy/websites/$D.caddy"
if docker compose ps gateway >/dev/null 2>&1; then
  docker compose exec -T gateway caddy reload --config /etc/caddy/Caddyfile && echo "Gateway reloaded. https://$D is live once DNS points here."
else echo "Start the stack, then run: docker compose exec gateway caddy reload --config /etc/caddy/Caddyfile"; fi
echo "Remember: in that agency's admin (API access > Website key) the address https://$D must be allowed. Its own domain is allowed by default."
