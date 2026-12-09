"""Collects every router under the versioned `/v1` prefix."""

from fastapi import APIRouter

from app.api import auth, completions, files, goals, health, teams

api_router = APIRouter(prefix="/v1")
for module in (health, auth, teams, goals, completions, files):
    api_router.include_router(module.router)
