from __future__ import annotations

from html import escape

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import HTMLResponse

from app.core.status_catalog import public_status_label, public_status_short, status_progress
from app.storage.events_store import list_events
from app.storage.orders_store import get_order

router = APIRouter(tags=['tracking'])


def _tracking_payload(order_id: str) -> dict:
    order = get_order(order_id)
    if not order:
        raise HTTPException(status_code=404, detail='Order not found')
    events = list_events(order_id)
    state = order.get('status')
    return {
        'order_id': order.get('order_id'),
        'tracking_code': order.get('tracking_code') or order.get('order_id'),
        'tracking_url': order.get('tracking_url') or '',
        'state': state,
        'public_status': order.get('public_status') or public_status_label(state),
        'public_status_code': order.get('public_status_code') or public_status_short(state),
        'progress_pct': order.get('progress_pct') or status_progress(state),
        'channel': order.get('transportista_name') or order.get('route_type') or 'Iceys Pack',
        'eta': order.get('eta') or '',
        'events': events,
        'order': order,
    }


@router.get('/api/tracking/{order_id}')
def api_tracking(order_id: str) -> dict:
    return _tracking_payload(order_id)


@router.get('/api/track/{order_id}')
def api_tracking_legacy(order_id: str) -> dict:
    return _tracking_payload(order_id)


@router.get('/estado', response_class=HTMLResponse)
def tracking_page(id: str = Query(...)) -> str:
    payload = _tracking_payload(id)
    order = payload['order']
    items = ''.join(
        f"<li><strong>{escape(str(e['event']))}</strong> — {escape(str(e['timestamp']))}</li>" for e in payload['events']
    ) or '<li>Sin eventos todavía.</li>'
    return f"""
    <html><body style='font-family:Arial,sans-serif;padding:24px;max-width:760px;margin:auto'>
      <h1>Estado del pedido {escape(id)}</h1>
      <p><strong>Estado actual:</strong> {escape(str(order.get('public_status') or public_status_label(order.get('status')) or ''))}</p>
      <p><strong>Código de tracking:</strong> {escape(str(order.get('tracking_code') or order.get('order_id') or ''))}</p>
      <p><strong>Recogida:</strong> {escape(str(order.get('pickup_text') or ''))}</p>
      <p><strong>Entrega:</strong> {escape(str(order.get('dropoff_text') or ''))}</p>
      <p><strong>Precio:</strong> RD$ {escape(str(order.get('price') or ''))}</p>
      <h2>Eventos</h2>
      <ul>{items}</ul>
    </body></html>
    """
