# Prodigal Dream: Features and Workflow Guide

> **Note for the reader:** This is the feature and workflow guide for **Dream**, the product that is now being renamed and merged into **Vistaro Muse**. Everything described here is what Muse must include. The original guide was written in Hinglish and has been translated to English here without changing its meaning or its caveats. Names in backticks (for example `Dream dashboard navigation`, `Generate page`) are references to code locations in the original guide.

**Dream is an AI marketing platform / AI CMO.** Its goal is to understand a business's website and brand details, build a marketing strategy, draft content in line with the brand voice, produce videos, and manage and publish content after approval. The main feature map is in `Dream dashboard navigation`, and the product overview is in `suite documentation`.

> **Important:** A feature or page existing in the code is different from the feature being fully enabled in your local or live setup. Many actions will stop without AI keys, MongoDB, social OAuth and GPU engine credentials. Below, "available in code" and "external setup required" are kept separate.

## 1. Business onboarding and AI CMO setup

You give your website URL. Dream fetches the page HTML, extracts its text and metadata, and then uses an LLM to produce these deliverables:

- Business/product profile
- Brand voice guide
- Likely competitors and positioning analysis
- 30-day channel strategy
- Basic on-page SEO snapshot

At the end of onboarding, the app tries to create a brand/sub-brand and a usable brand voice. The CMO Plan shows the pipeline, pending approvals and next actions. The AI CMO chat can give suggestions on strategy and content. With Autopilot set up, daily drafts can also be generated. Relevant code: `onboarding flow`, `AI CMO page`, and `CMO Plan builder`.

**Workflow:** website URL → generate profile/voice/strategy → review/save → brand voice ready → create content or a campaign.

**Limits of this feature:** The onboarding code takes content only from the submitted page. Do not assume it automatically deep-crawls the whole site. Competitor suggestions can also be **inferred** from the profile or category. Do not treat them as verified live competitor research. The on-page SEO snapshot does some basic checks. Deeper SEO/GEO and competitor intelligence live in Lens.

## 2. Brands and brand voice

On the Brands page, under a main brand you can keep **sub-brands/product lines**, each with language-specific voice profiles. A voice profile can include details such as tone, persona, target audience, vocabulary, preferred and forbidden phrases, guidelines, and sample/reference posts. A sub-brand can also manage assets, colours, social handles and custom fields.

**Benefit:** One company's different products, audiences and languages can each get content in a different style. A voice created during onboarding can be edited later. See `Brands` and `brand voice profile`.

## 3. Text content, campaigns and Autopilot

### Generate a Post
The user can provide an idea, a source link or pasted text. The UI has output targets/presets such as LinkedIn, X/Twitter, Instagram, Reel/Short script, Carousel and Newsletter. There are single-post, multi-line batch and multi-channel content-pack flows. Generated drafts go to **Content** for review. See `Generate page`.

### Campaigns
A campaign series is generated from a topic, a brand voice and a post count. Optional reference URLs/text can be used to ground the posts against source material. Posts can be grouped into a campaign and scheduled from the detail page. See `Campaign workflow`.

### Autopilot
You set the voice, channel, theme and daily post count. A scheduled daily run creates new drafts in **In Review**. Autopilot does not publish a post without user approval. From the UI you can enable, disable or remove a config, or "run now". In production a daily cron is configured. See `Autopilot logic` and `daily cron`.

### CMO recommendations
The CMO Plan shows ranked "next best actions" based on your draft counts, approvals, scheduled/published posts, onboarding state and some engagement signals. This is a useful planning surface, but according to the code it is not correct to treat it as a continuously self-learning autonomous marketing brain. Many recommendations are based on explicit rules and data.

## 4. Post Studio: clone, image and stock assets

**Clone a Post** lets you take the link/text of a reference post and draft a new original post in the brand voice, preserving the reference's structure, hook and rhythm. You can also search stock images for a post or have fal.ai generate an AI image. For image sources, Pexels/Pixabay are used if their keys are configured; otherwise the code tries the keyless Openverse fallback. Saving a post puts it in the review queue.

- `Clone a Post page`
- `Stock image search`
- `Image model integrations`

## 5. Two separate video workflows

### A. Attention Wizard: a complete reel from a topic
This is Dream's detailed, approval-gated video workflow. You choose a topic or link, a brand voice/language, and a short or long format. For a link, the headline/summary can be used as the topic seed. The engine generation job produces the script/beat plan and a content pack.

