"""聚合 HTTP 路由，统一挂在 `/api` 下（04 §1）。"""

from fastapi import APIRouter

from config.basicSettings import API_PREFIX
from main.api import auth, groups, health, history, rooms, rules, skins

api_router = APIRouter(prefix=API_PREFIX)
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(groups.router)
api_router.include_router(rules.router)
api_router.include_router(rooms.router)
api_router.include_router(history.router)
api_router.include_router(skins.router)
