# Vistaro Muse — Phase 0 Audit & Production Implementation Plan

> **Status:** Awaiting approval before Phase 1 begins. No feature code has been modified.
> **Sources of truth:**
> - [docs/dream-feature-guide.md](../dream-feature-guide.md) (what to bring into Muse)
> - [docs/vistaro-product-spec.md](../vistaro-product-spec.md) (where Muse sits in Vistaro)
> - [AGENTS.md](../../AGENTS.md) (non-negotiable repo rules)

---

## Executive Summary & Key Conflicts Found

Before starting Phase 1, three major findings require your acknowledgement:

1. **Stack mismatch with the Dream guide (Ground Rule 2 applies):**
   The Dream guide describes **Next.js (App Router), MongoDB, Auth.js, and Vercel Cron**. This repository (`Vistaro_Demo`) actually uses **React 18 + Vite + TypeScript + Tailwind CSS** on the frontend and **FastAPI + PostgreSQL 16 (`pgvector`, `FORCE RLS`) + Alembic + Celery/Redis + LiteLLM** on the backend.
   - **Recommendation:** Keep Vistaro's existing stack (matches Vistaro's target architecture in the prompt). Do **not** introduce Next.js, MongoDB, or Auth.js. Put new Muse data access behind repository interfaces (`backend/app/repositories/`) for clean modularity.
2. **Uncommitted rebrand changes are already in the working tree:**
   `main` currently has uncommitted edits/deletes/untracked files renaming `dream` → `muse`, `lens` → `clarity`, `engagement` → `pulse`, plus migration `0008_rebrand_products.py` and the two spec docs.
   - **Recommendation:** Commit this existing rebrand baseline cleanly (or confirm you want me to include it in the Phase 1 setup PR) before creating per-phase branches.
3. **Critical pre-existing defects discovered in code audit:**
   - `litellm` is imported in `backend/app/gateway/llm.py` (lines 104, 166) but is **missing from `backend/requirements.txt`** (`DEMO_MODE=false` will crash with `ModuleNotFoundError`).
   - `backend/app/agents/muse_agent.py` calls `llm_gateway.generate(...)` **but discards `llm_resp.content` from `body`**, returning hardcoded EN/HI/Hinglish templates instead.
   - `backend/app/integrations/visibility.py` always returns simulated data (`_ = settings.DEMO_MODE`) even if API keys are provided.
   - `backend/app/api/workspaces.py` (`invite_member`) assigns a hardcoded default password (`VistaroDemo123!`) for new users via `InviteMemberRequest.temporary_password`.
   - `credit_transactions` (in `0006_workspace_credits.py`) has RLS but **no append-only trigger** (`UPDATE`/`DELETE` are still granted to `vistaro_app`), unlike `audit_events`.
   - `backend/app/api/sentinel.py` does **not** sync `ContentItem.status` from `in_review` → `approved` when an approval is decided, so Muse continues showing `in_review` until Publish is clicked.
   - `backend/app/api/deps.py` passes raw `X-Workspace-Id` into PostgreSQL `::uuid` RLS cast without UUID validation (invalid headers cause 500 instead of 400/403).
   - Product naming mismatch: `docs/vistaro-product-spec.md` uses **Convert** and **Market**, while the repo uses **Lead Master** and **Store Manager**. Left untouched per Ground Rule 7 (no unrelated refactors).

---

## 1. Repo Map & Stack Inventory

### Actual Stack & Versions

| Layer | Technology & Version (from repo) | Evidence |
|---|---|---|
| **Frontend framework** | React `^18.3.1`, Vite `^5.4.10`, TypeScript `^5.6.3` | [frontend/package.json](../../frontend/package.json) |
| **Routing & data** | `react-router-dom` `^6.28.0`, `@tanstack/react-query` `^5.60.0` | [frontend/package.json](../../frontend/package.json) |
| **UI & charts** | Tailwind CSS `^3.4.14`, `lucide-react` `^0.454.0`, `recharts` `^2.13.3` | [frontend/package.json](../../frontend/package.json) |
| **Frontend tests** | Vitest `^2.1.4`, Testing Library React `^16.0.1`, jsdom `^25.0.1` | [frontend/vite.config.ts](../../frontend/vite.config.ts) |
| **Backend framework** | Python `3.12`, FastAPI `>=0.115.0`, Uvicorn `>=0.32.0`, Pydantic `>=2.9.0` | [backend/Dockerfile](../../backend/Dockerfile), [backend/requirements.txt](../../backend/requirements.txt) |
| **Database & ORM** | PostgreSQL 16 (`pgvector/pgvector:pg16`), SQLAlchemy `>=2.0.35`, `psycopg[binary]` `>=3.2.3`, Alembic `>=1.14.0`, `pgvector` `>=0.3.6` | [docker-compose.yml](../../docker-compose.yml), [backend/requirements.txt](../../backend/requirements.txt) |
| **Auth & security** | `pyjwt` `>=2.9.0` (HS256), `bcrypt` `>=4.2.0`, `slowapi` `>=0.1.9` | [backend/app/core/security.py](../../backend/app/core/security.py), [backend/app/api/auth.py](../../backend/app/api/auth.py) |
| **Queue / worker** | Celery `>=5.4.0`, Redis `7-alpine` (`redis` `>=5.2.0`), timezone `Asia/Kolkata` | [backend/app/workers/celery_app.py](../../backend/app/workers/celery_app.py), [docker-compose.yml](../../docker-compose.yml) |
| **HTTP client & tests** | `httpx` `>=0.27.2`, `pytest` `>=8.3.3`, `pytest-asyncio` `>=0.24.0` | [backend/requirements.txt](../../backend/requirements.txt) |
| **Email** | Python `smtplib` + Mailpit (`axllent/mailpit:latest`) locally | [backend/app/integrations/adapters.py](../../backend/app/integrations/adapters.py), [docker-compose.yml](../../docker-compose.yml) |
| **CI** | GitHub Actions: Postgres 16 + Redis 7 services, `alembic upgrade head`, `pytest -v`, `npm ci && npm run build && npm test -- --run` | [.github/workflows/ci.yml](../../.github/workflows/ci.yml) |
| **Package managers** | `pip` (`requirements.txt`), `npm` (`package-lock.json`) | Root & subdirs |

