from __future__ import annotations

from typing import Any

from app.data.loaders import load_camiones_carga, load_tarifas_carga_mudanza, load_transportistas_carga
from app.storage.transport_ops_store import get_transport_request
from app.utils.ids import new_movement_id


def _txt(value: Any) -> str:
    return '' if value is None else str(value).strip()


def _txt_upper(value: Any) -> str:
    return _txt(value).upper()


def _float(value: Any, default: float = 0.0) -> float:
    try:
        if value in (None, ''):
            return default
        return float(value)
    except Exception:
        return default


def _int(value: Any, default: int = 0) -> int:
    try:
        if value in (None, ''):
            return default
        return int(float(value))
    except Exception:
        return default


def _is_active(value: Any) -> bool:
    return _txt_upper(value) in {'SI', 'SÍ', 'YES', 'TRUE', '1', 'ACTIVO'} or value is True


def _coverage_match(scope: str, city: str) -> bool:
    scope_u = _txt_upper(scope)
    city_u = _txt_upper(city)
    if not scope_u or scope_u in {'*', 'TODO EL PAIS', 'TODO EL PAÍS', 'NACIONAL', 'TODAS'}:
        return True
    return scope_u == city_u


def _pick_tariff(tarifa_id: str | None, tipo_servicio: str, origen_ciudad: str, destino_ciudad: str, tipo_camion: str) -> dict[str, Any] | None:
    tariffs = load_tarifas_carga_mudanza()
    tarifa_id_u = _txt_upper(tarifa_id)
    if tarifa_id_u:
        for row in tariffs:
            if _txt_upper(row.get('tarifa_id')) == tarifa_id_u:
                return row
    tipo_servicio_u = _txt_upper(tipo_servicio)
    tipo_camion_u = _txt_upper(tipo_camion)
    candidates: list[tuple[int, dict[str, Any]]] = []
    for row in tariffs:
        if not _is_active(row.get('activo') or 'SI'):
            continue
        row_tipo = _txt_upper(row.get('tipo_servicio'))
        if row_tipo and row_tipo not in {tipo_servicio_u, '*', 'TODOS'}:
            continue
        if not _coverage_match(row.get('cobertura_origen'), origen_ciudad):
            continue
        if not _coverage_match(row.get('cobertura_destino'), destino_ciudad):
            continue
        row_camion = _txt_upper(row.get('tipo_camion'))
        if row_camion and row_camion not in {tipo_camion_u, '*', 'TODOS'}:
            continue
        priority = _int(row.get('prioridad') or 999, 999)
        candidates.append((priority, row))
    candidates.sort(key=lambda item: item[0])
    return candidates[0][1] if candidates else None


def transport_catalog() -> dict[str, Any]:
    transportistas = load_transportistas_carga()
    camiones = load_camiones_carga()
    tarifas = load_tarifas_carga_mudanza()
    service_types = sorted({
        _txt(row.get('tipo_servicio')) for row in tarifas if _txt(row.get('tipo_servicio'))
    })
    truck_types = sorted({
        _txt(row.get('tipo_camion')) for row in tarifas if _txt(row.get('tipo_camion'))
    } | {
        _txt(row.get('tipo_camion')) for row in camiones if _txt(row.get('tipo_camion'))
    })
    cities = sorted({
        _txt(row.get('cobertura_origen')) for row in tarifas if _txt(row.get('cobertura_origen')) and _txt_upper(row.get('cobertura_origen')) not in {'TODO EL PAIS', 'TODO EL PAÍS', 'NACIONAL'}
    } | {
        _txt(row.get('cobertura_destino')) for row in tarifas if _txt(row.get('cobertura_destino')) and _txt_upper(row.get('cobertura_destino')) not in {'TODO EL PAIS', 'TODO EL PAÍS', 'NACIONAL'}
    })
    return {
        'service_types': service_types,
        'truck_types': truck_types,
        'cities': cities,
        'transportistas': transportistas,
        'camiones': camiones,
        'tarifas': tarifas,
    }


