# BrickTracker v2 (in progress)

Clean-room rewrite living alongside v1 (the production app in the repo
root). v1 stays untouched and running throughout this transition - v2
is being built independently, using v1 only as a reference for business
logic and quirks, not as a codebase it builds on. See the approved v2
plan for full context (tech stack, schema, roadmap).

## Stack

- Backend: FastAPI + SQLAlchemy 2.0 + Alembic + PostgreSQL
- Frontend: React + TypeScript + Ionic React + Vite

## Local development

Everything runs via Docker Compose - no local venv or `node_modules`
assumed as the source of truth, matching v1's own dev convention.

```
cp v2/backend/.env.sample v2/backend/.env   # fill in BK2_BRICKSET_API_KEY
docker compose -f v2/docker-compose.yml up --build
```

- Backend: http://localhost:8000 (OpenAPI docs at `/docs`)
- Frontend: http://localhost:5173
- Postgres: localhost:5433 (user/pass/db: `bricktracker`/`bricktracker`/`bricktracker_v2`)

This is a separate stack from v1's `compose.dev.yaml` - both can run at
the same time on different ports.

### First-time database setup

```
docker compose -f v2/docker-compose.yml exec backend alembic upgrade head
docker compose -f v2/docker-compose.yml exec backend python -m app.seed_admin <username> <password>
```

### Applying schema changes

```
docker compose -f v2/docker-compose.yml exec backend alembic revision --autogenerate -m "describe the change"
docker compose -f v2/docker-compose.yml exec backend alembic upgrade head
```
