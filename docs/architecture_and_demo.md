# Vistaro Architecture, Real vs. Simulated Matrix & 5-Minute Demo Script

## Architecture

```mermaid
flowchart TD
  UI["React + Vite Frontend (7 Products)"] --> API["FastAPI Backend (/api/*)"]
  API --> RLS["PostgreSQL 16 + pgvector (vistaro_app, FORCE RLS)"]
  API --> LLM["Single LiteLLM Gateway (demo mock / live provider)"]
  API --> GW["Tool Gateway + Sentinel Policy Engine"]
  GW --> Q["Approval Queue (human sign-off)"]
  Q --> EXEC["Idempotent Adapters (Email/SMTP, WA Sim, Social Sim)"]
  EXEC --> AUDIT["Append-Only audit_events (DB trigger blocks UPDATE/DELETE)"]
  API --> CELERY["Celery + Redis Background Worker"]
```

## Real vs. Simulated Matrix

| Capability | Status | Notes |
|---|---|---|
| Auth (JWT, refresh rotation, logout revocation, bcrypt) | **Real** | Enforced by FastAPI + PostgreSQL |
| Multi-tenant isolation (`FORCE ROW LEVEL SECURITY`) | **Real** | Non-superuser `vistaro_app` DB role |
| Append-only Audit Log (`audit_events`) | **Real** | DB trigger blocks `UPDATE` and `DELETE` |
| Email sending (SMTP / Mailpit) | **Real** | Falls back cleanly to simulated if Mailpit is offline |
| LLM & Embeddings (`DEMO_MODE=false` + API key) | **Real** | Routed via LiteLLM gateway |
| LLM & Embeddings (`DEMO_MODE=true`) | **Simulated** | Deterministic mocks + `usage_records` logging |
| Google AI Overviews, ChatGPT/Gemini/Perplexity (no keys) | **Simulated** | Multi-sample mention rates, clearly badged |
| WhatsApp messaging | **Simulated** | Behind unified adapter interface |
| Social publishing & 60-day metrics | **Simulated** | Clearly badged in UI |
| Store payments | **Simulated** | Records orders & updates stock; no real money moves |

## 5-Minute Demo Script

1. **Landing Page (`/`):** Introduce the problem and the 7 Vistaro products with their one-line motives.
2. **Lens (`/app/lens`):** Run a Brand Audit, then open AI Visibility, run all 4 platforms, and click **Fix this gap →** to create a draft in Dream.
3. **Orbit (`/app/orbit`):** Enter *"Get 50 qualified leads this month"*, click **Generate Plan**, review the 6-step task graph, and click **Accept & Save Plan**.
4. **Dream (`/app/dream`) & Sentinel (`/app/sentinel`):** Launch the campaign from Orbit Goal Detail, approve the queued post in Sentinel, and publish it.
5. **Store Manager (`/app/store`) & Public Lead Form (`/lead-form/ashas-science-classroom`):** Ask the AI Support chat an order-status question (shows verification gate), ask an FAQ, and submit the public lead form.
6. **Lead Master (`/app/leads`):** Show the scored lead, queue an email follow-up sequence (requires Sentinel approval), and demonstrate opt-out protection.
7. **Engagement Tracking (`/app/engagement`):** Run a pre-post forecast, inspect the A/B experiment winner, and view the Weekly Business Ops Summary.
8. **Audit Log & Pilot Metrics (`/app/sentinel`, `/app/pilot`):** Search the immutable audit log and show pilot baseline vs. targets (marked clearly as targets, not achieved results).
