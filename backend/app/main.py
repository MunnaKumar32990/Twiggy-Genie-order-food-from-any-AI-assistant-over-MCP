from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.db import SessionLocal, init_db
from app.mcp_server import get_mcp_asgi_app, mcp
from app.models import Restaurant
from app.routers import agent as agent_router
from app.routers import auth as auth_router
from app.routers import commerce as commerce_router
from app.routers import group as group_router
from app.seed import seed_database


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    if settings.auto_seed:
        with SessionLocal() as db:
            if db.query(Restaurant).count() < 120:
                seed_database(db)
    async with mcp.session_manager.run():
        yield


app = FastAPI(
    title="Twiggy Genie API & MCP Server",
    description="India AI Open Round 2 — Order food from any AI assistant over MCP.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router.router)
app.include_router(commerce_router.router)
app.include_router(agent_router.router)
app.include_router(group_router.router)

# Mount remote Streamable HTTP MCP Server at /mcp with per-user Bearer auth
app.mount("/mcp", get_mcp_asgi_app())


@app.get("/health")
def health():
    with SessionLocal() as db:
        restaurants = db.query(Restaurant).count()
    return {
        "status": "ok",
        "service": "twiggy-genie",
        "restaurants_seeded": restaurants,
        "mcp_endpoint": "/mcp",
        "eval_token_endpoint": "/api/eval/token",
    }
