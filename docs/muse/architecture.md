# Vistaro Muse — Architecture

> Reflects Phase 1 (Foundations) implementation on the existing Vistaro stack.

## Stack

- **Frontend:** React 18, Vite 5, TypeScript, Tailwind CSS, React Router v6, TanStack Query v5, Vitest
- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic
- **Database:** PostgreSQL 16 + `pgvector` with `FORCE ROW LEVEL SECURITY` under non-superuser `vistaro_app`
- **Async & Scheduling:** Celery 5 + Redis 7 + Celery Beat (`beat` service in `docker-compose.yml`)
- **AI Gateway:** Single LiteLLM gateway (`backend/app/gateway/llm.py`) with configurable fallback chain, timeouts/retries, Pydantic structured output validation, and monthly USD budget enforcement
- **Governance:** Sentinel gateway (`backend/app/gateway/tools.py`) + append-only `audit_events`, `credit_transactions`, and `muse_points_ledger`

## Data Boundaries & Tenancy

Every tenant table carries `workspace_id` and enforces strict PostgreSQL RLS using `current_setting('app.current_workspace_id', true)::uuid`.
- `get_workspace_context` validates `X-Workspace-Id` is a canonical UUID before binding RLS.
- Background Celery tasks always execute inside `workspace_session(workspace_id)`.
- OAuth tokens in `social_connections` are encrypted with AES-256-GCM (`backend/app/core/encryption.py`) with `workspace_id` bound as Additional Authenticated Data (AAD), preventing cross-tenant ciphertext replay.

## Muse <-> Vistaro Ecosystem Boundary

- **Sentinel:** Every publish, message, WordPress publish, YouTube upload, social reply, and Points spend routes through `SentinelGatewayAdapter` (`policy check -> approval queue -> execute -> append-only audit log`). Decisions in Sentinel sync linked `ContentItem.status` automatically.
- **Orbit Tools (v1, OpenAPI-documented, idempotent):**
  - `POST /api/muse/v1/tools/create_draft`
  - `POST /api/muse/v1/tools/generate_campaign`
  - `POST /api/muse/v1/tools/request_approval`
  - `POST /api/muse/v1/tools/schedule_post`
  - `POST /api/muse/v1/tools/publish_post`
  - `GET /api/muse/v1/tools/get_content_status`
  - `GET /api/muse/v1/tools/get_performance_summary`
- **Transactional Outbox (`domain_events`):** Emits `content.drafted`, `content.approved`, `content.published`, `content.failed` (flushed idempotently by `dispatch_domain_events_tick`).
- **Repository Interfaces:** `backend/app/repositories/muse_repository.py` decouples Muse endpoints/services from SQLAlchemy queries.

## Legacy Compatibility Aliases

- API aliases (hidden from OpenAPI): `/api/dream/*` → `/api/muse/*`, `/api/lens/*` → `/api/clarity/*`, `/api/engagement/*` → `/api/pulse/*`
- Frontend redirects: `/app/dream` → `/app/muse`, `/app/lens` → `/app/clarity`, `/app/engagement` → `/app/pulse`
