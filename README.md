# SmartTrip AI

Travel smarter. Explore further.

[![CI](https://github.com/arjun250/SmartTrip-AI/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/arjun250/SmartTrip-AI/actions/workflows/ci.yml)

SmartTrip AI is a travel planning app for discovering destinations, creating editable itineraries, tracking entered expenses, and checking a short weather forecast. It uses React + TypeScript, FastAPI, SQLAlchemy, and PostgreSQL.

**Live application:** [smart-trip-ai-one.vercel.app](https://smart-trip-ai-one.vercel.app/)

## Project layout

- `frontend/src/App.tsx`: route and page components.
- `frontend/src/style.css`: responsive visual styling, including the mobile navigation bar and dark theme.
- `backend/app/main.py`: API routes, authentication, ownership checks, and request rate limiting.
- `backend/app/models.py`, `schemas.py`, `services.py`: persistence, validation, and external service integrations.
- `backend/alembic`: database migrations. The current schema is revision `0004_trip_travel_estimates`.
- `backend/tests`: API and service tests.

## Implemented features

- Account registration, login, profile name changes, JWT sessions, and protected API operations.
- Trip planning with dates, origin, destination, travelers, budget, travel style, interests, transport, and accommodation preferences.
- Saved trip list, detail view, edit and duplicate actions, delete, and itinerary regeneration.
- Day-by-day itinerary editing and structured AI generation. When no provider key is available or a response is invalid, a clearly generic draft is created.
- Persistent chat sessions with recent conversation context.
- Curated destination discovery and text search.
- Open-Meteo forecast data, Nominatim geocoding, and an OpenStreetMap Leaflet map.
- User-entered expenses with dates, category totals, daily spending, remaining budget estimates, and interactive charts.
- Responsive layouts and a light/dark theme.

The destination catalog is curated in the API. The map shows the geocoded destination pin; it does not claim live attraction, hotel, restaurant, or route data. Forecasts cover the next five days and do not predict weather for distant trip dates. Prices and itinerary spending are estimates only.

## Local setup

### Backend

1. `cd backend`
2. `python -m venv .venv` and activate the environment.
3. `pip install -r requirements.txt`
4. Copy `.env.example` to `.env`. For local SQLite, set `DATABASE_URL=sqlite:///./smarttrip.db`; set a strong `SECRET_KEY`. Add `OPENAI_API_KEY` to enable provider-backed responses.
5. Run `alembic upgrade head`.
6. Run `uvicorn app.main:app --reload`.

API docs: `http://localhost:8000/docs`.

### Frontend

1. `cd frontend`
2. Run `npm install`.
3. Set `VITE_API_URL` if the API is not at `http://localhost:8000/api`.
4. Run `npm run dev`.

### Docker Compose

Copy the root `.env.example` to `.env` and replace the PostgreSQL password and JWT secret with strong random values. Then run `docker compose up --build`. The frontend is served at `http://localhost:8080`, and the API at `http://localhost:8000`. Docker Compose runs local Alembic migrations before starting the API. The Render image starts the API with Render's dynamic `PORT`; production migrations run once in the gated GitHub Actions deployment workflow.

## Deployment

| Component | Platform |
| --- | --- |
| Frontend | Vercel |
| Backend API | Render |
| Database | Neon PostgreSQL |
| CI/CD | GitHub Actions |

### CI and production CD

The [CI workflow](.github/workflows/ci.yml) runs on pull requests targeting `main` and pushes to `main`. Its backend job installs the Python requirements and runs `pytest`; its frontend job installs dependencies with `npm ci` and verifies the production build with `npm run build`. A failed test or build fails CI.

The [production deployment workflow](.github/workflows/deploy-production.yml) runs after successful CI for a push to `main`. Production CD is gated by the GitHub repository variable `PRODUCTION_DEPLOY_ENABLED`, which must equal `true`. The workflow checks out the CI-tested commit SHA, runs one Alembic migration against Neon PostgreSQL, then deploys that commit to Render. It waits for Render to report the deployment as live and verifies the deployed commit SHA before uploading the prebuilt frontend to Vercel. The backend health endpoint is [`/api/health`](https://smarttrip-backend-0ejz.onrender.com/api/health).

```mermaid
flowchart LR
    Developer --> GitHub
    GitHub --> CI[GitHub Actions CI]
    CI --> CD[Production CD<br/>gate: PRODUCTION_DEPLOY_ENABLED=true]
    CD --> Migration[Neon PostgreSQL<br/>Alembic migration]
    Migration --> Render[Render backend<br/>live and SHA verified]
    Render --> Vercel[Vercel frontend]
```

Production provider configuration and troubleshooting details are in [`docs/production-deployment.md`](docs/production-deployment.md). The repository does not contain deployment credentials or database connection values.

## Checks

- Backend tests: from `backend`, run `python -m pytest -q`.
- Frontend production build: from `frontend`, run `npm run build`.

External API calls are made by the backend. Open-Meteo and Nominatim can be unavailable or rate limited, in which case the app reports unavailable weather or map data. The in-process API rate limit is intended for modest portfolio use; deploy behind a shared rate limiter for multi-worker production.