### Directory Map

```text
Vistaro_Demo/
├── .github/workflows/ci.yml        # Backend pytest + Frontend build/vitest CI
├── docker-compose.yml              # postgres (5433), redis (6380), mailpit, backend, worker, frontend
├── AGENTS.md                       # 8 non-negotiable rules
├── docs/
│   ├── architecture_and_demo.md    # Current Vistaro architecture & demo script
│   ├── dream-feature-guide.md      # Source of truth for Dream → Muse features
│   ├── vistaro-product-spec.md     # Source of truth for ecosystem boundaries
│   └── muse/                       # Phase 0+ Muse docs (this folder)
├── backend/
│   ├── alembic/versions/0001..0008 # Migrations (0008 rebrands dream→muse, lens→clarity, engagement→pulse)
│   ├── scripts/init_db.sql         # pgvector/pgcrypto + non-superuser vistaro_app role
│   ├── app/
│   │   ├── main.py                 # FastAPI app, CORS, /health, /api/products, routers
│   │   ├── core/                   # config.py, database.py (RLS), security.py (JWT/RBAC), credits.py, products.py
│   │   ├── gateway/                # llm.py (single LLM gateway), tools.py (Sentinel policy/approval/audit)
│   │   ├── models/                 # foundation.py, core_engine.py, p1.py
│   │   ├── schemas/                # foundation.py, core_engine.py
│   │   ├── agents/                 # muse_agent.py, clarity_agent.py, lead_agent.py, p1_agents.py
│   │   ├── orchestrator/           # planner.py (Orbit goal planner)
│   │   ├── integrations/           # adapters.py (SMTP, sim WA, sim social), visibility.py (sim GEO)
│   │   ├── services/               # memory.py, campaign_report.py, seed_demo.py
│   │   ├── workers/                # celery_app.py, tasks.py (heartbeat stub only)
│   │   └── api/                    # auth, billing, clarity, dashboard, deps, leads, memory, muse, ops, orbit, pilot, pulse, sentinel, store, workspaces
│   └── tests/                      # 7 test files (unit + DB/RLS integration)
└── frontend/src/
    ├── App.tsx                     # Routes + redirects (/app/dream→/app/muse, /app/lens→/app/clarity, /app/engagement→/app/pulse)
    ├── config/products.ts          # Product definitions & accent colors
    ├── components/                 # Layout.tsx, Badge.tsx
    ├── lib/                        # api.ts (localStorage JWT + refresh), auth.tsx, theme.tsx
    └── features/                   # auth, clarity, dashboard, landing, leads, memory, muse, onboarding, orbit, pilot, pulse, sentinel, settings, store
```

### How Core Concerns Work Today

- **Auth:** Email + password signup/login (`bcrypt`), HS256 JWT access (30m) and refresh (7d) tokens with `jti` revocation in `revoked_tokens`. Tokens are stored in `localStorage` on the frontend (`frontend/src/lib/api.ts`). **No Google OAuth**, **no HttpOnly cookies**, **no password reset or email-verified invites**.
- **Database & tenancy:** PostgreSQL 16 + `pgvector`. Every tenant table has `workspace_id`, `ENABLE ROW LEVEL SECURITY`, and `FORCE ROW LEVEL SECURITY` using `current_setting('app.current_workspace_id', true)::uuid`. App runs as non-superuser `vistaro_app` (`NOBYPASSRLS`). Migrations/seeds run via `DATABASE_ADMIN_URL`.
- **Audit & Sentinel:** `audit_events` has a real PostgreSQL trigger (`trg_audit_events_append_only`) blocking `UPDATE` and `DELETE`. `execute_through_gateway()` enforces kill switch, idempotency key, `content_hash` tamper check, and `ALWAYS_REQUIRE_APPROVAL_TOOLS` (`publish_content`, `send_email`, `send_whatsapp`, `send_support_reply`, `send_payment_reminder`, `launch_experiment`).
- **Jobs & cron:** Celery + Redis exist, with **no Celery Beat service**, **no scheduled tasks**, and only a single stub task (`record_background_heartbeat`).
- **Storage:** None configured. No S3/Spaces/object storage adapter or media upload endpoint exists.
- **Email:** Real SMTP via `smtplib` (Mailpit locally; falls back to `simulated_sent` in `DEMO_MODE` when Mailpit is unreachable).
- **AI calls:** Single gateway (`backend/app/gateway/llm.py`) logs to `usage_records` and deducts tokens from `workspaces.token_balance` + `credit_transactions`. In `DEMO_MODE=true` (or empty `LLM_API_KEY`) it returns deterministic mocks. `litellm` is not installed in `requirements.txt`.
- **Rename status:** Code and routes are mostly renamed to Muse (`muse_agent.py`, `api/muse.py`, `MusePage.tsx`, migration `0008_rebrand_products.py`). Legacy aliases remain for compatibility:
  - API aliases (hidden from OpenAPI): `/api/dream/*` → `/api/muse/*`, `/api/lens/*` → `/api/clarity/*`, `/api/engagement/*` → `/api/pulse/*`
  - Response compat field: `dream_idea` alongside `muse_idea` in `backend/app/api/ops.py`
  - Frontend redirects: `/app/dream` → `/app/muse`, `/app/lens` → `/app/clarity`, `/app/engagement` → `/app/pulse`