**Stages:**

1. **Script:** Review or edit the narration/beats, then approve.
2. **Audio:** Generate the voiceover. Review, regenerate and approve the audio and its word-level timings.
3. **Scene:** Edit and approve the visual/B-roll keywords for each beat.
4. **Reel:** Render the video from the approved audio and visual plan. Preview, then approve or re-render.
5. **Distribution:** Log the rendered video on the Content Board. Use the caption/hashtags and other content-pack deliverables.

This feature needs an external GPU/render engine. Starting only the Dream website does not start the rendering engine locally. The product architecture describes attention-first hooks, story beats, retention and faceless video production. See `Attention Wizard`, `wizard stages` and `Video Engine guide`.

According to the docs, the production-side components include Chatterbox TTS, a render worker, Remotion and GPU-side visual tooling (ComfyUI/LTX). Their actual availability depends on the operator's engine and its credentials.

### B. AI Video: prompt-to-clip
This is a hosted service that is **separate** from the Attention Wizard. You request a short clip with a prompt and a chosen model, the job stays queued, and the result plays on the page when it is ready. The code configures the fal.ai Wan and Kling models. Video generation is asynchronous, and the result arrives by webhook/polling. It needs `FAL_API_KEY` and a Dream Points balance. See `AI Video page` and `fal video jobs`.

### Clone a Reel: from Lens to Dream
This brings a reel blueprint analysed by the Lens Video Audit into Dream. The user chooses a voice. The **format/beat structure** of the original reel is reused, and the narration is rewritten in the brand voice. Generation then continues through the regular review/render flow. It requires a video audit/clone blueprint to exist on the Lens side first. See `Clone a Reel` and `clone blueprint adapter`.

## 6. Founder voice memo, SEO articles and channel agents

- **Train Your AI Voice:** Record or upload a founder audio memo → transcription with OpenAI Whisper → an LLM turns the founder's authentic ideas into LinkedIn/X drafts. Content pillars can be saved. `OPENAI_API_KEY` is needed for transcription and an LLM key for drafting. This does not train a custom voice model by itself. It transforms the memo into text content. See `Founder workflow`.
- **SEO Engine:** Generates long-form articles in the "alternatives" and "cost guide" styles. It can use onboarding context, the brand voice and related articles. It produces the article, FAQ JSON-LD schema and internal-link metadata. The code treats this as a free growth surface. See `SEO Engine` and `article writer`.
- **Writer Agent:** Generates and edits SEO blog drafts in the brand voice. If WordPress is configured it can send a draft or publish; otherwise you copy it and publish manually. See `Writer Agent`.
- **Hacker News Agent:** Drafts a Show HN or Ask HN title and body in the brand voice. The submission is not posted automatically. See `Hacker News`.
- **Reddit Agent:** Finds threads from keywords, subreddits and competitors, ranks them by intent, relevance, recency and engagement, and then drafts a helpful reply. The user copies the reply and posts it themselves. Reddit app credentials are needed. See `Reddit page` and `Reddit search/scoring`.
- **YouTube Agent:** Links a rendered Dream video to its YouTube URL and tracks public views, likes and comments. A YouTube Data API key is needed for public stats. YouTube OAuth/auto-upload code also exists, but the upload scope is off/read-only by default. So in the normal workflow, uploading the video manually and pasting the link is what is expected. See `YouTube Agent` and `YouTube integration`.

**Status nuance:** In Dream's CMO roster, X, Reddit and Writer are described as "Coming Soon/Shipping Next", but their pages/partial integrations exist in the code. So before treating them as fully enabled or complete, verify the credentials and the end-to-end setup. The Influencer Agent is currently a roadmap item. See `Agent roster`.

## 7. Social accounts, approvals and publishing

In Social Connections you can connect and manage LinkedIn, X/Twitter and Facebook/Instagram accounts via OAuth. Tokens are stored in the database with AES-GCM encryption. The normal content flow is:

**Draft → In Review → Approved → Scheduled → Posted**

The user approves or schedules a draft, and job status, failed attempts and publishing history are managed. See `Social Connections` and `content board/approval UI`.

**Publishing limitations verified from the code:**
- In production, a cron checks scheduled LinkedIn/X connection posts every 5 minutes.
- The scheduled state of generic Content drafts does not auto-publish in that cron. The cron processes only supported platform-tagged connection posts. Some flows in the calendar/content UI are for manual tracking.
- The common publish dispatcher routes X/Twitter and LinkedIn. Connector functions for Meta/Facebook/Instagram exist in the code, but their end-to-end wiring into the common publishing flow is not verified.
- The LinkedIn UI mentions company pages, but the current publish implementation uses a person/member author URN. Confirming company-page publishing needs a separate integration verification.

