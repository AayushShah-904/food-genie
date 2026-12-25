"""Twiggy Genie FastAPI entrypoint: Commerce REST API + Streamable HTTP MCP Server + Simulator."""

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from mcp.server.transport_security import TransportSecuritySettings

from app.config import settings
from app.db.seed import seed_database
from app.db.session import init_db
from app.mcp_server.auth import MCPBearerAuthMiddleware
from app.mcp_server.server import mcp
from app.routers import auth, chat, commerce, eval as eval_router, suggestions
from app.services.simulator import run_order_simulator_loop


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    seed_database()

    stop_event = asyncio.Event()
    sim_task = asyncio.create_task(run_order_simulator_loop(stop_event))

    async with mcp.session_manager.run():
        try:
            yield
        finally:
            stop_event.set()
            sim_task.cancel()
            try:
                await sim_task
            except asyncio.CancelledError:
                pass


app = FastAPI(
    title="Twiggy Genie API & MCP Server",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root():
    return {
        "service": "Twiggy Genie API & MCP Server",
        "status": "ok",
        "docs": "/docs",
        "health": "/health",
        "mcp_endpoint": "/mcp/",
        "eval_token_endpoint": "/api/eval/token",
        "suggestions_endpoint": "/api/suggestions",
    }


@app.get("/health")
def health_check():
    return {
        "status": "ok",
        "service": "twiggy-genie",
        "mcp_endpoint": "/mcp",
        "eval_token_endpoint": "/api/eval/token",
    }


app.include_router(eval_router.router)
app.include_router(auth.router)
app.include_router(commerce.router)
app.include_router(suggestions.router)
app.include_router(chat.router)

# Mount remote Streamable HTTP MCP server at /mcp with per-user Bearer auth.
# Disable localhost-only Host header lock so deployed domains (Render/Railway) work with Bearer auth.
_mcp_starlette_app = mcp.streamable_http_app(
    streamable_http_path="/",
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)
mcp_asgi_app = MCPBearerAuthMiddleware(_mcp_starlette_app)
app.mount("/mcp", mcp_asgi_app)
