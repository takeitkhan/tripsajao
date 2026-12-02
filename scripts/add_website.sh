#!/usr/bin/env bash
# Publish one ready-made website for one agency, on its own domain.
#   ./scripts/add_website.sh <template> <domain> <website-key> [--api https://api.tripsajao.com]
#   ./scripts/add_website.sh voyage bongtrip.tripsajao.com web_AbC123...
#   ./scripts/add_website.sh haven nobodol.com web_XyZ789...
# template: voyage | compass | haven | tide.  The website key is in the agency's admin: API access > Website key.
# Run on the server, inside the project folder. Safe to run again (it updates the site).
set -euo pipefail
T="${1:?template}"; D="${2:?domain}"; K="${3:?website key}"; API="https://api.tripsajao.com"
[ "${4:-}" = "--api" ] && API="${5:?api address}"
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
