# startcreative.ca

Website for **Start Creative** — photography, videography and production in Ottawa, Gatineau, Montréal and Toronto.

## Deploy (Coolify)
- Build pack: **Dockerfile** (`Dockerfile` in repo root), port **80**
- Domains: `https://startcreative.ca`, `https://www.startcreative.ca`
- Health check: `/healthz`

## Edit
- Page: `index.html` (EN/FR text lives in `data-en` / `data-fr` attributes)
- Photos: `img/` (`hero.jpg`, `work-01.jpg` … `work-10.jpg`)

## Booking app (`booking-app/`)
Separate Coolify app (Dockerfile in `booking-app/`), served at `https://startcreative.ca/booking`.
Env: `PUBLIC_URL=https://startcreative.ca/booking`, `BASE_PATH=/booking`, `ADMIN_PASSWORD`, `SESSION_SECRET`, `TIMEZONE=America/Toronto`,
optional `TOTP_DISABLE=1` (turns two-step login off if the phone is lost), `NTFY_TOPIC`, `TELEGRAM_BOT_TOKEN`, `SMTP_*`/`NOTIFY_EMAIL`. Persistent storage at `/data`. Admin panel: `/booking/admin`.
