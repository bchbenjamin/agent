"""Health check route."""
from fastapi import APIRouter
from typing import Dict

router = APIRouter()

@router.get("/health")
def health() -> Dict[str, str]:
    return {
        "status": "ok",
        "product": "coneale",
        "service": "personal-ai-api",
        "version": "0.2.0",
    }