---

## 2. Feature Gap Matrix (Dream Guide Sections 1–11)

Status definitions: **Exists and works** | **Partial** | **Missing** | **Exists but unverified**

| Guide § | Feature | Status | Current Evidence | Gap to Production Muse |
|---|---|---|---|---|
| **1** | **Website-URL Onboarding** (fetch URL, extract text/metadata, structured LLM output: profile, voice, inferred competitors, 30-day strategy, basic SEO snapshot, review/edit step) | **Partial** | Manual form only in `frontend/src/features/onboarding/OnboardingPage.tsx` & `POST /api/workspaces/current/onboarding` (`backend/app/api/workspaces.py`) | Add SSRF-safe fetcher + optional bounded crawl, structured LLM extraction, review/edit UI, inferred-competitor labeling, `BrandContextProvider` interface consuming Clarity |
| **1** | **CMO Plan page** (pipeline, pending approvals, ranked next-best actions) | **Missing** | Basic cross-product dashboard at `VistaroDashboardPage.tsx` and Orbit goals at `OrbitDashboardPage.tsx` | Build Muse CMO Plan view with rule-based ranked recommendations (explicitly labeled as recommendations, not self-learning) |
| **1** | **AI CMO Chat** (strategy & content suggestions) | **Missing** | None in Muse (only Store FAQ support chat exists) | Add workspace-scoped AI CMO chat routed via `llm_gateway` with brand/pipeline context |
| **2** | **Brands & Sub-brands** (per-language voice profiles, preferred/forbidden phrases, guidelines, sample posts, assets, colours, handles, custom fields) | **Partial** | `BrandProfile` in `backend/app/models/core_engine.py` (single profile per workspace, versioned, `voice`, `words_to_use`, `words_to_avoid`, `colors`, `fonts`, `logo_url`). Managed in Clarity (`api/clarity.py`). | Add sub-brands/product lines, per-language voice profiles, sample posts, social handles, custom fields, version pinning on approved content, and **post-generation forbidden-phrase validator** |
| **3** | **Generate a Post** (idea/link/text; LinkedIn, X, Instagram, Reel/Short, Carousel, Newsletter; single, batch, content pack) | **Partial** | `backend/app/api/muse.py` (`/muse/generate`), `backend/app/agents/muse_agent.py`, `MusePage.tsx`. Supports `post`, `caption`, `video_script`, `lesson_script`, `email`, `campaign_plan`; platforms `instagram`, `youtube`, `email`, `whatsapp`; languages `en`/`hi`/`hinglish`. | **Fix discarded LLM response in `muse_agent.py`**, add URL/text grounding, LinkedIn/X/Carousel/Newsletter/Reel targets, batch & multi-channel content pack flows, forbidden-phrase validator |
| **3** | **Campaigns** (topic + voice + count, optional grounding URLs/text, group & schedule from detail page) | **Partial** | `Campaign` model exists (`core_engine.py`) and Orbit creates 1 campaign + 1 post (`api/orbit.py`) | Build Muse Campaign CRUD, multi-post grounded generation (no fabricated facts), campaign detail page, cadence scheduling to Calendar |
| **3** | **Autopilot** (voice, channel, theme, daily count, durable scheduler, enable/disable/remove/run-now, drafts → In Review only) | **Missing** | None in Muse (Orbit has manual goal execution only) | Add `autopilot_configs`, Celery Beat + distributed lock + idempotency per day, daily plan caps, run-now endpoint, strict In Review output (never auto-publish) |
| **3** | **CMO Recommendations** (rule-based next-best actions) | **Missing** | None | Build deterministic rule engine over real drafts, approvals, schedules, published metrics, onboarding state |
| **4** | **Clone a Post** (URL/text → preserve structure/hook/rhythm, original rewrite + similarity check) | **Missing** | None | Add SSRF-safe reference fetch, structure extraction, original draft generation, n-gram/cosine similarity guard |
| **4** | **Images & Stock Assets** (Pexels, Pixabay, Openverse keyless fallback, fal.ai Flux/Seedream/Nano Banana, license/attribution) | **Missing** | None | Add stock search adapter (Pexels/Pixabay/Openverse), fal.ai image adapter with Points hold/commit/refund, license & attribution storage, object storage |
| **5A** | **Attention Wizard** (topic/link → Script → Audio → Scene → Reel → Distribution, gated at every stage) | **Missing** | None | Define versioned GPU Render Engine API contract + mock engine for dev/CI; build 5-stage resumable/idempotent workflow with approval gates |
| **5B** | **AI Video (fal.ai Wan/Kling)** (prompt → clip, async webhook + polling fallback, Points) | **Missing** | None | Build fal.ai video adapter, signed webhook handler + polling task, Points hold/commit/refund |
| **5C** | **Clone a Reel** (blueprint from Clarity/Lens → rewrite narration in brand voice → render flow) | **Missing** | None | Add `VideoBlueprintProvider` interface (consuming Clarity/Lens blueprint format/beats only; never copying footage/scripts) |
| **6** | **Train Your AI Voice** (audio memo → Whisper transcript → LinkedIn/X drafts + content pillars; honest labeling) | **Missing** | None | Add upload/record UI, Whisper transcription via gateway/adapter, idea→drafts + pillars; never call it "custom voice model training" |
| **6** | **SEO Engine** ("alternatives" & "cost guide" long-form articles, FAQ JSON-LD, internal-link metadata) | **Missing** | None | Build article generator with JSON-LD validation and internal-link metadata |
| **6** | **Writer Agent + WordPress REST** (blog drafts, optional WP draft/publish) | **Missing** | None | Build blog editor/generator + optional WordPress REST adapter behind Sentinel approval |
| **6** | **Hacker News Agent** (Show HN / Ask HN drafts; never auto-submit) | **Missing** | None | Build draft-only generator with copy/export UI |
| **6** | **Reddit Agent** (thread discovery, ranking, helpful reply drafts; manual posting; affiliation disclosure) | **Missing** | None | Build Reddit API search adapter + scorer + reply drafter; mark **Partial** until verified with real credentials |
| **6** | **YouTube Agent** (link rendered video URL, track views/likes/comments; upload off/read-only by default) | **Missing** | None | Build YouTube Data API v3 read-only stats adapter; keep OAuth upload code disabled behind flag |
| **6** | **Influencer Agent** (roadmap only) | **Missing** | None | Render honest "Coming soon" roadmap card only (per prompt Section 4.6) |
| **7** | **Social Connections & OAuth** (LinkedIn personal + org pages, X, Meta FB/IG; AES-GCM encryption, key rotation, refresh, expiry/reconnect) | **Missing** | Generic `Integration` table exists (`models/foundation.py`) with unencrypted `config` JSON | Add `social_connections` table, AES-GCM envelope encryption + key ID for rotation, OAuth state/CSRF, LinkedIn (member + org URN), X, Meta adapters |
| **7** | **Approval & Content Lifecycle** (`Draft → In Review → Approved → Scheduled → Posted`, `Failed`, `Cancelled`, full history) | **Partial** | `ContentItem` (`draft`/`in_review`/`approved`/`scheduled`/`published`/`failed`) + `history` + Sentinel `Approval` hash invalidation on edit. **Bug:** Sentinel approval decision does not update `ContentItem.status`. | Fix status sync, add `cancelled`, full transition history table, failure reason + retry button |
| **7** | **Unified Publishing Dispatcher & Durable Scheduler** (single dispatcher for all scheduled posts, retries, backoff, DLQ, idempotency) | **Partial** | `SimulatedSocialPublisher` called synchronously on `/muse/items/{id}/publish` (`api/muse.py`); `CalendarEntry` not auto-dispatched | Build unified dispatcher task in Celery + Beat, exponential backoff, DLQ table, idempotency keys, real LinkedIn/X/Meta adapters |
| **8** | **Content Calendar** (month view, workspace timezone default IST, campaign scheduling) | **Missing (UI) / Partial (DB)** | `CalendarEntry` table exists (`core_engine.py`), no API or UI | Add workspace `timezone` (default `Asia/Kolkata`), calendar API, interactive month view UI |
| **8** | **Content Board** (reference videos, published items, categories, notes, comments) | **Missing** | Simple 2-column card grid in `MusePage.tsx` | Build collaborative board with categories, notes, comments, reference links, metric source labels |
| **8** | **Analytics** (funnel, channels, posting time, campaign, manual/autopilot split, generations, renders, formats, GEO trend, **metric source tracking**) | **Partial** | Basic `SocialMetric` table + Pulse charts (`api/pulse.py`, `PulsePage.tsx`) — simulated only, no source field | Add `metric_source` (`api` vs `manual` vs `simulated`), Muse analytics endpoints/UI, read-only GEO trend link to Clarity |
| **8** | **Activity** (queued/running/done/failed jobs, recent errors) | **Missing** | `AgentRun` table exists, no Muse Activity UI | Build Muse job tracking table + Activity page wired to Celery jobs |
| **8** | **Shared Library & PDF Templates** (B-roll/music search & preview, attachable PDF templates) | **Missing** | None | Add media library search/preview (backed by stock adapters) and attachable PDF templates |
| **9** | **Integration with Clarity / Pulse / Orbit** (consume Clarity context, link GEO/competitors out, expose typed Orbit tools & events) | **Partial** | Clarity gap → Muse draft works (`api/clarity.py` `/visibility/fix-gap`); Orbit launches 1 campaign draft (`api/orbit.py`); `competitor_snapshots.muse_idea` exists | Add `BrandContextProvider`, OpenAPI-documented versioned Muse agent tools with idempotency keys, internal event bus/outbox (`content.drafted`, `content.approved`, `content.published`, `content.failed`, `video.render_completed`) |
| **10** | **Public `/llms` Generator** (no signup, URL → `llms.txt` & `llms-full.txt`, optional LLM summary, rate limit, cache, SSRF-safe) | **Missing** | None | Build public endpoint + `/llms` page with SSRF guard, Redis cache, SlowAPI rate limit |
| **10** | **Google Sign-in, Profile, Team, Invites, Referrals** | **Partial** | Email/password JWT auth, workspace creation, team list/role update, password-based member add (`api/workspaces.py`) | Add Google OAuth, email invite tokens (remove default password), profile & settings (engine status + wallet link), referrals |
| **10** | **Points Wallet & Billing** (append-only ledger, atomic debits/credits, hold/commit/refund, plans Free/Starter/Growth/Scale, plan limits, Razorpay/Stripe behind flag) | **Partial** | `credit_transactions` + `workspaces.token_balance` + demo packages (`api/billing.py`, `core/credits.py`), **no append-only trigger, no hold/commit/refund, no plan limits, no payment gateway** | Add append-only trigger, unify or add Muse Points ledger with hold/commit/refund, enforce plan caps, Razorpay/Stripe behind feature flag (disabled until sign-off) |
| **11** | **AI Provider Layer** (fallback chain Claude Sonnet → GPT-4o → Gemini Flash; Whisper; fal.ai; PageSpeed; social/search; budgets, timeouts, retries, structured output) | **Partial** | Single gateway `backend/app/gateway/llm.py` logs tokens/cost. **Missing `litellm` in `requirements.txt`**, single provider only, no fallback chain, no timeouts/retries/budgets/structured validation | Install `litellm`, add configurable fallback chain, Pydantic structured output helper, timeouts/retries, per-workspace spend budgets & feature metering |

