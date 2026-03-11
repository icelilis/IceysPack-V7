from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse

from app.core.courier_commands import handle_courier_command
from app.core.intake_flow import handle_customer_message
from app.models import GenericInboundMessage
from app.services.message_gateway import send_message
from app.storage.chat_log_store import append_chat_log
from app.services.meta_webhook_service import (
    extract_messages,
    is_duplicate_message,
    log_raw_payload,
    mark_processed_message,
    process_statuses,
    verify_meta_webhook,
    verify_signature,
)

router = APIRouter(tags=['messages'])
api_router = APIRouter(prefix='/api/messages', tags=['messages'])


@api_router.post('/inbound')
def inbound_message(payload: GenericInboundMessage) -> dict:
    append_chat_log(payload.from_number, 'user', payload.body, channel=str(payload.metadata.get('channel') or 'API_INBOUND'), metadata=payload.metadata)
    handled, reply = handle_courier_command(payload.from_number, payload.body)
    if handled:
        return {'reply': reply, 'kind': 'courier_command'}

    reply = handle_customer_message(payload.from_number, payload.body, metadata=payload.metadata)
    return {'reply': reply, 'kind': 'customer_flow'}


@router.get('/webhook/meta/whatsapp', response_class=PlainTextResponse)
def verify_webhook(
    hub_mode: str | None = Query(default=None, alias='hub.mode'),
    hub_verify_token: str | None = Query(default=None, alias='hub.verify_token'),
    hub_challenge: str | None = Query(default=None, alias='hub.challenge'),
) -> PlainTextResponse:
    ok, text = verify_meta_webhook(hub_mode, hub_verify_token, hub_challenge)
    if not ok:
        raise HTTPException(status_code=403, detail=text)
    return PlainTextResponse(text)


@router.post('/webhook/meta/whatsapp')
async def receive_meta_webhook(request: Request) -> dict:
    raw_body = await request.body()
    signature = request.headers.get('X-Hub-Signature-256')
    if not verify_signature(raw_body, signature):
        raise HTTPException(status_code=403, detail='Invalid signature')
    payload = json.loads(raw_body.decode('utf-8') or '{}')
    log_raw_payload(payload)

    processed_messages = 0
    sent_replies = 0
    skipped_duplicates = 0
    for msg in extract_messages(payload):
        message_id = msg.get('message_id') or ''
        if message_id and is_duplicate_message(message_id):
            skipped_duplicates += 1
            continue

        if msg.get('type') not in {'text', 'location', 'button', 'interactive'} and not msg.get('body'):
            reply = 'Por ahora solo puedo procesar texto o ubicaciones simples. Envíame los sectores de recogida y entrega por escrito.'
            send_message(msg['from_number'], reply, metadata={'kind': 'unsupported_message', 'message_id': message_id})
            sent_replies += 1
            processed_messages += 1
            if message_id:
                mark_processed_message(message_id)
            continue

        append_chat_log(msg['from_number'], 'user', msg.get('body') or '', channel='WHATSAPP_META', metadata={'message_id': message_id, 'type': msg.get('type'), **(msg.get('extra') or {})})
        handled, reply = handle_courier_command(msg['from_number'], msg.get('body') or '')
        if not handled:
            reply = handle_customer_message(
                msg['from_number'],
                msg.get('body') or '',
                metadata={
                    'profile_name': msg.get('profile_name', ''),
                    'message_id': message_id,
                    'channel': 'WHATSAPP_META',
                    **(msg.get('extra') or {}),
                },
            )
        if reply:
            send_message(msg['from_number'], reply, metadata={'kind': 'reply', 'message_id': message_id})
            sent_replies += 1
        processed_messages += 1
        if message_id:
            mark_processed_message(message_id)

    processed_statuses = process_statuses(payload)
    return {
        'ok': True,
        'processed_messages': processed_messages,
        'processed_statuses': processed_statuses,
        'sent_replies': sent_replies,
        'skipped_duplicates': skipped_duplicates,
    }
