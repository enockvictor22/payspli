# PaySplit Deployment Guide

## Deployment architecture

- Frontend: Vercel (React + Vite)
- Backend: Render (FastAPI)
- Database: Managed PostgreSQL (Supabase or Neon)
- Scheduler: External cron service calling the protected backend endpoint

The frontend and backend are deployed separately from this monorepo.

## 1. Database setup

1. Create a PostgreSQL database with your chosen managed database provider.
2. Obtain its connection string.
3. Use the SQLAlchemy psycopg format:
   `postgresql+psycopg://...`
4. Keep the database credentials private.
5. Confirm the provider's SSL connection requirements.

## 2. Backend deployment on Render

Create a new Web Service and connect the GitHub repository.

Configure:

| Setting | Value |
|---|---|
| Root Directory | `backend` |
| Runtime | Python |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT` |

Configure these environment variables in Render:

| Variable | Purpose |
|---|---|
| `ENVIRONMENT` | `production` |
| `DATABASE_URL` | Managed PostgreSQL connection string |
| `JWT_SECRET_KEY` | Fresh, high-entropy random secret |
| `PAYOUT_ENCRYPTION_KEY` | Fresh Fernet key |
| `CORS_ORIGINS` | Exact deployed frontend origin |
| `FRONTEND_BASE_URL` | Exact deployed frontend origin |
| `ENABLE_SCHEDULER` | `false` |
| `SCHEDULER_TICK_SECRET` | Fresh random scheduler secret |

Add provider and email environment variables only when the corresponding integration has been configured and tested. Refer to `.env.example` for their names.

### Database migrations

Before sending traffic to the backend, apply migrations against the hosted database.

From the backend directory, run:

`alembic upgrade head`

Do not run this against a database that contains an incompatible schema. Confirm the migration state first.

## 3. Frontend deployment on Vercel

1. Import the same GitHub repository as a new Vercel project.
2. Set Root Directory to `frontend`.
3. Set the framework preset to Vite.
4. Set Build Command to `npm run build`.
5. Set Output Directory to `dist`.

Add this environment variable:

| Variable | Value |
|---|---|
| `VITE_API_BASE_URL` | Leave unset or empty for same-origin API requests |

Never put database credentials, JWT secrets, payment keys, or other private credentials in frontend environment variables beginning with `VITE_`.

Configure `frontend/vercel.json` with rewrites for `/api/(.*)` and `/health` to the actual Render backend URL. Place these proxy rewrites before the SPA fallback to `/index.html`. Keep `VITE_API_BASE_URL` unset or empty so browser requests remain same-origin and authentication cookies can work. Add the real Render hostname after creating the backend service, then test API requests and authentication after deployment.

## 4. CORS and authentication

After Vercel provides the frontend URL:

1. Set `CORS_ORIGINS` in Render to that exact origin.
2. Set `FRONTEND_BASE_URL` to the same origin.
3. Redeploy the backend after changing environment variables.
4. Test registration, login, refresh, logout, and authenticated API requests from the deployed frontend.

Verify cookie attributes and cross-origin credential behaviour before considering authentication production-ready.

## 5. Scheduler

Keep `ENABLE_SCHEDULER=false` on Render when using an external cron service.

The protected scheduler endpoint is:

`POST /api/v1/internal/scheduler/tick`

The cron request must include:

`X-Scheduler-Secret: YOUR_SCHEDULER_TICK_SECRET`

Store the same secret in Render as `SCHEDULER_TICK_SECRET`. Never expose it in frontend code.

The cron service must send a POST request to the endpoint, not merely ping `/health`.

## 6. Deployment verification

Backend checks:

- `/health` returns a healthy response.
- `/docs` loads the FastAPI API documentation.
- Database connectivity works.
- Migrations are applied.
- CORS permits the deployed frontend origin.

Frontend checks:

- The application loads.
- Client-side routes survive page refresh.
- API requests reach the deployed backend.
- Authentication and refresh behaviour work.

Provider checks:

- Confirm sandbox account access.
- Verify actual provider requests and webhook signatures.
- Test failure, retry, and duplicate-event handling.
- Do not describe an adapter or mocked test as a verified external integration.

## 7. Security

- Use fresh secrets for deployed environments.
- Never commit `.env` files or provider credentials.
- Keep provider secrets on the backend.
- Use HTTPS.
- Restrict CORS to trusted frontend origins.
- Rotate any credentials previously exposed.
- Do not process real-money transactions in this assessment project.
