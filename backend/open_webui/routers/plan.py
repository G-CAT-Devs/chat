import asyncio
import copy
import logging
import time

import requests
from fastapi import APIRouter, Depends
from open_webui.env import (
    GCAT_INTERNAL_API_SECRET,
    GCAT_PANEL_INTERNAL_URL,
    GCAT_PLAN_ENABLED,
)
from open_webui.utils.auth import get_verified_user

log = logging.getLogger(__name__)

router = APIRouter()

# In-memory cache: {user_id: (payload, timestamp)}
_PLAN_CACHE = {}
CACHE_TTL_SECONDS = 30
STALE_TTL_SECONDS = 300


def _panel_config_reason() -> str | None:
    if not GCAT_PLAN_ENABLED:
        return 'disabled'
    if not GCAT_INTERNAL_API_SECRET or not GCAT_PANEL_INTERNAL_URL:
        return 'config'
    return None


def _panel_headers() -> dict:
    return {'Authorization': f'Bearer {GCAT_INTERNAL_API_SECRET}'}


def _panel_get(path: str, params: dict, timeout: float):
    """Call a Panel internal endpoint and return (payload, reason, status)."""
    url = f'{GCAT_PANEL_INTERNAL_URL.rstrip("/")}{path}'
    try:
        response = requests.get(url, headers=_panel_headers(), params=params, timeout=timeout)
    except requests.Timeout:
        return None, 'timeout', None
    except Exception as exc:
        log.warning('Panel request failed for %s: %s', path, type(exc).__name__)
        return None, 'upstream', None

    if response.status_code in (401, 403):
        return None, 'unauthorized', response.status_code
    if response.status_code != 200:
        log.warning('Panel request returned HTTP %s for %s', response.status_code, path)
        return None, 'upstream', response.status_code

    try:
        payload = response.json()
    except ValueError:
        log.warning('Panel returned invalid JSON for %s', path)
        return None, 'upstream', response.status_code

    if not isinstance(payload, dict):
        return None, 'upstream', response.status_code
    return payload, None, response.status_code


@router.get('/')
async def get_user_plan(user=Depends(get_verified_user)):
    """
    Self-scoped endpoint to fetch user's active plan, limits, and usage from Omni Panel.
    """
    reason = _panel_config_reason()
    if reason:
        if reason == 'config':
            log.warning(
                'Panel plan proxy is not configured: GCAT_INTERNAL_API_SECRET or GCAT_PANEL_INTERNAL_URL is missing'
            )
        return {'available': False, 'reason': reason}

    user_id = str(user.id)
    now = time.time()
    cached = _PLAN_CACHE.get(user_id)
    if cached and now - cached[1] < CACHE_TTL_SECONDS:
        return cached[0]

    params = {
        'owui_user_id': user_id,
        'email': user.email if hasattr(user, 'email') else '',
    }
    try:
        payload, reason, _status = await asyncio.to_thread(
            _panel_get, '/api/internal/v1/entitlement', params, 2.0
        )
    except Exception as exc:
        log.warning('Plan entitlement lookup failed: %s', type(exc).__name__)
        payload, reason = None, 'upstream'

    if payload is not None:
        # An unavailable payload (for example user_not_found) is not cached so a
        # newly linked account becomes visible on the next retry.
        if payload.get('available', True):
            _PLAN_CACHE[user_id] = (payload, now)
        return payload

    log.warning('Plan entitlement lookup failed: reason=%s', reason)
    if cached and now - cached[1] < STALE_TTL_SECONDS:
        stale_payload = copy.deepcopy(cached[0])
        stale_payload['stale'] = True
        return stale_payload
    return {'available': False, 'reason': reason or 'upstream'}


@router.get('/history')
async def get_user_payment_history(user=Depends(get_verified_user)):
    """
    Self-scoped payment history proxy for the user.
    """
    reason = _panel_config_reason()
    if reason:
        if reason == 'config':
            log.warning(
                'Panel history proxy is not configured: GCAT_INTERNAL_API_SECRET or GCAT_PANEL_INTERNAL_URL is missing'
            )
        return {'items': [], 'total': 0, 'reason': reason}

    params = {
        'owui_user_id': str(user.id),
        'email': user.email if hasattr(user, 'email') else '',
    }
    try:
        payload, reason, _status = await asyncio.to_thread(
            _panel_get, '/api/internal/v1/history', params, 3.0
        )
    except Exception as exc:
        log.warning('Plan history lookup failed: %s', type(exc).__name__)
        payload, reason = None, 'upstream'

    if payload is not None:
        return payload
    log.warning('Plan history lookup failed: reason=%s', reason)
    return {'items': [], 'total': 0, 'reason': reason or 'upstream'}


@router.get('/admin/plans')
async def get_admin_subscription_plans(admin=Depends(get_verified_user)):
    """
    Admin-only endpoint to get all subscription plans from Omni panel.
    """
    if admin.role != 'admin':
        return {'error': 'Forbidden'}

    reason = _panel_config_reason()
    if reason:
        return {'error': reason, 'plans': []}
    try:
        payload, reason, _status = await asyncio.to_thread(
            _panel_get, '/api/internal/v1/plans', {}, 3.0
        )
    except Exception as exc:
        log.warning('Admin plans lookup failed: %s', type(exc).__name__)
        payload, reason = None, 'upstream'
    if payload is None:
        log.warning('Admin plans lookup failed: reason=%s', reason)
        return {'error': reason or 'upstream', 'plans': []}
    return payload


@router.post('/admin/plans')
async def save_admin_subscription_plan(payload: dict, admin=Depends(get_verified_user)):
    """
    Admin-only endpoint to save or update subscription plan.
    """
    if admin.role != 'admin':
        return {'error': 'Forbidden'}

    reason = _panel_config_reason()
    if reason:
        return {'error': reason}
    url = f'{GCAT_PANEL_INTERNAL_URL.rstrip("/")}/api/internal/v1/plans'
    try:
        res = await asyncio.to_thread(
            requests.post, url, json=payload, headers=_panel_headers(), timeout=3.0
        )
        if res.status_code in (401, 403):
            return {'error': 'unauthorized'}
        return res.json()
    except Exception as exc:
        log.warning('Admin plan save failed: %s', type(exc).__name__)
        return {'error': 'upstream'}


@router.delete('/admin/plans/{plan_id}')
async def delete_admin_subscription_plan(plan_id: str, admin=Depends(get_verified_user)):
    """
    Admin-only endpoint to delete a subscription plan.
    """
    if admin.role != 'admin':
        return {'error': 'Forbidden'}

    reason = _panel_config_reason()
    if reason:
        return {'error': reason}
    url = f'{GCAT_PANEL_INTERNAL_URL.rstrip("/")}/api/internal/v1/plans/{plan_id}'
    try:
        res = await asyncio.to_thread(
            requests.delete, url, headers=_panel_headers(), timeout=3.0
        )
        if res.status_code in (401, 403):
            return {'error': 'unauthorized'}
        return res.json()
    except Exception as exc:
        log.warning('Admin plan delete failed: %s', type(exc).__name__)
        return {'error': 'upstream'}
