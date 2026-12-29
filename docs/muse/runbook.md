# Vistaro Muse — Operations Runbook

## 1. Rotating `MUSE_TOKEN_ENCRYPTION_KEY` (zero downtime)

1. Generate a new 32-byte key:
   ```bash
   python -c "from app.core.encryption import generate_encryption_key; print(generate_encryption_key())"
   ```
2. Move the previous active key into `MUSE_TOKEN_ENCRYPTION_OLD_KEYS` as `<old_key_id>:<old_b64_key>`.
3. Set `MUSE_TOKEN_ENCRYPTION_KEY=<new_key>` and bump `MUSE_TOKEN_ENCRYPTION_KEY_ID` (e.g. `k2`).
4. Restart `backend`, `worker`, and `beat`. New tokens encrypt under `k2`; old tokens decrypt via `MUSE_TOKEN_ENCRYPTION_OLD_KEYS`.
5. Run a re-encryption sweep calling `rotate_token(ciphertext, aad=workspace_id)` for rows where `token_key_id != 'k2'`.
6. Once zero rows reference the old key ID, remove it from `MUSE_TOKEN_ENCRYPTION_OLD_KEYS`.

## 2. Debugging Stuck Jobs & Dead-Letter Queue (DLQ)

- List jobs via API: `GET /api/muse/jobs?status=dead_letter` (or `status=failed`, `status=queued`).
- Check worker & beat health: `docker compose logs -f worker beat`.
- Confirm `scheduler_locks` does not hold an expired stale lease (leases auto-expire after `ttl_seconds`, normally 60–90s).
- Retry a dead-lettered job after resolving the root cause:
  `POST /api/muse/jobs/{job_id}/retry` (resets `attempts` to 0 and status to `queued`).

## 3. Production Startup Guard Errors

When `APP_ENV=production`, FastAPI refuses to boot if:
- `SECRET_KEY` is empty, `< 32` characters, or matches a known dev default.
- `MUSE_TOKEN_ENCRYPTION_KEY` is empty.

Fix the missing env vars in your secrets manager and redeploy.

## 4. Handling Failed Publishes & Budget Caps

- **HTTP 402 ("Monthly LLM budget reached"):** Raise `workspaces.monthly_llm_budget_usd` or upgrade the workspace plan (`free` / `starter` / `growth` / `scale`).
- **HTTP 402 ("Insufficient Muse Points"):** Inspect `GET /api/muse/points` for active holds (`held` vs `balance`). Failed async jobs automatically call `refund_hold()`.
- **HTTP 503 ("All configured AI providers are temporarily unavailable"):** Verify `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY` and upstream provider status.
- **HTTP 409 ("Content changed after approval"):** Expected Sentinel protection; re-submit the draft for human approval.

## 5. Reversible Migrations

```bash
cd backend
alembic upgrade head
alembic downgrade -1   # rolls back latest Muse migration cleanly
alembic upgrade head
```

## 6. DPDP Data Export & Deletion Requests

- **Export:** `GET /api/muse/privacy/export` (admin only; never includes encrypted OAuth tokens or WordPress app passwords).
- **Deletion:** `POST /api/muse/privacy/delete-request` logs an immutable `privacy.deletion_requested` event in `audit_events` for operator confirmation.

## 7. Phase 4–5 Channel Flags & Backup Drill

- Keep `MUSE_ENABLE_YOUTUBE_UPLOAD=false` (read-only tracking only).
- Keep `MUSE_ENABLE_META=false` until Meta App Review completes.
- Keep `MUSE_PAYMENTS_ENABLED=false` until Razorpay/Stripe test-mode sign-off.
- See [launch-checklist.md](./launch-checklist.md) for the `pg_dump`/`pg_restore` drill commands.
