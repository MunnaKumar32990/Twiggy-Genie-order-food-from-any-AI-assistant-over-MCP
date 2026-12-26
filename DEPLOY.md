# Deployment Guide — Twiggy Genie

## Fresh-Repo Checklist (India AI Open Round 2)
- [ ] Create a **new public GitHub repository** created after the Round 2 brief unlocked.
- [ ] Verify `.env` is **NOT** committed (`git status` must never show `.env`, `*.db`, or API keys).
- [ ] Keep `data/twiggy_genie_v1/` and `evals/results/` committed so evaluators can reproduce seeding & inspect honest eval outputs.
- [ ] Rotate `SECRET_KEY` and any database passwords before public deployment.

## 1. Database (Neon PostgreSQL)
Create a Neon project and set `DATABASE_URL` in `.env` (never commit `.env`):
```env
DATABASE_URL=postgresql+psycopg2://<user>:<password>@<host>/<db>?sslmode=require
```
`app/db.py` automatically normalizes `postgres://` and `postgresql://` to `postgresql+psycopg2://`.

Seed idempotently (120 restaurants, 3,000 dishes, sanitizing 8 prompt injections):
```bash
cd backend
.venv\Scripts\python.exe -m app.seed
```

## 2. Local Development

### Backend & MCP Server (port 8000)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
- Health check: `http://localhost:8000/health`
- Eval token endpoint: `POST http://localhost:8000/api/eval/token`
- Remote MCP endpoint: `http://localhost:8000/mcp` (Streamable HTTP, Bearer auth)

### Frontend — Genie Web Agent (port 5173)
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

## 3. Hosted Deployment (Render / Railway / Fly.io + Vercel)

### Backend + MCP Server (Render / Railway)
- **Root directory**: `backend`
- **Build command**: `pip install -r requirements.txt`
- **Start command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- **Environment variables**:
  - `DATABASE_URL` (your Neon / Supabase Postgres connection string)
  - `SECRET_KEY` (strong random secret)
  - `CORS_ORIGINS` (your deployed frontend URL, e.g. `https://twiggy-genie.vercel.app`)
  - `DATASET_DIR=../data/twiggy_genie_v1` (or leave default to auto-download from CloudFront if missing)
  - `AUTO_SEED=true`
  - Optional LLM key: `GEMINI_API_KEY` / `GROQ_API_KEY` / `OPENROUTER_API_KEY` and `LLM_PROVIDER=auto`

### Frontend (Vercel / Netlify)
- **Root directory**: `frontend`
- **Build command**: `npm run build`
- **Output directory**: `dist`
- **Environment variable**: `VITE_API_BASE=https://<your-backend-host>`

## 4. Docker Compose (All-in-One Local Postgres)
```bash
docker compose up --build
```
