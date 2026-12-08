"""Version 1 API router. Every state-changing route is CSRF-protected; every request marks site activity."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.v1 import auth, contact, daily, games, matchmaking, rooms, users
from app.security.deps import csrf_protect
from app.services.activity import mark_site_activity

api_router = APIRouter(dependencies=[Depends(csrf_protect), Depends(mark_site_activity)])
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(daily.router)
api_router.include_router(rooms.router)
api_router.include_router(games.router)
api_router.include_router(matchmaking.router)
api_router.include_router(contact.router)
