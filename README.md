# Vistaro — AI-Powered Business Operating Ecosystem

*One connected business. Specialised intelligence. Coordinated action.*

Vistaro is a working full-stack prototype built for small businesses, startups, creators, and online educators in India. It brings seven connected products (**Orbit, Lens, Dream, Lead Master, Store Manager, Engagement Tracking, Sentinel**) together under strict human approval, PostgreSQL Row-Level Security (RLS), a single LiteLLM gateway, and an append-only audit log.

---

## Quick Start (Recommended: Docker Compose)

Make sure **Docker Desktop** is installed and running, then from the project root:

```bash
# 1. Environment file (already present locally; copy from example if missing)
cp .env.example .env

# 2. Start PostgreSQL (pgvector), Redis, Mailpit, FastAPI backend, Celery worker, and React frontend
docker compose up --build
```

Once running, open:
- **Frontend App:** http://localhost:5173
- **Backend API Docs (Swagger):** http://localhost:8000/docs
- **Mailpit (local email inbox):** http://localhost:8025

### Seed Demo Data ("Asha's Science Classroom")

In a second terminal while Docker is running:

```bash
docker compose exec backend python -m app.services.seed_demo
```

To reset and re-seed from scratch:

```bash
docker compose exec backend python -m app.services.seed_demo --reset
```

### Publish a Demo Storefront

Sign in and open **Store Manager**. Add products or courses (including descriptions), then select **Publish your website** to get a separate link at `/store/<workspace-slug>`. Customers can place demo orders from that page; orders reserve inventory, but no payment is collected. The link is available only wherever this local app is reachable; public internet hosting and payment processing are not included.

### Vistaro Dashboard and Demo AI Credits

After login, the Vistaro Dashboard summarizes activity across Orbit, Lens, Dream, Lead Master, Store Manager, Engagement Tracking, and Sentinel. It also shows recorded AI token usage and the workspace credit ledger. New workspaces receive 25,000 free demo tokens. AI text-generation and embedding calls deduct their measured/estimated tokens; AI calls are blocked when the balance reaches zero. Workspace owners can add or upgrade demo packages from the dashboard. Package prices are illustrative only: no money is collected and no payment provider is connected.

---

## Local Development Without Docker (Windows PowerShell)

You will need a running **PostgreSQL 16 (with `pgvector`)** and **Redis** instance matching `.env`.

### 1. Start the Backend (`FastAPI`)
```powershell
cd backend
.venv\Scripts\activate
alembic upgrade head
python -m app.services.seed_demo
uvicorn app.main:app --reload --port 8000
```

### 2. Start the Celery Worker (optional for background jobs)
```powershell
cd backend
.venv\Scripts\activate
celery -A app.workers.celery_app worker --loglevel=info
```

### 3. Start the Frontend (`React` + `Vite`)
```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 in your browser.

---

## Demo Logins

All demo accounts share password **`VistaroDemo123!`**:

| Role | Email | Workspace | Access |
|---|---|---|---|
| **Owner** | `asha@vistaro.demo` | Asha's Science Classroom | Full access, policies, kill switch, members |
| **Editor** | `neha@vistaro.demo` | Asha's Science Classroom | Create goals/content, manage leads & store |
| **Approver** | `vikram@vistaro.demo` | Asha's Science Classroom | Review, approve, or reject Sentinel items |
| **Viewer** | `meera@vistaro.demo` | Asha's Science Classroom | Read-only access |
| **Isolated Owner** | `rohan@vistaro.demo` | Rohan's Bakery Studio | Separate workspace proving RLS isolation |

---

## Running Tests

### Backend (`pytest`)
```powershell
cd backend
# Unit tests (no database required):
.venv\Scripts\pytest -v -k "not test_auth_lifecycle and not test_rbac_and_workspace_isolation and not test_rls_and_append_only"

# Full suite (requires PostgreSQL running with migrations applied):
.venv\Scripts\pytest -v
```

### Frontend (`Vitest` & Production Build)
```powershell
cd frontend
npm test -- --run
npm run build
```

---

## Key Environment Variables (`.env.example`)

| Variable | Default | Purpose |
|---|---|---|
| `DEMO_MODE` | `true` | Runs the entire app with zero external API keys using deterministic mocks |
| `DATABASE_URL` | `postgresql+psycopg://vistaro_app:...` | Runtime DB URL (non-superuser, RLS enforced) |
| `DATABASE_ADMIN_URL` | `postgresql+psycopg://vistaro_admin:...` | Migration & seed DB URL |
| `REDIS_URL` | `redis://localhost:6379/0` | Celery broker and result backend |
| `LLM_PROVIDER` / `LLM_MODEL` / `LLM_API_KEY` | `openai` / `gpt-4o-mini` / empty | LiteLLM gateway configuration when `DEMO_MODE=false` |
| `SMTP_HOST` / `SMTP_PORT` | `localhost` / `1025` | SMTP server (Mailpit locally) |

---

## More Documentation

- Architecture diagram, Real vs. Simulated matrix, and 5-minute demo script: [docs/architecture_and_demo.md](docs/architecture_and_demo.md)
- Non-negotiable engineering rules: [AGENTS.md](AGENTS.md)
