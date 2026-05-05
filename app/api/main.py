from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routers import chat, lessons, projects, settings, workspace
from app.core.database import init_db

init_db()

app = FastAPI(title="AI Research Assistant API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat.router, prefix="/api")
app.include_router(lessons.router, prefix="/api")
app.include_router(projects.router, prefix="/api")
app.include_router(workspace.router, prefix="/api")
app.include_router(settings.router, prefix="/api")


@app.get("/api/health")
async def health() -> dict:
    return {"status": "ok"}