---

## 3. Dependency & Environment Inventory

### Current `.env` Status (values never printed)

- **Already set locally:** `DEMO_MODE`, `APP_ENV`, `SECRET_KEY`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `REFRESH_TOKEN_EXPIRE_DAYS`, `FRONTEND_URL`, `BACKEND_URL`, `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_ADMIN_USER`, `POSTGRES_ADMIN_PASSWORD`, `POSTGRES_APP_USER`, `POSTGRES_APP_PASSWORD`, `DATABASE_URL`, `DATABASE_ADMIN_URL`, `REDIS_URL`, `LLM_PROVIDER`, `LLM_MODEL`, `EMBEDDING_MODEL`, `EMBEDDING_DIMENSIONS`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, `SMTP_USE_TLS`.
- **Present in `.env` but EMPTY:** `LLM_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`, `PERPLEXITY_API_KEY`, `SMTP_USER`, `SMTP_PASSWORD`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST`, `OTEL_EXPORTER_OTLP_ENDPOINT`.

### Required External Credentials & New Env Vars

All new keys should be prefixed/documented cleanly in `.env.example` (no `DREAM_*` prefixes; accept legacy fallback only where needed for migration).

| Service / Feature | Env Var(s) Needed | Required For | Phase | Status |
|---|---|---|---|---|
| **Token Encryption (AES-GCM)** | `MUSE_TOKEN_ENCRYPTION_KEY`, `MUSE_TOKEN_ENCRYPTION_KEY_ID`, `MUSE_TOKEN_ENCRYPTION_OLD_KEYS` | Encrypting OAuth tokens at rest + rotation | 1 | **Missing (generate internally)** |
| **LLM Fallback Chain** | `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`, `MUSE_LLM_PRIMARY_MODEL`, `MUSE_LLM_FALLBACK_MODELS` | Real onboarding, content, campaigns, SEO, CMO chat | 1–2 | **You must supply** (at least 1 key) |
| **Google OAuth (Sign-in)** | `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`, `GOOGLE_OAUTH_REDIRECT_URI` | Google sign-in | 1/2 | **You must supply** |
| **LinkedIn OAuth** | `LINKEDIN_CLIENT_ID`, `LINKEDIN_CLIENT_SECRET`, `LINKEDIN_REDIRECT_URI`, `LINKEDIN_ENABLE_ORG_POSTING` | Real LinkedIn member & company page publishing | 2 | **You must supply + app review** |
| **X (Twitter) OAuth 2.0** | `X_CLIENT_ID`, `X_CLIENT_SECRET`, `X_REDIRECT_URI` | Real X publishing | 2 | **You must supply + paid/write tier** |
| **Stock Images** | `PEXELS_API_KEY`, `PIXABAY_API_KEY` (Openverse needs no key) | Stock image search & attribution | 2 | **Optional (you supply for Pexels/Pixabay)** |
| **fal.ai (Images & Video)** | `FAL_API_KEY`, `FAL_WEBHOOK_SECRET` | AI image gen (Phase 2) + AI video Wan/Kling (Phase 3) | 2–3 | **You must supply** |
| **Object Storage (S3/R2/Spaces)** | `STORAGE_ENDPOINT_URL`, `STORAGE_BUCKET`, `STORAGE_ACCESS_KEY`, `STORAGE_SECRET_KEY`, `STORAGE_PUBLIC_BASE_URL` | Storing generated images, voice memos, rendered reels, PDF templates | 2–3 | **You must supply** |
| **GPU Video Render Engine** | `MUSE_VIDEO_ENGINE_URL`, `MUSE_VIDEO_ENGINE_API_KEY`, `MUSE_VIDEO_ENGINE_WEBHOOK_SECRET` | Attention Wizard audio (Chatterbox TTS) + Remotion/visual render | 3 | **You must supply (mock used in dev/CI)** |
| **OpenAI Whisper** | `OPENAI_API_KEY` | Founder voice memo transcription | 4 | **You must supply** |
| **WordPress REST (per-workspace)** | Workspace-encrypted connection (site URL + app password) | Optional Writer Agent draft/publish | 4 | Customer-supplied |
| **Reddit API** | `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET`, `REDDIT_USER_AGENT` | Reddit thread search/ranking | 4 | **You must supply + API terms review** |
| **YouTube Data API v3** | `YOUTUBE_API_KEY` (`YOUTUBE_ENABLE_UPLOAD=false` default) | Video stats tracking (read-only) | 4 | **You must supply** |
| **PageSpeed Insights** | `PAGESPEED_API_KEY` | Optional onboarding SEO/perf checks | 4 | Optional |
| **Meta (Facebook & Instagram)** | `META_APP_ID`, `META_APP_SECRET`, `META_REDIRECT_URI` | FB Page & IG Business publishing | 5 | **You must supply + Meta App Review** |
| **Payments (Feature-flagged)** | `PAYMENTS_ENABLED=false`, `PAYMENT_PROVIDER`, `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`, `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` | Paid Points packs & plans | 5 | **You must supply (keep flag `false` until sign-off)** |
| **Observability** | `SENTRY_DSN`, `LANGFUSE_*`, `OTEL_EXPORTER_OTLP_ENDPOINT` | Error tracking & LLM tracing | 6 | Optional / recommended for prod |
| **Production SMTP / Email** | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_USE_TLS` | Team invites, failure alerts, password resets | 1–6 | **You must supply for prod** |

