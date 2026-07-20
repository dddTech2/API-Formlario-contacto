# WhatsApp Agent — Production Smoke Test

Run after deploying. All items must pass before opening the sandbox.

## Pre-checks

- [ ] `docker compose ps` shows `contact-api` and `redis` as `healthy`.
- [ ] `curl https://api.nyoholding.com/api/v1/whatsapp/health` returns
      `evolution_api: configured`, `redis: configured`, `gemini: configured`.
- [ ] Evolution API webhook shows as "active" in its panel.
- [ ] `ALLOWED_PHONES` contains your test number.

## Manual scenarios

Run each from your whitelisted WhatsApp number.

### 1. Smoke test

- [ ] Send "Hola" → bot replies within `DEBOUNCE_SECONDS + 5` seconds.
- [ ] Reply is in Spanish, ≤ 4 sentences.

### 2. Debounce (burst)

- [ ] Send 5 messages in 3 seconds (e.g. "Hola", "tengo", "una", "pregunta", "rápida").
- [ ] Bot replies exactly once, referencing the full concatenation.

### 3. Qualification flow

- [ ] "Hola, soy Ana, somos 50 personas, busco IA" → bot qualifies and replies.
- [ ] `comercial@nyoholding.com` receives an email.
- [ ] `INTERNAL_PHONE` receives a WhatsApp notification.
- [ ] SQLite: `leads` table has a row with `source='whatsapp'`, `qualification_status='qualified'`.

### 4. Handoff

- [ ] "quiero hablar con una persona" → bot replies with standby message.
- [ ] `INTERNAL_PHONE` receives a WhatsApp notification.
- [ ] SQLite: `leads.requires_human = 1`.

### 5. Out of sandbox

- [ ] From a non-whitelisted number, send "Hola" → no reply from bot.
- [ ] `GET /api/v1/whatsapp/inbox` still returns `200`.

### 6. Go-live

- [ ] Set `WHATSAPP_SANDBOX_ENABLED=false`, restart container.
- [ ] Repeat scenarios 1–4 from a real prospect's number.
