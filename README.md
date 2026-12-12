# Cuadralo — Appointment Booking System

A full-stack appointment booking platform with:
- **FastAPI** backend + PostgreSQL
- **Telegram bot** for clients — powered by **AI** (Gemini / OpenAI / Ollama — natural language, no commands needed)
- **Web dashboard** for the business owner
- **LLM chat demo** for web booking

---

## Quick Start (for coworkers)

> Your teammate gives you the `.env` file. That's all you need.

```bash
git clone https://github.com/Dixter999/cuentalo.git
cd cuentalo

# Drop the .env file your coworker gave you into infra/
cp /path/to/.env infra/.env

# Start everything
cd infra
docker compose up --build -d

# Apply database migrations
docker compose exec api alembic upgrade head

# Load sample data (services, schedules, demo appointments)
docker compose exec api python -m backend.scripts.seed_pilot
```

Done. Open `http://localhost/` for the dashboard. The Telegram bot is already running.

---

## Table of Contents

1. [What's in the .env](#whats-in-the-env)
2. [Services & Ports](#services--ports)
3. [Access the App](#access-the-app)
4. [Telegram Bot — Client Guide](#telegram-bot--client-guide)
5. [Dashboard — Business Owner Guide](#dashboard--business-owner-guide)
6. [LLM Chat Demo](#llm-chat-demo)
7. [Data Export](#data-export)
8. [API Reference](#api-reference)
9. [Common Issues](#common-issues)
10. [Project Structure](#project-structure)

---

## What's in the .env

The `.env` file goes in `infra/` and contains all secrets. **Never commit it.**

| Variable | What it does | Where to get it |
|----------|-------------|-----------------|
| `POSTGRES_USER` | DB username | Pick any (default: `cuadralo`) |
| `POSTGRES_PASSWORD` | DB password | Pick any |
| `POSTGRES_DB` | DB name | Pick any (default: `cuadralo`) |
| `DATABASE_URL` | Full DB connection string | Auto-composed from above |
| `SECRET_KEY` | JWT signing key | `openssl rand -hex 32` |
| `TELEGRAM_BOT_TOKEN` | Telegram bot API token | [@BotFather](https://t.me/BotFather) → `/newbot` |
| `BUSINESS_ID` | UUID of your business | Created on first login, see [First-time setup](#first-time-setup) |
| `GEMINI_API_KEY` | Google Gemini API key | See [How to get API keys](#how-to-get-api-keys) |
| `OPENAI_API_KEY` | OpenAI / ChatGPT key | See [How to get API keys](#how-to-get-api-keys) |
| `GLM4_API_KEY` | Zhipu AI key (paid only) | See [How to get API keys](#how-to-get-api-keys) |
| `GLM4_MODEL` | GLM-4 model name | Default: `glm-4-plus` |

> **If your coworker already has the system running**, they just send you their `infra/.env` file — it has everything pre-configured including the `BUSINESS_ID` and API keys. You both share the same Telegram bot and business.

See `.env.example` for a template with all variables.

### How to get API keys

The bot needs **at least one** LLM provider configured. They are tried in order: Gemini → OpenAI → GLM-4 → Ollama.

#### 1. Google Gemini (recommended — free tier available)

1. Go to [Google AI Studio](https://aistudio.google.com/)
2. Sign in with your Google account
3. Click **"Get API key"** in the left sidebar
4. Click **"Create API key"** → select a project (or create one)
5. Copy the key (starts with `AIzaSy...`)
6. Paste it in `infra/.env`:
   ```
   GEMINI_API_KEY=AIzaSy...your-key-here
   GEMINI_MODEL=gemini-2.5-flash
   ```

**Free tier**: 15 requests/minute, 1M tokens/day. More than enough for a small business.

#### 2. OpenAI / ChatGPT (paid — most reliable)

1. Go to [platform.openai.com](https://platform.openai.com/)
2. Sign up or log in
3. Go to **API keys** → **"Create new secret key"**
4. Copy the key (starts with `sk-proj-...`)
5. Add credit: **Settings → Billing → Add payment method** → add $5-10
6. Paste it in `infra/.env`:
   ```
   OPENAI_API_KEY=sk-proj-...your-key-here
   OPENAI_MODEL=gpt-4o-mini
   ```

**Cost**: `gpt-4o-mini` costs ~$0.15 per 1M input tokens. A typical booking conversation costs < $0.001.

#### 3. Ollama (free — runs locally, no API key needed)

1. Install Ollama: [ollama.com/download](https://ollama.com/download)
2. Pull a model:
   ```bash
   ollama pull llama3.1:8b
   ```
3. Start Ollama: `ollama serve`
4. In `infra/.env`:
   ```
   OLLAMA_BASE_URL=http://host.docker.internal:11434
   OLLAMA_MODEL=llama3.1:8b
   ```

**Note**: Requires a decent GPU (8GB+ VRAM) for fast responses. CPU-only is slow.

#### 4. GLM-4 / Zhipu AI (paid only — free models retired March 2026)

1. Go to [open.bigmodel.cn](https://open.bigmodel.cn/)
2. Register and get an API key
3. **Add credit**: Go to your console → Billing → Recharge (充值)
4. The only surviving model is `glm-4-plus` (all others including `glm-4-flash` were retired)
5. Paste in `infra/.env`:
   ```
   GLM4_API_KEY=your-key-here
   GLM4_MODEL=glm-4-plus
   ```

**Note**: GLM-4 is 3rd in priority (Gemini → OpenAI → **GLM-4** → Ollama). It's only used if Gemini and OpenAI keys are not set or fail.

---

## Services & Ports

After `docker compose up`:

| Service | Purpose | Port |
|---------|---------|------|
| `db` | PostgreSQL 16 | 5432 (internal only) |
| `api` | FastAPI backend | 8000 (internal only) |
| `bot` | Telegram bot + LLM | — (polls Telegram API) |
| `nginx` | Reverse proxy + frontend | **80** (exposed) |

All traffic goes through nginx on port 80.

---

## Access the App

| URL | What |
|-----|------|
| `http://localhost/` | Business dashboard (appointment timeline) |
| `http://localhost/booking.html` | LLM chat demo (web booking) |
| `http://localhost/api/v1/docs` | API docs (Swagger) |
| `http://localhost/api/v1/export/appointments` | Export your appointments (login required) |

From another machine on the LAN, replace `localhost` with the server IP.

### First-time setup

1. Open `http://localhost/` — login with the credentials from the seed script
2. The `BUSINESS_ID` is already set if you got the `.env` from a coworker
3. If starting fresh: register via the API, copy the business UUID into `.env`, restart: `docker compose restart bot`

---

## Telegram Bot — Client Guide

The bot uses **GLM-4 AI** to understand natural language. Clients don't need to memorize commands — they just talk normally.

### Getting started

1. Search your bot on Telegram (by the username you set in @BotFather)
2. Press **Start** — the bot asks for your name
3. Type your name — you're registered

### Booking an appointment

Just say what you want:

> "Quiero cortarme el pelo el sábado"
> "Reservar barba para mañana"
> "Me gustaría una cita el viernes por la mañana"

The AI will:
1. Identify the service and date
2. Check real availability (no invented slots)
3. Show available times
4. Confirm the booking

### Cancelling

> "Quiero cancelar mi cita"
> "Cancela la cita del viernes"

### Rescheduling

> "Quiero cambiar mi cita a otro día"
> "Mover la cita al lunes"

### Checking appointments

> "¿Qué citas tengo?"
> "Mis citas"

### Fallback commands (still work)

| Command | Action |
|---------|--------|
| `/reservar` | Step-by-step booking (button flow) |
| `/cancelar` | Cancel with button selection |
| `/cambiar` | Reschedule with button selection |
| `/miscitas` | List your appointments |
| `/ayuda` | Show help |
| `/horarios` | Show opening hours |

> The AI handles all of the above through free text. Commands are just a fallback.

### How it works under the hood

The bot sends your message to the configured LLM (Gemini, OpenAI, or Ollama). The LLM has access to tools:
- `check_availability` — queries real slots from the database
- `create_booking` — creates real appointments
- `list_services` — shows what's available
- `cancel_appointment` — cancels real appointments
- `reschedule_appointment` — changes date/time of existing appointments
- `list_my_appointments` — shows your confirmed appointments

The LLM never invents data — it always calls the real API.

---

## Dashboard — Business Owner Guide

Access at `http://localhost/`

### Appointments tab
- Timeline view of all appointments
- Click to cancel or mark as completed
- Real-time updates via WebSocket (new bookings appear instantly)

### Services tab
- Add/edit/delete services (name, duration, price)
- Toggle services active/inactive

### Schedule tab (working hours)
- Toggle each day open/closed
- Set start and end time per day
- Click **Guardar** to save

### Closed days
- Add dates when the business is closed
- **Notificar clientes** — auto-cancels all appointments on that day and sends each client a Telegram notification

---

## LLM Chat Demo

Access at `http://localhost/booking.html`

A web chat interface that simulates a client booking through conversation. Uses the same LLM + tool calling as the Telegram bot but runs in the browser.

Supports:
- **GLM-4**, **OpenAI** or **Ollama**, chosen in the settings panel

The backend never hands out its API keys: enter your own in the settings panel.

---

## Data Export

A logged-in business can download its own appointments. `$TOKEN` is the
`access_token` returned by `/api/v1/auth/login`.

```bash
# Download as JSON
curl -H "Authorization: Bearer $TOKEN" http://localhost/api/v1/export/appointments

# Download as CSV
curl -H "Authorization: Bearer $TOKEN" "http://localhost/api/v1/export/appointments?fmt=csv" -o appointments.csv
```

The WebSocket at `/ws/business/{id}` requires the same token, sent as the first
message: `{"type": "auth", "token": "..."}`.

---

## API Reference

Base URL: `http://localhost/api/v1`

### Authentication

```bash
# Login
curl -X POST http://localhost/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "owner@example.com", "password": "yourpassword"}'

# Response: {"access_token": "...", "token_type": "bearer"}
# Use: Authorization: Bearer <token>
```

### Key endpoints

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `POST` | `/auth/login` | No | Get JWT token |
| `POST` | `/auth/refresh` | Yes | Refresh token |
| `GET` | `/business/{id}/appointments` | Yes | List appointments |
| `POST` | `/business/{id}/appointments` | Yes | Create appointment |
| `PATCH` | `/appointments/{id}/cancel` | Yes | Cancel appointment |
| `PATCH` | `/appointments/{id}/complete` | Yes | Mark completed |
| `PATCH` | `/appointments/{id}/reschedule` | Yes | Reschedule |
| `GET` | `/business/{id}/services` | Yes | List services |
| `POST` | `/business/{id}/services` | Yes | Create service |
| `GET` | `/business/{id}/schedules` | Yes | Get working hours |
| `PUT` | `/business/{id}/schedules` | Yes | Update hours |
| `GET` | `/business/{id}/clients` | Yes | List clients |
| `GET` | `/business/{id}/closed-days` | Yes | List closed days |
| `POST` | `/business/{id}/closed-days` | Yes | Add closed day |
| `DELETE` | `/business/{id}/closed-days/{date}` | Yes | Remove closed day |
| `POST` | `/business/{id}/closed-days/{date}/notify` | Yes | Cancel + notify |
| `GET` | `/business/{id}/availability?date=YYYY-MM-DD&service_id=UUID` | Yes | Available slots |
| `GET` | `/export/appointments` | Yes | Export own appointments (JSON/CSV) |
| `GET` | `/health` | No | Health check |

Full interactive docs: `http://localhost/api/v1/docs`

---

## Common Issues

### Bot not responding

```bash
docker compose logs bot --tail=50
```

Causes:
- `TELEGRAM_BOT_TOKEN` wrong or missing
- `BUSINESS_ID` not set (bot can't look up services)
- No LLM configured (all keys empty and no Ollama running)
- Database not migrated → run `docker compose exec api alembic upgrade head`

### LLM errors in bot logs

If you see `httpx.HTTPStatusError` or timeout errors:
- Check your API key is valid (Gemini, OpenAI, or GLM-4)
- Providers are tried in order: Gemini → OpenAI → GLM-4 → Ollama
- If all fail, the bot falls back to a help message
- Check `docker compose logs bot --tail=50` for the specific error

### Database is empty

```bash
docker compose exec api alembic upgrade head
docker compose exec api python -m backend.scripts.seed_pilot
```

### Rebuild after code changes

```bash
docker compose up --build -d
```

### View all logs

```bash
docker compose logs -f
```

### Port 80 already in use

```bash
# Check what's using it
sudo lsof -i :80
# Or change the port in docker-compose.yml: "8080:80"
```

---

## Project Structure

```
cuadralo/
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI route handlers
│   │   ├── bot/            # Telegram bot handlers
│   │   │   └── handlers/   # booking, cancel, reschedule, natural_booking (LLM)
│   │   ├── core/           # Config, database, auth, security
│   │   ├── models/         # SQLAlchemy ORM models
│   │   ├── schemas/        # Pydantic request/response schemas
│   │   └── services/       # Business logic (appointments, availability, LLM, export)
│   ├── alembic/            # Database migrations
│   └── scripts/            # Seed data, utilities
├── demo/                   # Web dashboard + LLM chat (HTML/JS)
├── flutter_app/            # Flutter web client (optional)
├── infra/
│   ├── docker-compose.yml  # Main compose file
│   ├── nginx.conf          # Reverse proxy config
│   └── .env                # Your secrets (not committed)
├── tests/                  # pytest test suite
└── .env.example            # Template for .env
```