### New Python / JS Packages Needed (in Phases 1–5)

- **Backend:** `litellm` (missing today!), `cryptography` (AES-GCM), `beautifulsoup4` + `lxml` (HTML/metadata extraction), `jsonschema` (structured output checks if beyond Pydantic), `boto3` (S3-compatible storage), `stripe` / `razorpay` (Phase 5, optional/lazy), `sentry-sdk` (Phase 6).
- **Frontend:** Calendar/date helpers (`date-fns` or lightweight native `Intl.DateTimeFormat` with `Asia/Kolkata` timezone), optional `recharts` (already installed), no heavy re-platforming.

---

## 4. Risk Register

| # | Category | Risk | Severity | Proposed Mitigation |
|---|---|---|---|---|
| **R1** | Security | **SSRF via URL fetchers** (onboarding, Clone a Post, Campaign grounding, `/llms`) hitting internal metadata/RFC1918 IPs (`169.254.169.254`, `10.x`, `127.x`, IPv6 loopback) | Critical | Dedicated `safe_fetch` utility: HTTPS/HTTP only, resolve DNS & block private/loopback/link-local/reserved IPs on every redirect hop, max 3 redirects, 10s timeout, 2MB body cap, `robots.txt` check |
| **R2** | Security | **Prompt injection** from scraped pages, reference posts, audio transcripts, Reddit threads, or imported files | Critical | Always fence via `wrap_untrusted_data()`, enforce strict Pydantic JSON output schemas, never let untrusted text trigger tools directly, route all external actions through Sentinel |
| **R3** | Security | **Auth token theft / CSRF / default invite passwords** (`localStorage` JWTs + `VistaroDemo123!` invite default + weak default `SECRET_KEY`) | High | Fail-fast startup check rejecting default `SECRET_KEY` when `APP_ENV=production`; replace password-based invites with signed single-use invite tokens; consider HttpOnly `SameSite=Lax` cookies + CSRF token in Phase 1/6 |
| **R4** | Security | **Plaintext OAuth tokens or key rotation outage** in `integrations.config` | High | Dedicated `social_connections` table with AES-GCM envelope encryption (`key_id` + nonce + ciphertext), old-key decrypt fallback for rotation, explicit token revocation on disconnect |
| **R5** | Security | **Invalid `X-Workspace-Id` causing 500** or cross-tenant leaks via Celery tasks/webhooks | High | Validate UUID format in `get_workspace_context` (return 400/403); enforce `workspace_session()` on every Celery task; sign & verify webhooks and resolve workspace strictly from DB job record |
| **R6** | Security | **Unauthenticated webhook spoofing** (fal.ai, render engine, Razorpay/Stripe) | High | HMAC signature verification with constant-time compare + timestamp replay check + idempotency key per webhook event ID |
| **R7** | Data Loss | **Mutable ledger rows** (`credit_transactions` allows `UPDATE`/`DELETE` to `vistaro_app`) | High | Add PostgreSQL `BEFORE UPDATE OR DELETE` trigger (matching `audit_events`) + revoke `UPDATE`/`DELETE` privileges for `vistaro_app` on ledger tables |
| **R8** | Data Loss / Correctness | **Duplicate publishing or lost scheduled posts** on worker crash/restart | High | Transactional outbox + Celery Beat every minute + row-level `SELECT ... FOR UPDATE SKIP LOCKED` claims + unique idempotency key per post version/channel + DLQ table |
| **R9** | Cost | **Runaway LLM/fal.ai/GPU spend** (retry loops, large batches, failed renders charging users) | High | Per-workspace monthly budget cap + daily Autopilot cap + pre-flight cost estimate UI + **hold → commit → refund** Points pattern + strict `max_retries` & request timeouts |
| **R10** | Platform Policy | **Social API bans / non-compliance** (X write limits, Meta App Review, LinkedIn org scopes, Reddit API rules, YouTube read-only) | Medium–High | Document exact scopes/tiers in `docs/muse/integrations.md`; mark unverified connectors as **Partial** or **Setup required**; never auto-submit HN/Reddit; enforce affiliation disclosure prompt on Reddit replies; keep YouTube upload disabled |
| **R11** | Legal / Privacy | **Copyright & DPDP Act compliance** (Clone a Post/Reel copying source text/footage; personal content in logs; missing export/delete) | High | Similarity check on Clone a Post; format/beats-only reuse on Clone a Reel; stock license/attribution tracking; workspace data export & deletion endpoints; scrub tokens/PII from logs |
| **R12** | Honesty / UX | **UI claiming more than exists** (e.g., hardcoded `muse_agent.py` output, "self-learning CMO", "voice model training", demo prices looking live) | Medium | Audit all copy in Phase 1–5; clear **"Demo data"**, **"Simulated"**, **"Setup required"**, and **"Coming soon"** badges; record metric source (`api` / `manual` / `simulated`) |

