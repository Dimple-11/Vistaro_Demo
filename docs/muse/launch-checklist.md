# Vistaro Muse — Launch & Hardening Checklist (Phase 6)

> Honest release gate before enabling live paying customers.

## 1. Security & Privacy (OWASP + DPDP)

- [x] **No secrets in repo:** `.env` gitignored; `.env.example` contains placeholders only.
- [x] **Production startup guard:** `APP_ENV=production` refuses boot without strong `SECRET_KEY` (>= 32 chars) and `MUSE_TOKEN_ENCRYPTION_KEY`.
- [x] **Token encryption at rest:** AES-256-GCM with `workspace_id` bound as AAD (`enc:v1:<key_id>:...`) and zero-downtime key rotation.
- [x] **Strict multi-tenant RLS:** Every Muse tenant table has `ENABLE` + `FORCE ROW LEVEL SECURITY` under non-superuser `vistaro_app`.
- [x] **SSRF protection:** `safe_fetch_html()` blocks private/loopback/link-local/reserved IPs on every redirect hop, enforces timeouts, byte caps, and `robots.txt` (used by Onboarding, Clone a Post, Campaign grounding, WordPress URL check, and public `/llms`).
- [x] **Prompt injection hygiene:** Untrusted external text, transcripts, and Reddit threads fenced via `wrap_untrusted_data()`.
- [x] **Webhook verification:** HMAC-SHA256 constant-time verification + replay timestamp check + idempotency ledger (`muse_webhook_events`) for Video Engine, fal.ai, Razorpay, and Stripe.
- [x] **DPDP export & deletion hooks:** `GET /api/muse/privacy/export` (excludes encrypted secrets) and `POST /api/muse/privacy/delete-request` (immutable audit event).
- [ ] **Run dependency scans in CI/staging:** `pip-audit` and `npm audit --omit=dev`.

## 2. Governance & Honesty

- [x] Publishing, WordPress draft/publish, and Points spend route through Sentinel approval (`ALWAYS_REQUIRE_APPROVAL_TOOLS`).
- [x] Autopilot strictly outputs `in_review` drafts only (never auto-publishes).
- [x] Hacker News & Reddit are **manual post only**; Reddit reply drafts include affiliation disclosure by default.
- [x] Train Your AI Voice explicitly states it does **not** train a custom voice model.
- [x] Influencer Agent is honestly labeled **Coming Soon — Roadmap Only**.
- [x] Analytics records explicit metric source (`api` | `manual` | `simulated`).
- [x] Feature flags keep unreviewed/unapproved surfaces safely OFF (`MUSE_PAYMENTS_ENABLED=false`, `MUSE_ENABLE_META=false`, `MUSE_ENABLE_LINKEDIN_ORG=false`, `MUSE_ENABLE_YOUTUBE_UPLOAD=false`).

## 3. Backup, Restore & Migration Drill

```bash
# Backup (run against staging/prod Postgres)
pg_dump "$DATABASE_ADMIN_URL" -Fc -f vistaro_backup.dump

# Restore to disposable verification DB
pg_restore --clean --if-exists -d "$RESTORE_TEST_DB_URL" vistaro_backup.dump

# Migration roundtrip check
cd backend && alembic upgrade head && alembic downgrade 0011_muse_phase3_video && alembic upgrade head
```

## 4. Observability & Alerts

- [ ] Set `SENTRY_DSN` for backend/worker exception alerts.
- [ ] Set `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` / `OTEL_EXPORTER_OTLP_ENDPOINT` for LLM tracing.
- [ ] Configure alert rules for: `muse_jobs.status = 'dead_letter'`, failed publishes (`content_items.status = 'failed'`), and HTTP 503 from LiteLLM fallback chain.

## 5. Pending Live Credentials Before Flipping Flags

- `FAL_API_KEY` + `FAL_WEBHOOK_SECRET` (AI images & Wan/Kling clips)
- `OPENAI_API_KEY` (live Whisper transcription)
- `MUSE_VIDEO_ENGINE_URL` + keys (live GPU Attention Wizard render engine)
- `LINKEDIN_*`, `X_*`, `META_*` (live social OAuth + App Review)
- `REDDIT_CLIENT_ID` / `REDDIT_CLIENT_SECRET` (live Reddit search)
- `YOUTUBE_API_KEY` (live read-only video stats)
- `RAZORPAY_*` / `STRIPE_*` (before setting `MUSE_PAYMENTS_ENABLED=true`)
