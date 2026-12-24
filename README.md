# SmartTrip AI

Travel smarter. Explore further.

SmartTrip AI is a travel planning app for discovering destinations, creating editable itineraries, tracking entered expenses, and checking a short weather forecast. It uses React + TypeScript, FastAPI, SQLAlchemy, and PostgreSQL.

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

## Production deployment

Production CI-gated deployment setup, required provider configuration, secrets, and rollout troubleshooting are documented in [`docs/production-deployment.md`](docs/production-deployment.md). Production deployment remains disabled until its GitHub Actions flag is explicitly enabled after setup and approval.

## Checks

- Backend tests: from `backend`, run `pytest`.
- Frontend production build: from `frontend`, run `npm run build`.

## Phase 1 CI (GitHub Actions)

The `CI` workflow in `.github/workflows/ci.yml` runs on pull requests targeting `main` and pushes to `main`. Its independent Ubuntu jobs install Python 3.12 backend requirements and run `python -m pytest -q`, or install Node.js 22 frontend dependencies with `npm ci` and run `npm run build`. A failing test or build fails its job and the workflow. No CI secrets or repository variables are required.

The full backend suite has been observed to stall on this Windows development environment before its first test starts. A faulthandler trace located the wait in AnyIO/Starlette `TestClient` startup while Python's Windows asyncio loop creates its local socket pair, rather than inside a test or application endpoint. CI uses Ubuntu; verify the workflow result there. The backend service tests run locally with `python -m pytest -q tests/test_services.py`.

This section documents CI only. Deployments and production credentials are not configured by this workflow.

External API calls are made by the backend. Open-Meteo and Nominatim can be unavailable or rate limited, in which case the app reports unavailable weather or map data. The in-process API rate limit is intended for modest portfolio use; deploy behind a shared rate limiter for multi-worker production.