---

## 5. Phased Implementation Plan

> Estimates assume one senior engineer working sequentially on one PR/branch per phase. Actual calendar time depends on external OAuth app approvals (LinkedIn/Meta/Reddit) and GPU engine availability.

| Phase | Branch | Scope & Deliverables | Est. | Test Strategy | Rollout & Exit Criteria |
|---|---|---|---|---|---|
| **0** | *(current)* | Audit, gap matrix, env inventory, risk register, phased plan, decisions (`docs/muse/`) | Done | Code inspection & env key audit | **Gate: Your approval** |
| **1: Foundations** | `muse/phase-1-foundations` | Commit/baseline rebrand; finish remaining Dream→Muse refs (keep `/api/dream` aliases & `/app/dream` redirects); UUID validation on `X-Workspace-Id`; prod `SECRET_KEY` guard; replace default invite password with token invites; **install `litellm`** + multi-provider fallback chain (Claude → GPT-4o → Gemini) + timeouts/retries/budgets/structured outputs; AES-GCM encryption utility w/ rotation; **Celery Beat** service in `docker-compose.yml` + durable job runner/DLQ/locks; **Points ledger** with append-only DB trigger + hold/commit/refund; Sentinel gateway expansion (status sync on approval decision, new tool names); repository interfaces (`backend/app/repositories/`); internal event outbox; versioned Orbit Muse tool OpenAPI routes; `docs/muse/architecture.md` & `runbook.md` | 1.5–2 wks | Pytest: cross-tenant RLS isolation, invalid workspace header, append-only ledger trigger, concurrent hold/commit/refund race test, AES-GCM encrypt/rotate, Celery Beat lock/idempotency, LLM fallback chain + budget cap mock tests; Vitest | CI green; all Phase 1 tests pass against real Postgres + Redis |
| **2: Core Content & Publishing** | `muse/phase-2-core-content` | SSRF-safe fetcher (`safe_fetch`); URL onboarding + structured LLM output + review/edit + `BrandContextProvider` (Clarity fallback); sub-brands & per-language voice profiles + post-gen forbidden-phrase validator + voice version pinning; fix `muse_agent.py` to use real LLM output; Generate (single, batch, content pack, LinkedIn/X/IG/Reel/Carousel/Newsletter); Campaigns (grounded multi-post, cadence); Autopilot (Celery Beat durable scheduler, daily caps, In Review only); CMO Plan (rule-based recs + chat); Clone a Post (similarity guard); Stock search (Pexels/Pixabay/Openverse + attribution) + fal.ai images + S3 adapter; Content Board + Calendar (workspace TZ, default `Asia/Kolkata`); unified publishing lifecycle (`draft→in_review→approved→scheduled→posted`, `failed`, `cancelled`, retry); **LinkedIn (member + org) & X OAuth + unified Celery dispatcher** | 3–4 wks | Unit tests (SSRF blocklist, forbidden-phrase validator, similarity check, timezone math); integration tests with mock OAuth/publish/stock servers; contract tests; **live E2E test publish to real LinkedIn & X test accounts**; Playwright/browser walkthrough screenshots | End-to-end journey: website URL → approved → scheduled → **published** post on real test account |
| **3: Video** | `muse/phase-3-video` | Versioned GPU render engine API contract (`docs/muse/video-engine-contract.md`) + mock engine for dev/CI; Attention Wizard 5 stages (Script → Audio → Scene → Reel → Distribution), resumable/idempotent, approval-gated at every stage; AI Video (fal.ai Wan/Kling) async jobs + signed webhook + polling fallback; Clone a Reel (`VideoBlueprintProvider` consuming Clarity/Lens beats only); Points hold/commit/refund end-to-end | 2.5–3 wks | Contract tests against engine mock; webhook signature & replay tests; failure injection proving Points refund on failed render/clip; browser walkthrough | 1 reel (mock or real GPU engine) + 1 AI clip produced end-to-end; failed job refunds Points |
| **4: Growth Channels** | `muse/phase-4-growth-channels` | Train Your AI Voice (audio memo upload/record → Whisper → drafts + pillars, honest copy); SEO Engine (`alternatives`, `cost_guide`, FAQ JSON-LD, internal-link metadata); Writer Agent + optional WordPress REST draft/publish; Hacker News Agent (draft-only); Reddit Agent (search, rank, reply draft, manual post + affiliation notice); YouTube Agent (read-only Data API stats; upload off by default); Influencer Agent ("Coming soon" card); `docs/muse/integrations.md` with terms/scopes/review notes | 2–3 wks | Unit tests (JSON-LD schema, Reddit ranking); mocked API integration tests; live verification for every key you supply (else explicitly marked **Partial** in UI + `feature-status.md`) | Every agent verified with real keys OR honestly marked Partial |
| **5: Meta, Analytics, Billing & `/llms`** | `muse/phase-5-meta-billing` | Meta (Facebook Page + Instagram Business) OAuth + unified dispatcher wiring; Analytics page with explicit `metric_source` (`api` / `manual` / `simulated`) + automatic pull where supported + manual entry fallback + read-only GEO trend link to Clarity; Activity page (job states, errors); Shared Library + PDF templates; **Payments (Razorpay/Stripe) behind `PAYMENTS_ENABLED=false` flag** + signed webhooks + refunds + plan limits (Free/Starter/Growth/Scale); public no-signup **`/llms`** generator (SSRF-safe, cached, rate-limited) | 2–3 wks | Meta sandbox/test-page publish test; payment webhook/idempotency/refund tests in test mode; `/llms` SSRF & rate-limit tests; browser walkthrough | Meta publish verified (or flagged unavailable pending App Review); checkout verified in test mode |
| **6: Hardening & Launch** | `muse/phase-6-hardening` | Security review (OWASP checklist, dependency scan `pip-audit`/`npm audit`, prompt-injection tests); DPDP workspace export & deletion; load test (publishing burst + generation queue); Postgres backup & restore drill; Sentry/OTel alerts for failed publishes, stuck jobs, provider outages; complete `docs/muse/runbook.md` & `feature-status.md`; staging checklist & sign-off | 1.5–2 wks | Security scan clean (no High/Critical unmitigated); load test report; verified restore drill; full E2E staging walkthrough | Launch checklist signed off; new engineer can run/deploy/debug from docs alone |

