# IPL Player Auction Room

A real-time multiplayer IPL player auction web app built with React, Vite, Tailwind CSS, Django, Django REST Framework, Django Channels (Daphne + Redis), and PostgreSQL.

> **Disclaimer:** This is an unofficial fan project. It is not affiliated with the IPL, BCCI, or any franchise.

## Tech Stack
- **Frontend:** React, Vite, Tailwind CSS
- **Backend:** Django, Django REST Framework, Django Channels (Daphne ASGI)
- **Database & Cache:** PostgreSQL, Redis
- **Data Source:** [Cricsheet](https://cricsheet.org/downloads) (IPL male ball-by-ball JSON & Register)

## Features
- Private auction rooms supporting **2 to 15 teams** with 16 distinct team colours
- Cricsheet IPL ball-by-ball stats & 0–100 percentile ratings

## Local Setup
*(Updated as phases are completed.)*

1. Copy `.env.example` to `.env` and fill in your local values.
2. Start PostgreSQL and Redis (or run `docker compose up -d`).
