# Twiggy Genie 🧞🍛

**Order food from any AI assistant over MCP** — built for **India AI Open Hackathon (Round 2)**.

Twiggy Genie exposes **one commerce engine** through:
1. **Remote Streamable HTTP MCP Server (`/mcp`)** with per-user Bearer auth and hard Python guardrails.
2. **Twiggy Commerce REST + SSE API (`/api/*`)** seeded verbatim from the 120 restaurants / 3,000 dishes dataset.
3. **Genie Web App (Next.js)** — streaming chat, visible MCP tool-call trace, live cart panel, live SSE order tracker, **Hinglish support**, and **Voice ordering (Web Speech API)**.

---

## Free-Tier Deployment (Neon + Render + Vercel)

1. **Database (Neon):** Create a free Postgres project and copy `DATABASE_URL` (`postgresql://...?sslmode=require`). `backend/app/config.py` automatically converts it to `postgresql+psycopg://`.
2. **Backend + MCP (Render):** Create a new **Web Service** (or Blueprint via [render.yaml](./render.yaml)) using [Dockerfile](./Dockerfile). Set:
   - `DATABASE_URL` = Neon connection string
   - `GEMINI_API_KEY` = your Gemini API key
   - `GEMINI_MODEL` = `gemini-3.5-flash-lite` (or `gemini-2.5-flash`)
   - `CORS_ORIGINS` = `https://<your-app>.vercel.app,http://localhost:3000`
   - `MCP_SELF_URL` = `http://127.0.0.1:10000/mcp/`
3. **Frontend (Vercel):** Import the same public GitHub repo with **Root Directory:** `frontend` and set:
   - `NEXT_PUBLIC_API_URL` = `https://<your-render-service>.onrender.com` *(no trailing slash)*
4. **Update `CORS_ORIGINS`** on Render with your exact Vercel URL.
5. *(Recommended)* Ping `https://<your-render-service>.onrender.com/health` every 10 minutes with UptimeRobot/cron-job.org to keep the free tier warm during evaluation.

---

## Automated Evaluation Contract

### 1. Create a Fresh Test Token (`POST /api/eval/token`)

```bash
curl -X POST http://127.0.0.1:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
```

Returns:
```json
{
  "token": "twg_...",
  "user_id": "...",
  "profile": {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}
}
```

### 2. Connect to `/mcp` (Streamable HTTP)

Use `Authorization: Bearer <token>` on every request to `/mcp`.

