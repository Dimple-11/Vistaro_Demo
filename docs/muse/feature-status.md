# Vistaro Muse — Feature Status (Honest Tracker)

> Updated at the end of every phase. Status reflects **actual verified capability**, not merely UI presence.
> **Current:** Phase 6 Hardening & Launch Readiness complete on branch `muse/phase-6-hardening` (stacked cleanly on Phases 0–5).

| Area | Feature | Status | Notes |
|---|---|---|---|
| **Infrastructure** | PostgreSQL `FORCE RLS` & append-only `audit_events` / ledgers | Exists and works | Non-superuser `vistaro_app`; DB triggers block UPDATE/DELETE |
| **Infrastructure** | AES-256-GCM token encryption w/ rotation & AAD | Exists and works | `backend/app/core/encryption.py` (`enc:v1:<key_id>:...`) |
| **Infrastructure** | Durable job runner, DLQ & Celery Beat scheduler | Exists and works | `muse_jobs`, `scheduler_locks`, `beat` + `worker` consuming `default,celery,publishing` |
| **AI Platform** | Single LiteLLM gateway w/ fallback chain, budgets, structured output | Exists and works (demo mock until keys added) | Claude → GPT-4o → Gemini chain; Pydantic validator; live keys pending |
| **Onboarding & CMO** | URL-based onboarding (SSRF-safe fetch + structured LLM output + review/edit) | Exists and works (simulated LLM in demo) | `safe_fetch.py` blocks private IPs/redirects/robots.txt/oversize; inferred competitors explicitly labeled |
| **Onboarding & CMO** | CMO Plan page & rule-based recommendations | Exists and works | Explicitly labeled rule-based (not self-learning) |
| **Onboarding & CMO** | AI CMO Chat | Exists and works (simulated LLM in demo) | Grounded in live workspace pipeline counts |
| **Brands & Voice** | Sub-brands & per-language versioned voice profiles | Exists and works | `muse_sub_brands` & `muse_voice_profiles`; version pinning on `content_items` |
| **Brands & Voice** | Post-generation forbidden-phrase validator | Exists and works | Word-boundary regex enforcement + live corrective retry for LLM output |
| **Content** | Generate a Post (single, batch, 6-channel pack; LinkedIn/X/IG/Reel/Carousel/Newsletter) | Exists and works (simulated LLM in demo) | **Fixed Phase 0 bug:** `muse_agent.py` now uses real LLM output when live keys are set; SSRF-safe URL grounding |
| **Content** | Campaigns (grounded multi-post + cadence scheduling) | Exists and works | `muse_campaigns` UI/API; grounding text/URLs fenced against prompt injection |
| **Content** | Autopilot (durable daily Celery Beat scheduler → In Review only) | Exists and works | Idempotent per local workspace date; plan daily caps; NEVER auto-publishes |
| **Post Studio** | Clone a Post (structure rewrite + similarity guard) | Exists and works | Jaccard/3-gram + SequenceMatcher originality guard |
| **Post Studio** | Stock images (Pexels/Pixabay/Openverse + attribution) | Partial (live fallback / demo placeholder) | Keyless Openverse + demo offline fallback; configure `PEXELS_API_KEY`/`PIXABAY_API_KEY` for live results |
| **Post Studio** | AI images (fal.ai Flux/Seedream/Nano Banana) | Partial (simulated in demo; live needs `FAL_API_KEY`) | Uses atomic Points `hold -> commit -> refund` |
| **Publishing** | Approval workflow, status sync, schedule/cancel/retry lifecycle | Exists and works | Full `draft → in_review → approved → scheduled → posted` + `failed`/`cancelled` |
| **Publishing** | LinkedIn (member + org URN) & X OAuth 2.0 PKCE + unified dispatcher | Partial (needs real OAuth credentials) | Code wired end-to-end w/ AES-GCM + unified Celery dispatcher; UI shows **Setup required** (or simulated demo connect) until keys provided |
| **Publishing** | Meta (Facebook / Instagram) | Partial (feature-flagged OFF pending App Review) | Wired via unified dispatcher + OAuth URL builder; keep `MUSE_ENABLE_META=false` until `META_APP_ID`/`SECRET` & Meta App Review complete |
| **Workspace Views** | Content Board (status filters, comments, failure reasons, retry) | Exists and works | Tabbed Muse UI |
| **Workspace Views** | Content Calendar (month view, workspace timezone default IST) | Exists and works | `Asia/Kolkata` default, editable per workspace |
| **Video** | Attention Wizard (5-stage gated reel pipeline) | Exists and works (mock engine in dev) | Script → Audio → Scene → Reel → Distribution; `docs/muse/video-engine-contract.md`; Points hold/commit/refund; emits `video.render_completed` |
| **Video** | AI Video (fal.ai Wan/Kling async clips) | Partial (simulated in demo; live needs `FAL_API_KEY`) | Async + webhook + polling fallback + Points hold/commit/refund |
| **Video** | Clone a Reel (Clarity/Lens blueprint beats) | Exists and works (mock engine in dev) | Reuses beat structure only; fresh narration in brand voice |
| **Growth Channels** | Train Your AI Voice (audio memo → Whisper → LinkedIn/X + pillars) | Partial (demo mock until `OPENAI_API_KEY` set) | Honestly labeled: transcribes ideas, does **not** train a custom voice model; Points hold/commit/refund |
| **Growth Channels** | SEO Engine (`alternatives`, `cost_guide` + FAQPage JSON-LD + internal links) | Exists and works (simulated LLM in demo) | Validated `FAQPage` JSON-LD schema |
| **Growth Channels** | Writer Agent + WordPress REST (draft/publish via Sentinel) | Partial (unverified against live WP) | Encrypted app password (AES-256-GCM) + SSRF check + Sentinel `publish_wordpress` approval |
| **Growth Channels** | Hacker News Agent (Show HN / Ask HN drafts) | Exists and works | Draft-only; **never** auto-submits |
| **Growth Channels** | Reddit Agent (search, rank, reply draft w/ disclosure) | Partial (demo mock until `REDDIT_CLIENT_ID`/`SECRET` set) | Manual post only; appends affiliation disclosure by default |
| **Growth Channels** | YouTube Agent (read-only Data API stats) | Partial (demo mock until `YOUTUBE_API_KEY` set) | Upload strictly OFF (`MUSE_ENABLE_YOUTUBE_UPLOAD=false`) |
| **Growth Channels** | Influencer Agent | Roadmap | Honest "Coming soon" card only |
| **Workspace Views** | Analytics (metric sources), Activity, Library & PDF templates | Exists and works | Explicit `api`/`manual`/`simulated` source counts, manual entry fallback, Clarity GEO link, `muse_jobs` Activity, 3 PDF templates |
| **Public & Billing** | Token invites, Points ledger (`hold/commit/refund`), plan limits, Razorpay/Stripe webhooks | Exists and works (payments OFF) | `MUSE_PAYMENTS_ENABLED=false`; HMAC webhook verification + idempotency ledger ready for test sign-off |
| **Public & Billing** | Public `/llms` generator | Exists and works | No-signup `/llms` route; SSRF-safe, rate-limited (10/min), cached (5 min TTL) |
| **Public & Billing** | Google sign-in | Setup required | Env placeholders in `.env.example`; OAuth credentials needed |
| **Hardening & Privacy** | DPDP export/deletion request hooks & launch checklist | Exists and works | `GET /api/muse/privacy/export`, `POST /api/muse/privacy/delete-request`, `docs/muse/launch-checklist.md` |
