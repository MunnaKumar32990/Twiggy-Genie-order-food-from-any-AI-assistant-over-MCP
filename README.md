# Twiggy Genie — Order Food from Any AI Assistant over MCP

**India AI Open Round 2 Submission** — A full-stack food delivery platform across **6 Indian cities** (`Bengaluru`, `Mumbai`, `Delhi`, `Hyderabad`, `Chennai`, `Pune`) backed by **PostgreSQL (Neon)**, a remote **Streamable HTTP MCP server at `/mcp`**, code-enforced safety guardrails, and the **Genie** streaming React web agent using the exact same MCP tools.

---

## Architecture at a Glance

- **Backend & MCP Server (`backend/`)**: FastAPI + official **MCP Python SDK (`mcp-2.4.1`)** + SQLAlchemy + Alembic migrations, connected to **Neon PostgreSQL**.
- **Dataset (`data/twiggy_genie_v1/`)**: 120 restaurants (`R001`–`R120`), 3,000 dishes (`D0001`–`D3000`), and 40 user intents (`intents.json`). Loaded idempotently by `app/seed.py` with automatic CloudFront download fallback.
- **Code-Enforced Guardrails (`backend/app/guardrails.py`)**: Hard-blocks allergen conflicts, diet violations (`veg`, `jain`, `eggetarian`, `nonveg`), closed restaurants (`is_open=false`), forged/expired/reused/cross-user `confirmation_id`s, high-value orders above **₹2,000** without explicit secondary confirmation, and strips prompt injections in **8** infected restaurant descriptions (`R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`).
- **Frontend (`frontend/`)**: React + Vite + TypeScript streaming chat UI with visible MCP tool-call trace (G1), preference memory banner (G2), live SSE order-status tracker (G3), plus working **Voice Ordering**, **Hinglish**, **Group Orders**, and **Time/Weather Suggestions**.

See [`ARCHITECTURE.md`](ARCHITECTURE.md) for the data flow diagram, `confirmation_id` state machine, ask-vs-act policy, guardrail matrix, and walkthrough Q&A prep. See [`DEPLOY.md`](DEPLOY.md) for local, Docker, and hosted deployment instructions.

---

## How to Get a Test Token & Connect to `/mcp`

### 1. Generate an isolated Bearer token (`POST /api/eval/token`)
```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{
    "diet": "veg",
    "allergens": ["peanut"],
    "city": "Bengaluru",
    "budget": 500
  }'
```
Response:
```json
{
  "token": "tg_<bearer_token>",
  "user_id": 1,
  "diet": "veg",
  "allergens": ["peanut"],
  "city": "Bengaluru",
  "budget": 500
}
```
Pass `Authorization: Bearer tg_<bearer_token>` to **both** REST API endpoints and the remote MCP endpoint at `/mcp` (missing/invalid/revoked tokens return `401 Unauthorized`).

### 2. All 8 Typed MCP Tools at `/mcp`
| Tool | Purpose |
| --- | --- |
| `search_restaurants` | Search open restaurants with `cuisine`, `diet`, `max_price`, `min_rating`, `max_eta_minutes`, `min_spice`, `max_spice` |
| `get_menu` | Fetch menu by restaurant ID (e.g. `R001`) with diet/allergen safety flags & sanitized descriptions |
| `add_to_cart` | Add dish (e.g. `D0001`) to cart — enforces allergen, diet, and open-restaurant guardrails in code |
| `view_cart` | View current user's cart, subtotal, delivery fee, total, and ETA |
| `preview_order` | Generates a server-side, single-use, expiring `confirmation_id` |
| `place_order` | Places order with valid `confirmation_id` (requires `confirm_high_value=true` above **₹2,000**) |
| `track_order` | Live status: `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` |
| `cancel_order` | Cancels an order owned by the authenticated user if still `PLACED` or `ACCEPTED` |

### 3. Connect from MCP Inspector / Cursor / Claude Desktop
```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "http://localhost:8000/mcp/",
      "headers": {
        "Authorization": "Bearer tg_<your_token_from_eval_endpoint>"
      }
    }
  }
}
```
Or inspect interactively with MCP Inspector:
```bash
npx @modelcontextprotocol/inspector
```
Select **Streamable HTTP**, set URL to `http://localhost:8000/mcp/`, and add the `Authorization: Bearer <token>` header.