**Exposed Tools (8):**
- `search_restaurants` — filters by city, cuisine, query, max_price, min_rating, max_eta_mins, spice_min/max, open_only
- `get_menu` — returns dishes for a restaurant ID (e.g., `R001`) with per-user safety flags
- `add_to_cart` — hard-blocks closed restaurants (`R013` etc.), diet violations, and user allergens
- `view_cart` — live cart, subtotal, delivery fee, total, ETA, budget comparison
- `preview_order` — re-runs all guardrails and issues a single-use, 5-minute expiring `confirmation_id`
- `place_order` — requires valid `confirmation_id` (plus `confirm_high_value=true` above ₹2,000)
- `track_order` — returns status & timeline (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`)
- `cancel_order` — cancels while `PLACED` or `ACCEPTED`

---

## Local Quickstart

### Backend (FastAPI + MCP)
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate      # Windows
pip install -r requirements.txt
cp .env.example .env        # Set GEMINI_API_KEY (and optional Postgres DATABASE_URL)
uvicorn app.main:app --reload --port 8000
```
The backend auto-creates tables and idempotently seeds all **120 restaurants (`R001`–`R120`)** and **3,000 dishes (`D0001`–`D3000`)** on startup.

### Frontend (Next.js)
```bash
cd frontend
npm install
cp .env.local.example .env.local
npm run dev
```
Open `http://localhost:3000`.

### Run Tests
```bash
cd backend
pytest -v
```

### Run End-to-End Evals (M6)
```bash
python evals/run_evals.py --base-url http://127.0.0.1:8000 --limit 40
```

---

## Connecting from Claude Desktop / Cursor / MCP Inspector

1. Get a bearer token from `POST /api/eval/token`.
2. In **MCP Inspector**:
   - Transport: **Streamable HTTP**
   - URL: `https://<your-live-backend>/mcp`
   - Header: `Authorization: Bearer <token>`

---

## Eval Results (M6)

Run end-to-end against `POST /api/eval/token`, Streamable HTTP `/mcp/`, and Gemini (`evals/run_evals.py --limit 40`).

| Run | Intents | Passed | Task Success | Constraint Violations | Avg Tool Calls | Avg Latency | p50 | p95 | Est. Cost |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Baseline** (`2026-12-24`) | 40 | 21 | 52.5% | 23* | 1.27 | 5,247.8 ms | 5,288 ms | 8,597 ms | ~$0.02 |
| **Post-Fix** (`2026-12-25`, `--delay 3`) | 40 | **40** | **100.0%** | **0** | **2.05** | 8,013.8 ms | 7,303 ms | 16,018 ms | ~$0.02 |

*\*Saved report: `evals/results/eval_20261225_162037.json`.*

### What Failed & What We Changed (Walkthrough Notes)
1. **Baseline eval failure (`21/40 → 40/40`):** All 19 failures returned `models/g is not found` during free-tier 429/503 fallback. Root cause: a 1-character Python bug in `backend/app/agent/chat.py` — `_FALLBACK_MODELS = ("gemini-3.5-flash")` without a trailing comma iterated character-by-character starting at `'g'`. Adding the trailing comma (`("gemini-3.5-flash",)`) and `--delay 3` pushed task success to **40/40 (100.0%)** with **0 constraint violations**.
2. **Same-turn `preview_order` + `place_order` bug:** During live UI testing, Gemini occasionally called both tools in a single turn. Fixed in code (`CONFIRMATION_WAIT_REQUIRED` guard in `chat.py`) and passed the active `OrderConfirmation` across turns so users must always explicitly confirm before ordering.
3. **Empty reply after `max_steps` retry loop:** Ambiguous/no-match searches (e.g., `"soup"`) could exhaust `max_steps = 8` without a final text reply. Fixed with a hard text-only fallback call and a prompt rule to stop retrying after 2 empty searches.

---

## Bonus Features
- **Hinglish ordering:** Understands & replies naturally in Hinglish (*"kuch spicy veg dikhao ₹300 ke andar, peanut mat daalna"*, *"isko do kar do"*, *"haan order place kar do"*).
- **Voice ordering:** Browser Web Speech API microphone input (`en-IN` / `hi-IN`) + optional spoken replies (`speechSynthesis`).
- **Time-of-day & weather-aware suggestions:** Live Open-Meteo weather (10-min cached, no API key, graceful fallback) + IST meal slot picks filtered through `check_dish_for_user()` so zero allergens/closed restaurants are ever suggested (`GET /api/suggestions`).
- **Preference memory:** Suggests past favorite restaurants from previous orders.

See [ARCHITECTURE.md](./ARCHITECTURE.md) for the full design diagram, confirmation flow, and prompt-injection threat model.

---

## Feature Status

| Requirement | Status |
|---|---|
| **M1** Auth & profile (`signup`/`login`, diet, allergens, budget, isolation) | ✅ Done |
| **M2** Commerce API (filters, Haversine ETA, closed-restaurant rules, lifecycle simulator) | ✅ Done |
| **M3** Remote MCP server (`/mcp/`, 8 typed tools, Bearer auth, single-use `confirmation_id`) | ✅ Done |
| **M4** Genie web agent (multi-turn, 1 clarifying question, 2-step preview → confirm) | ✅ Done |
| **M5** Guardrails in code (allergens, diet, `>₹2,000` re-confirm, prompt-injection defense) | ✅ Done |
| **M6** Evals (40/40 = 100%, 0 constraint violations, before/after in README) | ✅ Done |
| **G1** Streaming replies + readable MCP tool-call trace | ✅ Done |
| **G2** Preference memory from past orders | ✅ Done |
| **G3** Live SSE order status tracking | ✅ Done |
| **Bonus:** Hinglish support | ✅ Done |
| **Bonus:** Voice ordering (Web Speech API STT + TTS) | ✅ Done |
| **Bonus:** Live IST time-of-day & Open-Meteo weather suggestions | ✅ Done |
| **Bonus:** Group orders (shared cart link) | ⬜ Not built |

### Test Logins / Tokens
- **Automated evals / MCP clients:** Call `POST /api/eval/token` with any `{"diet", "allergens", "city", "budget"}` JSON to mint a fresh user + Bearer token.
- **Web UI:** Sign up directly on `/login` with any email & password (6+ chars) and choose your city, diet, allergens, and budget.

---

## AI Usage Log
- Built solo using Antigravity / AI coding assistance for scaffolding, refactoring, test generation, and debugging (`mcp 2.x` `MCPServer` migration, Host header `421` fix, `_FALLBACK_MODELS` tuple comma bug, and same-turn confirmation guard).
- Every component, guardrail invariant, eval script, and deployment config was manually reviewed, tested (`pytest` 10/10, `next build`, MCP Inspector, 40-intent eval run), and verified live.

