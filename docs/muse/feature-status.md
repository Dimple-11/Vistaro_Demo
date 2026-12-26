# Vistaro Muse — Feature Status (Honest Tracker)

> Updated at the end of every phase. Status reflects **actual verified capability**, not merely UI presence.
> **Current:** Phase 1 Foundations complete on branch `muse/phase-1-foundations`.

| Area | Feature | Status | Notes |
|---|---|---|---|
| **Infrastructure** | PostgreSQL `FORCE RLS` & append-only `audit_events` | Exists and works | Non-superuser `vistaro_app`; DB trigger blocks UPDATE/DELETE |
| **Infrastructure** | Append-only `credit_transactions` & `muse_points_ledger` | Built (Phase 1) | Migration `0009`: DB triggers + revoked UPDATE/DELETE + hold/commit/refund + `CHECK` constraints |
| **Infrastructure** | AES-256-GCM token encryption w/ rotation & AAD | Built (Phase 1) | `backend/app/core/encryption.py` (`enc:v1:<key_id>:...`) |
| **Infrastructure** | Durable job runner, DLQ & Celery Beat scheduler | Built (Phase 1) | `muse_jobs`, `scheduler_locks`, `beat` service in Compose |
| **Infrastructure** | Invalid `X-Workspace-Id` guard & prod `SECRET_KEY` check | Built (Phase 1) | HTTP 400 on malformed UUID; fail-fast startup in `APP_ENV=production` |
| **Infrastructure** | Repository interfaces & transactional outbox | Built (Phase 1) | `backend/app/repositories/`, `domain_events` table + dispatcher tick |
| **AI Platform** | Single LiteLLM gateway w/ fallback chain, budgets, structured output | Built (Phase 1) | `litellm` added to `requirements.txt`; Claude → GPT-4o → Gemini chain; Pydantic validator; live keys pending |
| **Ecosystem** | Versioned Orbit tool API (v1, OpenAPI, idempotent) | Built (Phase 1) | 7 typed endpoints under `/api/muse/v1/tools/*` |
| **Ecosystem** | Sentinel approval status sync + extended protected tools | Built (Phase 1) | Syncs `ContentItem.status` on approve/reject; emits `content.approved` |
| **Public & Billing** | Token-based workspace invites (removes default password) | Built (Phase 1) | SHA-256-hashed single-use tokens; `POST /api/workspaces/current/invites` & `/api/auth/accept-invite` |
| **Public & Billing** | Muse Points wallet & plan limits (Free/Starter/Growth/Scale) | Partial | Ledger + limits + `GET /api/muse/points` built; payment checkout still disabled (`MUSE_PAYMENTS_ENABLED=false`) |
| **Public & Billing** | Google sign-in & referrals | Missing | Planned Phase 2 |
| **Public & Billing** | Public `/llms` generator | Missing | Planned Phase 5 |
| **Onboarding & CMO** | URL-based onboarding (SSRF-safe + structured LLM output) | Missing | Manual form only; planned Phase 2 |
| **Onboarding & CMO** | CMO Plan page, rule-based recs & AI CMO Chat | Missing | Planned Phase 2 |
| **Brands & Voice** | Sub-brands, per-language voices, forbidden-phrase validator | Partial | Single versioned `BrandProfile` exists in Clarity; expansion planned Phase 2 |
| **Content** | Generate a Post (single EN/HI/Hinglish) | Partial | `muse_agent.py` still returns hardcoded template body; real LLM wiring + batch/pack planned Phase 2 |
| **Content** | Campaigns (grounded multi-post + scheduling) | Partial | Basic Orbit tool creates multi-post drafts; UI/grounding/cadence planned Phase 2 |
| **Content** | Autopilot (durable daily scheduler → In Review) | Missing | Scheduler infra ready; Autopilot config/tasks planned Phase 2 |
| **Post Studio** | Clone a Post, stock search & fal.ai images | Missing | Planned Phase 2 |
| **Video** | Attention Wizard, AI Video (fal.ai), Clone a Reel | Missing | Planned Phase 3 |
| **Growth Channels** | Voice memo, SEO Engine, Writer/WP, HN, Reddit, YouTube | Missing | Planned Phase 4 |
| **Growth Channels** | Influencer Agent | Roadmap | Coming soon only |
| **Publishing** | Social OAuth connections & unified dispatcher | Partial | `social_connections` table + encryption ready; OAuth & live LinkedIn/X adapters planned Phase 2, Meta Phase 5 |
| **Workspace Views** | Calendar, Content Board, Analytics (metric source), Activity, Library | Missing | `muse_jobs` & `timezone` ready; UI/APIs planned Phase 2 & 5 |
