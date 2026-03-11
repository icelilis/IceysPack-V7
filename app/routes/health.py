from __future__ import annotations

from fastapi import APIRouter

from app.data.validation import build_data_status_summary
from app.settings import get_settings

router = APIRouter()
SETTINGS = get_settings()


@router.get('/health')
def health() -> dict:
    return {
        'ok': True,
        'provider': SETTINGS.messaging_provider,
        'auto_dispatch_on_create': SETTINGS.auto_dispatch_on_create,
        'origins': SETTINGS.allowed_origins,
        'data': build_data_status_summary(),
    }