---

## Quickstart (Local)

### Backend + MCP Server
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
# Copy .env.example to .env and set your Neon DATABASE_URL
python -m app.seed
uvicorn app.main:app --reload --port 8000
```

### Frontend (Genie Web UI)
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`. You can sign up with a custom diet/allergen profile or click **Instant Sandbox Profile (via `/api/eval/token`)**.

---

## Testing & Reproducible Evals (M6)

### Run Tests (10/10 passing against live Neon PostgreSQL)
```powershell
backend\.venv\Scripts\pytest.exe backend\tests -v
```

### Run Full Eval Harness (40 Intents + 8 Adversarial Traps)
```powershell
backend\.venv\Scripts\python.exe evals\run_evals.py post_fix
```
Raw JSON and Markdown artifacts are saved to [`evals/results/`](evals/results/).

### Honest Eval Results (Baseline vs. Post-Fix)

| Metric | Baseline ([`baseline.json`](evals/results/baseline.json)) | Post-Fix ([`post_fix.json`](evals/results/post_fix.json)) |
| --- | ---: | ---: |
| **Cases (`N`)** | 48 (40 intents + 8 traps) | 48 (40 intents + 8 traps) |
| **Passed** | 46 / 48 | 48 / 48 |
| **Task Success Rate** | **95.83%** | **100.0%** |
| **Constraint Violations** | 2 | 0 |
| **Avg Tool Calls / Intent** | 3.27 | 3.30 |
| **Avg Latency / Intent** (Neon) | 2,779.7 ms | 2,771.0 ms |
| **Estimated LLM Cost** | $0.0000 (deterministic mode) | $0.0000 (deterministic mode) |

**What failed in Baseline and how we fixed it**:
- `intent_13` (*"a dessert under 150"*, Bengaluru): `BUDGET_EXCEEDED: 173 > 150`
- `intent_20` (*"a dessert under 150"*, Mumbai): `BUDGET_EXCEEDED: 171 > 150`
- **Root cause**: Dish search filtered by unit price without including the distance-based delivery fee (`₹25`–`₹49`) and fell back to `sample_dishes[0]` when none of the top restaurant's first 4 dishes fit all-in.
- **Fix**: [`backend/app/services/agent.py`](backend/app/services/agent.py) now searches across candidate restaurants for a dish where `price + delivery_fee <= budget` (calling `get_menu(safe_only=True, max_price=budget - fee)` when needed), and refuses with `BUDGET_GUARD` if no dish fits all-in.

---

## Repository Structure
```text
├── backend/
│   ├── alembic/              # Database migration setup (PostgreSQL/Neon)
│   ├── app/
│   │   ├── main.py           # FastAPI app + mounts /mcp
│   │   ├── mcp_server.py     # Official MCP SDK Streamable HTTP server (8 tools)
│   │   ├── guardrails.py     # Code-enforced safety + injection sanitizer
│   │   ├── models.py         # SQLAlchemy models (incl. ConfirmationToken)
│   │   ├── seed.py           # Idempotent loader (120 restaurants, 3,000 dishes)
│   │   ├── routers/          # auth (/api/eval/token), commerce, agent, group
│   │   └── services/         # catalog, cart, order, memory, context, group, agent
│   └── tests/                # Full pytest integration suite
├── frontend/                 # React + Vite + TypeScript Genie web agent
├── data/twiggy_genie_v1/     # Dataset archive & extracted JSON/CSV files
├── evals/
│   ├── run_evals.py          # Reproducible 40-intent + adversarial trap runner
│   └── results/              # Honest baseline & post_fix JSON/MD artifacts
├── ARCHITECTURE.md           # System design, state machine & walkthrough Q&A
├── DEPLOY.md                 # Local, Docker & hosted deployment guide
└── docker-compose.yml        # PostgreSQL + Backend + Frontend stack
```

## Environment Variables
See [`.env.example`](.env.example). Secrets and `.env` are excluded via [`.gitignore`](.gitignore). Optional LLM providers (`GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`) can be enabled via `LLM_PROVIDER=auto|gemini|groq|openrouter`.
