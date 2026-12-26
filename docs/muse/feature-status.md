# Vistaro Muse — Feature Status (Honest Tracker)

> Updated at the end of every phase. Status reflects **actual verified capability**, not merely UI presence.
> **Baseline:** Phase 0 Audit (before Phase 1 implementation).

| Area | Feature | Status | Notes |
|---|---|---|---|
| **Onboarding & CMO** | URL-based onboarding (SSRF-safe fetch + structured LLM output) | Missing | Manual form only (`OnboardingPage.tsx`) |
| **Onboarding & CMO** | CMO Plan page & rule-based recommendations | Missing | — |
| **Onboarding & CMO** | AI CMO Chat | Missing | — |
| **Brands & Voice** | Brand profile (single, versioned, basic words list) | Partial | Exists in Clarity; no sub-brands, per-language voices, sample posts, or post-gen forbidden-phrase validator |
| **Content** | Generate a Post (single EN/HI/Hinglish) | Partial | Route & UI exist, **bug:** `muse_agent.py` discards LLM output & uses hardcoded templates; missing LinkedIn/X/Carousel/Newsletter/batch/content-pack |
| **Content** | Campaigns (grounded multi-post + scheduling) | Partial | `Campaign` table exists; Orbit creates 1 launch draft only |
| **Content** | Autopilot (durable daily scheduler → In Review) | Missing | No Celery Beat or autopilot config |
| **Post Studio** | Clone a Post (original rewrite + similarity check) | Missing | — |
| **Post Studio** | Stock images (Pexels/Pixabay/Openverse) & AI images (fal.ai) | Missing | — |
| **Video** | Attention Wizard (5-stage gated reel pipeline) | Missing | Needs versioned GPU engine contract + mock |
| **Video** | AI Video (fal.ai Wan/Kling async clips) | Missing | Needs `FAL_API_KEY` + Points hold/commit/refund |
| **Video** | Clone a Reel (Clarity/Lens blueprint beats) | Missing | — |
| **Growth Channels** | Train Your AI Voice (Whisper memo → drafts + pillars) | Missing | — |
| **Growth Channels** | SEO Engine (`alternatives` / `cost_guide` + FAQ JSON-LD) | Missing | — |
| **Growth Channels** | Writer Agent & WordPress REST | Missing | — |
| **Growth Channels** | Hacker News Agent (draft-only) | Missing | — |
| **Growth Channels** | Reddit Agent (search, rank, reply draft) | Missing | — |
| **Growth Channels** | YouTube Agent (read-only stats; upload off) | Missing | — |
| **Growth Channels** | Influencer Agent | Roadmap | Coming soon only |
| **Publishing** | Social OAuth connections (LinkedIn, X, Meta) w/ AES-GCM | Missing | Generic unencrypted `integrations` table only |
| **Publishing** | Approval workflow & content hash tamper check | Partial | Sentinel blocks unapproved/tampered publish; **bug:** approval does not auto-sync `ContentItem.status` |
| **Publishing** | Unified publishing dispatcher & durable scheduler | Missing | Simulated synchronous publish only |
| **Workspace Views** | Content Calendar (month view, workspace TZ) | Missing | `CalendarEntry` DB table exists; no API/UI |
| **Workspace Views** | Content Board (reference videos, notes, comments) | Missing | Basic card grid only |
| **Workspace Views** | Analytics (with metric source tracking) | Partial | Simulated Pulse metrics only; no source field |
| **Workspace Views** | Activity (job states, recent errors) | Missing | — |
| **Workspace Views** | Shared Library & PDF templates | Missing | — |
| **Ecosystem** | Clarity gap → Muse draft & Orbit launch draft | Exists and works (simulated) | Demo mode verified in code/tests |
| **Ecosystem** | Typed Orbit tool API & event bus | Missing | — |
| **Public & Billing** | Public `/llms` generator | Missing | — |
| **Public & Billing** | Google sign-in, token invites, referrals | Missing | Email/password JWT + password-based member add only |
| **Public & Billing** | Demo token credits ledger | Partial | Works in demo mode; missing append-only DB trigger, hold/commit/refund, plan limits, payment gateway |
| **AI Platform** | Single LLM gateway (`backend/app/gateway/llm.py`) | Partial | Demo mock works; **`litellm` missing from `requirements.txt`**; no fallback chain or budget cap |
| **Infrastructure** | PostgreSQL `FORCE RLS` & append-only `audit_events` | Exists and works | Enforced at DB level with non-superuser `vistaro_app` |
