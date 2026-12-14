"""Public V2 HTTP adapter package."""
from fastapi import APIRouter
from app.v2.api.health import router as health_router

router = APIRouter()
router.include_router(health_router)