The cron schedule and its scope are in `post-due handler` and `Vercel config`. A local `npm run dev` does not run Vercel crons on its own.

## 8. Calendar, board, analytics and library

- **Content Calendar:** A month view of scheduled/published posts, in IST timezone, with links/actions to schedule approved posts.
- **Campaign schedule:** Placing a series' posts on the calendar with a cadence.
- **Content Board:** For the team, reference videos and published items, categories, notes/comments. Published metrics are saved manually or via YouTube refresh.
- **Analytics:** Posting and content views; funnel, channels, posting time, campaign, manual/autopilot split, generations, render status, formats and GEO trend. Some data for likes/comments/impressions has to be entered manually. It is not collected automatically from every platform.
- **Activity:** Queued/running/done/failed jobs, recent errors and activity charts.
- **Library:** Shared B-roll/music search and preview.
- **Free PDF templates:** The Content hub also supports attaching shared platform templates to a draft.

References: `Calendar`, `Content Board`, `Analytics`, `Activity`, `Library`.

## 9. Features connected with Lens

Some GEO and Competitor Monitor routes in Dream now redirect or cross-link to Lens. The suite home for GEO scoring, competitor intelligence and trends is **Prodigal Lens**, not Dream. Dream analytics can display a GEO trend, but that does not make the GEO feature fully available in Dream.

## 10. Public free tool, and account/billing

- The Dream app has a **free, no-signup llms.txt generator** at `/llms`. From a website URL it extracts homepage metadata/text and internal links and generates `llms.txt` and `llms-full.txt`. An LLM key is optional, and is used for the summary. See `Public llms.txt page` and `generator logic`.
- Google sign-in is through Auth.js/NextAuth, and Dream data is workspace-scoped. The account/wallet is shared with some other products in the suite.
- The **Dream Points** page shows balance/history and packs. The code has Free/Starter/Growth/Scale plans, but the checkout button is currently disabled as "coming soon". Do not treat the UI prices as proof of an active checkout.
- There are also profile, settings, team, invite/referral pages. Settings shows engine status and a wallet link.

## 11. Technical background and AI providers

Dream's web app base stack is **Next.js App Router, React, TypeScript, Tailwind, MongoDB and Auth.js**. Server actions/API routes run the user-facing features. MongoDB holds Dream collections and shared Prodigal collections.

| Task | Provider/model that is the default in the code |
|---|---|
| General AI text | Claude Sonnet 4.6 first; then OpenAI GPT-4o; then Gemini 1.5 Flash. Keys/models can change through the environment. |
| GEO prompts | OpenAI/GPT-4o mini, Perplexity Sonar, Claude Haiku, Gemini Flash, depending on configured keys. The main GEO UI is in Lens. |
| Founder audio transcription | OpenAI Whisper (`whisper-1`). |
| AI image/video clips | fal.ai: Flux/Seedream/Nano Banana images; Wan/Kling video. |
| Attention Wizard video | Prodigal render engine/worker, Chatterbox TTS and render/visual tooling; external GPU-side setup is needed. |
| Website performance | Google PageSpeed Insights API. |
| Social/search/publish | LinkedIn, X, Meta Graph API, Reddit OAuth, YouTube/Google APIs; each integration needs its own app configuration/scopes. |
| Blog publishing/storage | WordPress REST API (optional); for media, configured URLs/S3-compatible storage (Spaces in the docs). |

Model names are defaults, not proof of the active production configuration. Keys and optional model overrides come from the environment. Dream's variable list is in `.env.example` and the provider notes are in the `Activation guide`.

### Short version: what does the user get?

1. Marketing brief/voice/strategy set up from a website.
2. Tools to create posts, campaigns, articles and scripts in the brand voice.
3. A reviewable video workflow from a topic or a reference reel.
4. Approval, calendar, selected social publishing and performance tracking.
5. A shared content board/library for the team, and Dream Points accounting.

**To run the full end-to-end experience,** besides the local Next.js app you need MongoDB, Google OAuth, at least one LLM key, and the credentials of the integrations you use. For the render/audio stages of the Attention Wizard, a production-side engine/worker is also needed. It does not launch automatically with the browser app.
