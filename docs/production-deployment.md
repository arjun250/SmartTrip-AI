# Production deployment setup

This guide covers Phase 2 CD for the existing GitHub Actions CI workflow. It does not perform an initial deployment. Production CD stays disabled until the repository variable `PRODUCTION_DEPLOY_ENABLED` is set to `true` after the owner has completed setup and approved the first release.

## Deployment flow

1. A pull request to `main` or a push to `main` runs the existing CI workflow.
2. Only a successful CI workflow from a push to `main` can start the production workflow.
3. The deploy workflow checks out the exact commit SHA that passed CI. A repository-level deployment concurrency group serializes production runs.
4. The workflow installs the pinned Vercel CLI version `63.1.2`, pulls Vercel production settings, and builds the frontend before touching the database.
5. It runs `alembic upgrade head` exactly once from GitHub Actions against the configured Neon database. The workflow rejects a missing or non-psycopg PostgreSQL URL; it cannot silently migrate SQLite.
6. It asks Render to deploy the same commit SHA and waits for that deploy to report `live` for that SHA.
7. It uploads the already-built frontend to Vercel.

If the migration fails, neither provider deployment is triggered. If Render fails, the frontend deployment does not run. Database schema changes should remain backward compatible with the currently running API until both deployments complete.

## Provider setup

Provider accounts and Git integrations are not inspected or configured from this workspace. Before enabling CD:

1. Connect the repository to the existing Render service and Vercel project if they are not already connected.
2. Before pushing these deployment files to the connected branch, disable Render automatic deploys and Vercel automatic Git deployments in their dashboards. This prevents a provider integration from deploying the setup commit outside the CI gate. The Vercel config also disables automatic Git deployments after it is in use.
3. Configure Render as a Docker Web Service using the existing backend Dockerfile (`backend/Dockerfile`). GitHub Actions will trigger API deployment through the Render API with the exact tested commit SHA.
4. In the Vercel project, set the Root Directory to `frontend` and Node.js Version to `22.x`. The included `frontend/vercel.json` routes React Router paths to `index.html`.
5. Set Vercel project environment variable `VITE_API_URL` for the **Production** environment to `https://<your-render-service-host>/api`. This value is public and is read at build time by Vite.
6. Set Render environment variables:
   - `DATABASE_URL`: Neon PostgreSQL URL using the SQLAlchemy psycopg v3 form `postgresql+psycopg://...` and Neon SSL settings.
   - `SECRET_KEY`: stable, high-entropy JWT signing secret.
   - `CORS_ORIGINS`: exact production Vercel origin(s), comma-separated, with no paths. Add a custom frontend domain here if used.
   - `OPENAI_API_KEY`: required for provider-backed AI responses; keep the value only in Render settings.
   - `OPENAI_MODEL`: optional; the application defaults to `gpt-4o-mini`.
   - `ACCESS_TOKEN_MINUTES` and `RATE_LIMIT_PER_MINUTE`: optional application settings with existing defaults.
   - `PORT`: Render supplies this dynamically. The Docker image binds to it and defaults to 10000 outside Compose. The production Docker image refuses to start without a `postgresql+psycopg://` database URL.

Neon connection URLs commonly use the generic `postgresql://` prefix. For this project’s installed psycopg v3 driver, configure the URL with the `postgresql+psycopg://` SQLAlchemy scheme. Keep the supplied SSL query parameters. Configure the same Neon database in Render and in GitHub Actions; do not use the local SQLite file for production.

## GitHub configuration

Create a GitHub Environment named `production`. Add the following **environment secrets**:

| Secret | Purpose |
| --- | --- |
| `NEON_DATABASE_URL` | Production Neon URL used only by the one-off Alembic migration step |
| `RENDER_API_KEY` | Render API key scoped to deploy and read deployment status for the service |
| `VERCEL_TOKEN` | Project-scoped Vercel token |
| `VERCEL_ORG_ID` | Vercel organization or account ID |
| `VERCEL_PROJECT_ID` | Vercel frontend project ID |

Add the GitHub repository variable `RENDER_SERVICE_ID` with the Render API service ID. The workflow also checks the repository variable `PRODUCTION_DEPLOY_ENABLED`; leave it unset or set it to `false` during setup. Do not set it to `true` until you have reviewed the provider settings and explicitly approved the first deployment.

The Vercel CLI reads `VITE_API_URL` from the Vercel Production environment during `vercel pull`. Never put provider credentials, Neon URLs, or API keys in workflow files or commit them to the repository.

## First-deployment checklist

- Confirm `main` is the production branch and the CI workflow is required by GitHub branch protection if merges should be blocked on failed CI.
- Confirm Render and Vercel automatic Git deployments are disabled to prevent duplicate, ungated deploys.
- Confirm the Render service is Git-backed and its repository matches this GitHub repository so the exact commit SHA can be deployed.
- Confirm Neon is the same database in Render settings and `NEON_DATABASE_URL`.
- Confirm the Vercel `VITE_API_URL` and Render `CORS_ORIGINS` agree on the production domains.
- Configure the secrets and service ID, but leave `PRODUCTION_DEPLOY_ENABLED` disabled until the initial deployment is approved.

After approval, set `PRODUCTION_DEPLOY_ENABLED=true`. The next successful CI run from a push to `main` will execute the production workflow. Pull request CI, failed CI, and non-main branches never deploy.

## Troubleshooting

- **Deploy workflow is skipped:** verify that CI succeeded on a `main` push and `PRODUCTION_DEPLOY_ENABLED` is exactly `true` as a repository variable.
- **Missing configuration or PostgreSQL URL error:** check the listed GitHub Environment secrets and ensure `NEON_DATABASE_URL` begins with `postgresql+psycopg://`.
- **Migration fails:** inspect the Alembic output and Neon connection/permissions. Render and Vercel will not be triggered after a migration failure.
- **Render API rejects the deploy:** check `RENDER_API_KEY` permissions, `RENDER_SERVICE_ID`, Render’s Git repository link, and service auto-deploy settings. The workflow fails if Render does not report the requested commit as live.
- **Vercel CLI cannot find the project:** check the project-scoped token, `VERCEL_ORG_ID`, `VERCEL_PROJECT_ID`, and `frontend` Root Directory.
- **Frontend calls localhost or CORS fails:** set Production `VITE_API_URL` in Vercel and update Render `CORS_ORIGINS`, then run another successful main CI/deployment cycle.
- **Deployment fails after the schema migration:** keep migrations backward compatible, inspect provider deployment logs, and use the provider rollback controls as needed. Do not manually rerun migrations concurrently with the production workflow.

## Deployment status

The Render API deploy is polled until it reaches `live`, and the workflow verifies its commit SHA. Vercel CLI waits for its prebuilt production deployment to finish. Provider credentials are not configured by this repository, and this workflow has not been run against production from this workspace.
