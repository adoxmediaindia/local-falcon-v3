# Keyword Search Volume Providers Evaluation (India Coverage)

LOCAL FALCON V3 never fabricates monthly search volumes or calls paid APIs without explicit credentials and approval.

| Provider | Source Type | India Targeting | Pricing Model | Caveats | Status |
|---|---|---|---|---|---|
| **DataForSEO Google Ads & Bing Ads API** | Licensed proxy (Google Ads / Bing Ads) | National (`location_code: 2356`), states, cities | Pay-as-you-go ($0.06 standard / $0.09 live per task; $50 min top-up, no monthly lock-in) | Requires `DATAFORSEO_LOGIN` & `DATAFORSEO_PASSWORD` | **Adapter implemented & audited** — awaiting approval/credentials |
| **Semrush API** | Proprietary clickstream / ML (non-Google) | India national | Requires SEO Business plan ($499.95/mo) + paid API unit packs | High fixed monthly cost; overkill unless full SEO suite needed | Evaluated — not implemented |
| **Microsoft Advertising (Bing Ads) Official API** | Non-Google (Bing network) | India national/metro | Free API with active Microsoft Ads account + developer token | Much smaller search-share sample in India vs Google | Evaluated — viable future adapter |
| **Ahrefs API** | Proprietary clickstream (non-Google) | India national | Expensive monthly subscription + API tier | High recurring cost | Evaluated — not recommended for Phase 1 |

## Required Setup for DataForSEO

1. Obtain API login/password from DataForSEO (do not commit credentials).
2. Add to `backend/.env` (or `backend/.env.prod`):
   ```env
   DATAFORSEO_LOGIN="<api_login>"
   DATAFORSEO_PASSWORD="<api_password>"
   ```
3. Cost safeguards already active in `backend/app/providers/dataforseo_provider.py`:
   - Strictly 1 keyword per request.
   - 24-hour Redis/memory response cache.
   - No retries on HTTP `400`, `401`, `402`, `403`, or `404`.
   - Admin `POST /api/v1/admin/providers/dataforseo_keywords/test` checks credential presence **without** making a billed request.
