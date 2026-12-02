# Deploy Trip Sajao to a server (tripsajao.com + agency websites)

What runs: Postgres, Redis, the API, a worker, a scheduler, the 10-minute hold listener, and **Caddy** (the gateway: HTTPS certificates by itself).

| Address | What |
|---|---|
| `tripsajao.com`, `www` | marketplace |
| `business.tripsajao.com` | product website |
| `app.tripsajao.com` | admin console, partner portal, `/platform/` super admin |
| `api.tripsajao.com` | the API (agency websites call it) |
| `<agency>.tripsajao.com`, `nobodol.com` | an agency's own ready-made website |

Needs: a Linux server (Ubuntu 22.04+, 2 GB RAM or more), ports 80 and 443 open, Docker with Compose **v2.24 or newer**.

## 1. DNS
At your domain registrar make A records pointing to the server IP:
`tripsajao.com`, `www`, `business`, `app`, `api`, and one for each agency subdomain (or one `*` record).
For `nobodol.com`: A records for `@` and `www`. Wait until `ping api.tripsajao.com` shows the server IP.

## 2. Server and code
```bash
curl -fsSL https://get.docker.com | sh
git clone https://github.com/<you>/<repo>.git propsaas && cd propsaas     # private repo: use a deploy key or token
cp .env.example .env
```

## 3. Fill `.env` (use real secrets)
```bash
python3 - <<'PY'
import secrets, base64, os
print("JWT_SECRET=" + secrets.token_urlsafe(64)); print("API_SECRET_PEPPER=" + secrets.token_urlsafe(64))
print("COOKIE_ENCRYPTION_KEY=" + base64.urlsafe_b64encode(os.urandom(32)).decode())
for n in ("OWNER", "APP", "SYSTEM"): print(f"DB_{n}_PW=" + secrets.token_urlsafe(24))
PY
```
Paste those lines into `.env` (replace the old JWT/pepper/cookie lines) and also set:
```
DOMAIN=tripsajao.com
ACME_EMAIL=you@tripsajao.com
COOKIE_SECURE=true
PUBLIC_API_BASE_URL=https://api.tripsajao.com
REGISTRATION_MODE=approval
# PLATFORM_ALLOW=203.0.113.7        <- your own IP: only it may open /platform/
# SMTP_* and SMS_URL if you want booking emails / SMS
```
Keep `.env` private. It is in `.gitignore`, never commit it.

## 4. First start
```bash
P="-f docker-compose.yml -f deploy/docker-compose.prod.yml"
docker compose $P up -d db redis
sleep 10 && bash deploy/set-db-passwords.sh
docker compose $P up -d --build
docker compose $P exec api alembic upgrade head
docker compose $P exec api python -m scripts.create_platform_admin --name "Your Name" --email you@tripsajao.com
```
Check: `https://api.tripsajao.com/healthz`, then sign in at `https://app.tripsajao.com/platform/`.
(Tip: `alias dc='docker compose -f docker-compose.yml -f deploy/docker-compose.prod.yml'`.)

## 5. Create the four agencies
Super admin > Businesses > New business. Use the website address as the **domain**
(for example `bongtrip.tripsajao.com`, or `nobodol.com`). Give each owner's email; they sign in at `https://app.tripsajao.com/admin/`.
Each owner then opens **API access > Website key > Create website key**. The website's own domain is allowed automatically.

## 6. Publish each website
On the server, for each agency (template: `voyage`, `compass`, `haven` or `tide`):
```bash
./scripts/add_website.sh voyage  bongtrip.tripsajao.com  web_...key...
./scripts/add_website.sh haven   nobodol.com             web_...key...
```
It copies the template, writes `config.js`, adds a Caddy file and reloads the gateway. Run it again to update a site.
The agency fills Company info, menus, pages, properties and events in its admin and the website shows them at once.

## Update later
```bash
git pull && dc up -d --build && dc exec api alembic upgrade head
```

## Backups (do this before real customers)
```bash
dc exec -T db pg_dump -U propsaas_owner propsaas | gzip > /backup/propsaas-$(date +%F).sql.gz     # daily, via cron
docker run --rm -v propsaas_media:/m -v /backup:/b alpine tar czf /b/media-$(date +%F).tgz -C /m .   # uploaded photos
```
(The volume names start with the folder name; `docker volume ls` shows them.)

---

# Variant: the server already runs aaPanel / Apache / nginx (ports 80 and 443 are taken)

Do NOT stop the panel's web server. It keeps ports 80/443 and the HTTPS certificates (issued in the panel). Our Caddy listens only on `127.0.0.1:8080`, and the panel forwards the platform domains to it. Agency websites are plain static files, so the panel serves them directly.

1. Put the code outside any website folder (a website folder can expose `.env`): `rsync -a --exclude .user.ini /www/wwwroot/tripsajao.com/ /opt/propsaas/ && cd /opt/propsaas`
2. In `.env` add: `COMPOSE_FILE=docker-compose.yml:deploy/docker-compose.prod.yml:deploy/docker-compose.behind-proxy.yml` (then plain `docker compose ...` uses all three files).
3. Follow steps 3 and 4 above with plain `docker compose` instead of `dc`. Check with `curl -s -H "Host: api.tripsajao.com" http://127.0.0.1:8080/healthz`.
4. In aaPanel, for each of `tripsajao.com` (+www), `app.`, `api.`, `business.`: add the site, get the Let's Encrypt certificate, then **Reverse proxy** to `http://127.0.0.1:8080` and turn on "send domain" (`$host`).
5. For each agency website: add the site in aaPanel with SSL, then `./scripts/add_website.sh <template> <domain> <web_key> --to /www/wwwroot/<domain>`. The script refuses to overwrite a folder that already holds another website (set `FORCE=1` only after a backup).
