# Vistaro Muse — Video Render Engine API Contract (`v1`)

> Versioned contract between **Vistaro Muse** and the external GPU/Render Engine (Chatterbox TTS, Remotion render worker, ComfyUI/LTX visual tooling).
> In development and CI (`MUSE_VIDEO_ENGINE_MODE=mock`), Muse uses the built-in deterministic mock adapter (`backend/app/integrations/video_engine.py`).

## 1. Authentication & Webhooks

- **Outbound calls from Muse → Engine:** `Authorization: Bearer <MUSE_VIDEO_ENGINE_API_KEY>` + `X-Request-Id` + `X-Idempotency-Key`.
- **Inbound callbacks from Engine → Muse (`POST /api/muse/video/webhooks/engine`):**
  - Header `X-Muse-Timestamp`: Unix epoch seconds (rejected if drift > 300s).
  - Header `X-Muse-Signature`: `sha256=<hex HMAC-SHA256 of "{timestamp}.{raw_body}" using MUSE_VIDEO_ENGINE_WEBHOOK_SECRET>`.
  - Header `X-Muse-Event-Id`: Unique delivery ID stored in `muse_webhook_events` to guarantee idempotency.
  - Constant-time signature comparison (`hmac.compare_digest`).

## 2. Health Check

`GET {MUSE_VIDEO_ENGINE_URL}/v1/health`

```json
{
  "status": "ok",
  "version": "1.0.0",
  "capabilities": ["tts_chatterbox", "remotion_render", "word_timings"],
  "queue_depth": 0
}
```

## 3. Audio Stage (Voiceover + Word-Level Timings)

`POST {MUSE_VIDEO_ENGINE_URL}/v1/jobs/audio`

Request:
```json
{
  "project_id": "uuid",
  "idempotency_key": "audio:<project_id>:v<revision>",
  "language": "en",
  "voice_style": "Warm, clear",
  "beats": [{ "index": 0, "narration": "..." }],
  "webhook_url": "https://<backend>/api/muse/video/webhooks/engine"
}
```

Response (`202 Accepted` or `200 OK` in sync/mock mode):
```json
{
  "job_id": "eng-audio-...",
  "status": "completed",
  "audio_url": "https://.../voiceover.mp3",
  "duration_seconds": 28.4,
  "word_timings": [{ "word": "Stop", "start_ms": 0, "end_ms": 320 }]
}
```

## 4. Reel Render Stage

`POST {MUSE_VIDEO_ENGINE_URL}/v1/jobs/render`

Request:
```json
{
  "project_id": "uuid",
  "idempotency_key": "render:<project_id>:v<revision>",
  "format": "short",
  "audio_url": "https://.../voiceover.mp3",
  "word_timings": [{ "word": "Stop", "start_ms": 0, "end_ms": 320 }],
  "scenes": [{ "index": 0, "narration": "...", "broll_keywords": ["science lab", "chalkboard"], "duration_ms": 4500 }],
  "webhook_url": "https://<backend>/api/muse/video/webhooks/engine"
}
```

## 5. Job States

`queued` → `processing` → `completed` | `failed`

- Failed jobs **never** charge customer Points — Muse executes `refund_hold()` automatically.
- Completed jobs execute `commit_hold()` and emit `video.render_completed` via the transactional outbox.
- Every stage is **idempotent, resumable, and re-runnable**. Re-editing an earlier stage invalidates downstream stage approvals so no stale reel is ever distributed.
