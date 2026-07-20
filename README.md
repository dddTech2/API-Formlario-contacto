# N&O Holding — Contact Form API

FastAPI service that persists website contact leads and delivers internal + prospect
confirmation emails through Mailcow SMTP.

## Endpoints

- `POST /api/v1/leads` — accepts `{full_name, email, phone, service_interest, project_brief, website}`.
  `website` is a honeypot: any non-empty value returns `422`.
- `GET /health` — returns `{"status": "ok"}`.

Responses: `201` (created), `422` (validation/honeypot), `429` (rate limited — 5 req/IP/hour),
`503` (lead persisted but SMTP delivery failed).

## Local development

```bash
python -m venv .venv
.venv/Scripts/activate          # or source .venv/bin/activate on Unix
pip install -r requirements.txt
pytest -v
uvicorn app.main:app --reload --port 8000
```

Copy `.env.example` to `.env` and configure Mailcow credentials before enabling SMTP.

## Docker deployment

```bash
cp .env.example .env
# edit .env with real Mailcow credentials
docker compose up --build -d
docker compose logs -f
```

The named volume `contact_leads_data` persists `data/contact_leads.db`.

## Nginx reverse proxy (`api.nyoholding.com`)

```nginx
server {
    listen 443 ssl http2;
    server_name api.nyoholding.com;

    ssl_certificate     /etc/letsencrypt/live/api.nyoholding.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/api.nyoholding.com/privkey.pem;

    add_header Strict-Transport-Security "max-age=31536000" always;
    add_header X-Content-Type-Options nosniff always;

    location / {
        proxy_pass         http://127.0.0.1:8000;
        proxy_set_header   Host              $host;
        proxy_set_header   X-Real-IP         $remote_addr;
        proxy_set_header   X-Forwarded-For   $proxy_add_x_forwarded_for;
        proxy_set_header   X-Forwarded-Proto $scheme;
    }
}

server {
    listen 80;
    server_name api.nyoholding.com;
    return 301 https://$host$request_uri;
}
```

The `X-Forwarded-For` header is honored by the rate limiter to identify real client IPs.

## Backups

The volume holds every persisted lead. Snapshot it before upgrades:

```bash
docker run --rm -v contact_leads_data:/data -v $(pwd):/backup \
    alpine tar czf /backup/contact_leads_$(date +%F).tar.gz -C /data .
```

Restore:

```bash
docker run --rm -v contact_leads_data:/data -v $(pwd):/backup \
    alpine sh -c "rm -rf /data/* && tar xzf /backup/contact_leads_YYYY-MM-DD.tar.gz -C /data"
```

## Tests

```bash
pytest -v
```

Covers: health endpoint, lead validation, honeypot rejection, persistence,
dual notification delivery, SMTP failure → 503, rate limiting, CORS preflight.

## WhatsApp Agent

The API also hosts a WhatsApp conversational agent (`/api/v1/whatsapp/*`)
backed by Evolution API, Gemini and Redis.

### Endpoints

- `POST /api/v1/whatsapp/inbox` — Evolution webhook receiver.
- `GET /api/v1/whatsapp/health` — dependency status (Evolution / Redis / Gemini).
- `GET /api/v1/whatsapp/metrics` — in-memory counters.

### Configure Evolution API webhook

In your Evolution instance, set the webhook URL to:

    https://api.nyoholding.com/api/v1/whatsapp/inbox

And set the shared token to match `EVOLUTION_WEBHOOK_VERIFY_TOKEN`.

### Sandbox mode

While `WHATSAPP_SANDBOX_ENABLED=true`, only phones listed in `ALLOWED_PHONES`
(CSV of E.164 numbers) receive responses. Everyone else is silently ignored.

Set `WHATSAPP_SANDBOX_ENABLED=false` to open to the public.

### Production migration

Apply `docs/migrations/2026-07-19-whatsapp-agent.py` against your existing
`contact_leads.db` before deploying for the first time:

    python docs/migrations/2026-07-19-whatsapp-agent.py /path/to/contact_leads.db

The `conversations` and `messages` tables are created automatically by the
app on boot.
