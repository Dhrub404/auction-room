# IPL Player Auction Room

A real-time multiplayer IPL player auction web app built with React, Vite, Tailwind CSS, Django, Django REST Framework, Django Channels (Daphne + Redis), and PostgreSQL (with local SQLite fallback).

> **Disclaimer:** This is an unofficial fan project. It is not affiliated with the IPL, BCCI, or any franchise.

## Features
- Private auction rooms supporting **2 to 15 teams** with 16 distinct team colours
- Shareable 6-character code, direct link (`/room/CODE`), WhatsApp share, and QR code
- 5 Cricsheet-powered player pool categories (All-Time Stars, Season Special, Random Mix, Emerging Players, Custom Pool)
- Real-time WebSocket bidding with atomic `select_for_update()` race protection, server-authoritative countdown timer, clock sync, and auto-reconnect
- Structured (role minimums) and All Mixed composition modes, overseas limits (8 squad / 4 XI), minimum purse reserve checks, and Pass-to-close
- Host controls: pause, resume, skip, undo last sale, end auction, transfer host, kick in lobby
- Post-auction Results: Playing XI + Captain/Vice-Captain selector, 0–100 team score & leaderboard, awards, PNG & CSV export, Rematch

## Local Setup

### Backend
```bash
cd backend
python -m venv venv
# Windows: venv\Scripts\activate  |  macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py build_players
daphne -b 127.0.0.1 -p 8000 config.asgi:application
```
*(By default, local dev uses SQLite `backend/db.sqlite3` and `InMemoryChannelLayer` when `DATABASE_URL` and `REDIS_URL` are unset. Set them in `.env` for PostgreSQL and Redis.)*

### Frontend
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

## Running Tests
```bash
cd backend
pytest apps/
```

## Deployment
- **Backend (Render):** Use `render.yaml` (Daphne ASGI + Managed PostgreSQL + Redis). Set `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, and `WS_ALLOWED_ORIGINS` to your Vercel domain.
- **Frontend (Vercel):** Deploy `/frontend` with `VITE_API_BASE_URL` and `VITE_WS_BASE_URL` pointing to your Render backend (`https://.../api` and `wss://.../ws`). `frontend/vercel.json` handles SPA routing.
