# Vistaro Muse — External Integrations Guide

> Per-provider setup, OAuth scopes, access tiers, API terms notes, and app-review requirements.
> Never commit secrets — supply all keys via `.env` or your secrets manager.

| Provider | Env Vars | Scopes / Auth | Access Tier & Cost | App Review / Terms Notes |
|---|---|---|---|---|
| **Anthropic / OpenAI / Gemini (Text LLM)** | `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY` | API key | Pay-as-you-go (Gemini has a free tier) | Configured as fallback chain via LiteLLM (`backend/app/gateway/llm.py`). Monthly per-workspace USD cap enforced. |
| **OpenAI Whisper (Voice Memos)** | `OPENAI_API_KEY` | Bearer API key | ~$0.006/min | Used strictly for founder audio memo transcription into drafts + content pillars. Never trains a custom voice model. |
| **Pexels / Pixabay / Openverse** | `PEXELS_API_KEY`, `PIXABAY_API_KEY` (Openverse keyless) | API key | Free tier | Store license and attribution metadata for every asset in `muse_media_assets`. |
| **fal.ai (Images & Video)** | `FAL_API_KEY`, `FAL_WEBHOOK_SECRET` | API key + HMAC webhook | Usage-based | Used for Flux/Seedream/Nano Banana images and Wan/Kling async video clips. Guarded by atomic Points `hold -> commit -> refund`. |
| **GPU Video Engine** | `MUSE_VIDEO_ENGINE_URL`, `MUSE_VIDEO_ENGINE_API_KEY`, `MUSE_VIDEO_ENGINE_WEBHOOK_SECRET` | Bearer + HMAC webhook | Self-hosted / GPU | Contract in `docs/muse/video-engine-contract.md`. Defaults to `MUSE_VIDEO_ENGINE_MODE=mock` in dev/CI. |
| **LinkedIn** | `LINKEDIN_CLIENT_ID`, `LINKEDIN_CLIENT_SECRET`, `LINKEDIN_REDIRECT_URI`, `MUSE_ENABLE_LINKEDIN_ORG` | `openid`, `profile`, `w_member_social` (+ `w_organization_social`, `rw_organization_admin` for company pages) | Free developer app | **Organization posting requires LinkedIn Community Management API review.** Keep `MUSE_ENABLE_LINKEDIN_ORG=false` until approved. |
| **X (Twitter)** | `X_CLIENT_ID`, `X_CLIENT_SECRET`, `X_REDIRECT_URI` | OAuth 2.0 PKCE: `tweet.read`, `tweet.write`, `users.read`, `offline.access` | Paid Basic tier+ for reliable write volume | Store tokens encrypted with AES-256-GCM + workspace AAD. |
| **Meta (Facebook & Instagram)** | `META_APP_ID`, `META_APP_SECRET`, `META_REDIRECT_URI`, `MUSE_ENABLE_META` | `pages_manage_posts`, `pages_read_engagement`, `instagram_basic`, `instagram_content_publish` | Free dev app (test users); Live requires App Review | **Requires Meta App Review & Business Verification** for public pages/IG accounts. |
| **WordPress REST** | Per-workspace encrypted site URL + username + Application Password | HTTP Basic Auth over HTTPS | Free (built into WP 5.6+) | Pushes (`draft` or `publish`) **always** pass through Sentinel approval (`publish_wordpress`). URL validated against SSRF rules. |
| **Hacker News** | None | Draft-only | Free | Official HN API is read-only. Muse **never** auto-submits; users copy and post manually. |
| **Reddit** | `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET`, `REDDIT_USER_AGENT` | OAuth2 `client_credentials` (read/search only) | Free non-commercial / commercial API terms apply | Respect Reddit API terms & subreddit rules. Muse **never** auto-posts replies and appends an affiliation disclosure reminder by default. |
| **YouTube Data API v3** | `YOUTUBE_API_KEY` (`MUSE_ENABLE_YOUTUBE_UPLOAD=false`) | API key (public read-only) | Free quota (10,000 units/day) | Tracks public views, likes, comments. **OAuth upload stays disabled by default** (requires Google OAuth sensitive-scope verification). |
| **Google Sign-in (Auth)** | `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`, `GOOGLE_OAUTH_REDIRECT_URI` | `openid`, `email`, `profile` | Free | Standard OAuth 2.0 consent screen. |
| **Razorpay / Stripe** | `MUSE_PAYMENTS_ENABLED=false`, `PAYMENT_PROVIDER`, `RAZORPAY_*` / `STRIPE_*` | API key + HMAC webhook | Transaction % | **Feature-flagged OFF** until launch sign-off. Verify webhook signatures and keep ledger append-only. |
| **PageSpeed Insights** | `PAGESPEED_API_KEY` | API key | Free tier | Optional supplemental performance score during onboarding. |