def build_transport_quote(payload: dict[str, Any]) -> dict[str, Any]:
    tarifa_id = _txt(payload.get('tarifa_id'))
    tipo_servicio = _txt(payload.get('tipo_servicio') or payload.get('service_type') or 'carga_pesada')
    tipo_camion = _txt(payload.get('tipo_camion') or payload.get('truck_type') or payload.get('tipo_camion_sugerido'))
    origen_ciudad = _txt(payload.get('origen_ciudad'))
    destino_ciudad = _txt(payload.get('destino_ciudad'))
    km_estimados = _float(payload.get('km_estimados'))
    ayudantes = _int(payload.get('ayudantes') if payload.get('ayudantes') not in (None, '') else payload.get('ayudantes_requeridos'))
    piso_origen = _int(payload.get('piso_origen'))
    piso_destino = _int(payload.get('piso_destino'))
    horas_espera = _float(payload.get('horas_espera'))

    tariff = _pick_tariff(tarifa_id, tipo_servicio, origen_ciudad, destino_ciudad, tipo_camion)
    if not tariff:
        return {
            'ok': False,
            'message': 'No encontré una tarifa activa para esta combinación. Queda para revisión manual.',
            'estado_cotizacion': 'REVISION_MANUAL',
            'tarifa_id': tarifa_id,
            'tipo_servicio': tipo_servicio,
            'tipo_camion': tipo_camion,
            'origen_ciudad': origen_ciudad,
            'destino_ciudad': destino_ciudad,
            'km_estimados': km_estimados,
            'ayudantes': ayudantes,
            'base_RD$': 0,
            'tarifa_km_RD$': 0,
            'subtotal_km_RD$': 0,
            'piso_origen': piso_origen,
            'piso_destino': piso_destino,
            'fee_pisos_RD$': 0,
            'horas_espera': horas_espera,
            'fee_espera_RD$': 0,
            'fee_ayudantes_RD$': 0,
            'minimo_RD$': 0,
            'total_estimado_RD$': 0,
            'tariff_row': None,
        }

    base = _float(tariff.get('base_RD$'))
    tarifa_km = _float(tariff.get('tarifa_km_RD$'))
    subtotal_km = km_estimados * tarifa_km
    tarifa_piso = _float(tariff.get('tarifa_piso_RD$'))
    fee_pisos = (piso_origen + piso_destino) * tarifa_piso
    tarifa_espera = _float(tariff.get('tarifa_hora_espera_RD$'))
    fee_espera = horas_espera * tarifa_espera
    ayudantes_incluidos = _int(tariff.get('ayudantes_incluidos'))
    tarifa_ayudante = _float(tariff.get('tarifa_ayudante_extra_RD$'))
    fee_ayudantes = max(0, ayudantes - ayudantes_incluidos) * tarifa_ayudante
    minimo = _float(tariff.get('minimo_RD$'))
    total = max(minimo, base + subtotal_km + fee_pisos + fee_espera + fee_ayudantes)

    return {
        'ok': True,
        'message': 'Cotización estimada generada.',
        'estado_cotizacion': 'ESTIMADA',
        'tarifa_id': _txt(tariff.get('tarifa_id')),
        'tipo_servicio': _txt(tariff.get('tipo_servicio') or tipo_servicio),
        'tipo_camion': _txt(tariff.get('tipo_camion') or tipo_camion),
        'origen_ciudad': origen_ciudad,
        'destino_ciudad': destino_ciudad,
        'km_estimados': km_estimados,
        'ayudantes': ayudantes,
        'base_RD$': round(base, 2),
        'tarifa_km_RD$': round(tarifa_km, 2),
        'subtotal_km_RD$': round(subtotal_km, 2),
        'piso_origen': piso_origen,
        'piso_destino': piso_destino,
        'fee_pisos_RD$': round(fee_pisos, 2),
        'horas_espera': horas_espera,
        'fee_espera_RD$': round(fee_espera, 2),
        'fee_ayudantes_RD$': round(fee_ayudantes, 2),
        'minimo_RD$': round(minimo, 2),
        'total_estimado_RD$': round(total, 2),
        'tariff_row': tariff,
    }


def build_transport_quote_from_request(solicitud_id: str, overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    request = get_transport_request(solicitud_id)
    if not request:
        raise ValueError('Solicitud no encontrada')
    payload = {
        'tarifa_id': (overrides or {}).get('tarifa_id') or request.get('tarifa_id'),
        'tipo_servicio': (overrides or {}).get('tipo_servicio') or request.get('tipo_servicio'),
        'tipo_camion': (overrides or {}).get('tipo_camion') or request.get('tipo_camion_sugerido'),
        'origen_ciudad': (overrides or {}).get('origen_ciudad') or request.get('origen_ciudad'),
        'destino_ciudad': (overrides or {}).get('destino_ciudad') or request.get('destino_ciudad'),
        'km_estimados': (overrides or {}).get('km_estimados') or request.get('km_estimados'),
        'ayudantes': (overrides or {}).get('ayudantes') or request.get('ayudantes_requeridos'),
        'piso_origen': (overrides or {}).get('piso_origen') or request.get('piso_origen'),
        'piso_destino': (overrides or {}).get('piso_destino') or request.get('piso_destino'),
        'horas_espera': (overrides or {}).get('horas_espera') or request.get('horas_espera'),
    }
    quote = build_transport_quote(payload)
    quote['solicitud'] = request
    return quote


def default_cargo_movement_row(orden_carga_id: str, estado_anterior: str, estado_nuevo: str, transportista_carga_id: str = '', camion_id: str = '', usuario: str = '', observacion: str = '') -> dict[str, Any]:
    return {
        'mov_carga_id': new_movement_id('MCG'),
        'orden_carga_id': orden_carga_id,
        'estado_anterior': estado_anterior,
        'estado_nuevo': estado_nuevo,
        'transportista_carga_id': transportista_carga_id,
        'camion_id': camion_id,
        'usuario': usuario,
        'evidencia_url': '',
        'observacion': observacion,
    }