**Total estimated effort:** ~13–17 engineering weeks (assuming sequential phases; Phase 3 engine & Phase 5 Meta App Review can run in parallel once contracts are locked).

### Rollout Strategy

- Feature flags in environment/workspace config (`MUSE_PAYMENTS_ENABLED`, `MUSE_VIDEO_ENGINE_MODE=mock|live`, `MUSE_ENABLE_META`, `MUSE_ENABLE_LINKEDIN_ORG`, `MUSE_ENABLE_YOUTUBE_UPLOAD=false`).
- Reversible Alembic migrations for every schema change (`upgrade` + `downgrade` tested in CI).
- Zero-downtime safe deploys: add columns nullable/defaulted first, backfill, then enforce constraints.
- Staging environment must pass full smoke walkthrough before production flag flip.

---

## 6. Decisions Needed From You Before Phase 1

Please confirm or override these recommendations:

| # | Decision | Options | Recommendation | Why |
|---|---|---|---|---|
| **D1** | **Uncommitted rebrand in `main`** | Commit as baseline PR vs. revert | **Commit as baseline before branching Phase 1** | Preserves working `dream→muse`, `lens→clarity`, `engagement→pulse` rebrand cleanly with `0008_rebrand_products.py`. |
| **D2** | **Cloud vendor & object storage** | AWS (ECS/RDS/S3) · GCP (Cloud Run/Cloud SQL/GCS) · DigitalOcean (App Platform/Managed PG/Spaces) · Render/Railway + Cloudflare R2 | **DigitalOcean or Railway/Render + Cloudflare R2 (S3-compatible)** for launch; migrate to AWS/GCP at scale | Lowest ops overhead for a small team; R2 has zero egress fees for rendered videos/images; S3-compatible interface keeps it swappable. |
| **D3** | **Payment provider** | Razorpay only · Stripe only · Dual (Razorpay IN + Stripe global) | **Dual adapter interface; implement Razorpay first for India, Stripe second** behind `PAYMENTS_ENABLED=false` | Spec & seed data are INR/India-first (UPI/cards/GST). Keep flag off until your sign-off. |
| **D4** | **Default workspace timezone** | `Asia/Kolkata` (IST) · `UTC` | **`Asia/Kolkata` (IST) default**, editable per workspace | Matches existing Celery config (`timezone="Asia/Kolkata"`) and Dream guide. Store all timestamps in UTC in Postgres. |
| **D5** | **Tokens vs. Muse Points accounting** | Keep single `token_balance` · Separate `muse_points` ledger · Unified `credits_ledger` (100 tokens = X points, or fixed unit prices per action) | **Separate `muse_points` ledger for customer-facing actions (images/video/renders) while tracking raw LLM `total_tokens` + `cost_usd` internally in `usage_records`** | Easier pricing for customers ("5 Points per image") and clean hold/commit/refund semantics without coupling to provider token counts. |
| **D6** | **Per-workspace LLM budget & plan caps** | Hard stop on budget · Soft alert only | **Hard stop with clear upgrade/admin notice** (defaults: Free \$1/mo & 1 Autopilot post/day; Starter \$10/mo & 3/day; Growth \$30/mo & 10/day; Scale \$100/mo & 25/day) | Prevents runaway spend; configurable per plan. |
| **D7** | **Auth session storage** | Keep `localStorage` JWTs · Migrate to `HttpOnly; Secure; SameSite=Lax` cookies + CSRF · Add Google OAuth | **Keep JWT API compatible for programmatic Orbit tools, move browser sessions to `HttpOnly` cookies + CSRF, and add Google OAuth** | Better XSS protection for paying web users while preserving Bearer auth for Orbit/API clients. |
| **D8** | **Lead Master / Store Manager naming** | Leave as-is · Rename to Convert / Market | **Leave as-is for this project** | Outside Muse scope (Ground Rule 7: no unrelated refactors). |
| **D9** | **Which live credentials will you provide first?** | LinkedIn, X, Meta, fal.ai, OpenAI/Anthropic/Gemini, Pexels/Pixabay, GPU engine, Reddit, YouTube | **Phase 1–2 minimum:** 1 LLM key (Anthropic/OpenAI/Gemini), LinkedIn test app, X write-tier app, Google OAuth, S3/R2 bucket. | Unblocks Phase 2 real end-to-end publishing test. Everything else degrades cleanly to mock / "Setup required". |

---

## Next Step

Once you approve this Phase 0 plan and confirm Decisions **D1–D9**, I will begin **Phase 1: Foundations** on branch `muse/phase-1-foundations`.
