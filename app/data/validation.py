from __future__ import annotations

from app.settings import get_settings

SETTINGS = get_settings()


def build_data_status_summary() -> dict:
    required = [
        SETTINGS.aliases_csv,
        SETTINGS.zones_csv,
        SETTINGS.tariffs_csv,
        SETTINGS.couriers_csv,
        SETTINGS.transportistas_csv,
        SETTINGS.routing_rules_csv,
        SETTINGS.config_json,
        SETTINGS.cod_cities_csv,
    ]
    optional = [
        SETTINGS.tenants_csv,
        SETTINGS.ally_points_csv,
        SETTINGS.hubs_csv,
        SETTINGS.transportistas_carga_csv,
        SETTINGS.camiones_carga_csv,
        SETTINGS.tarifas_carga_mudanza_csv,
    ]
    missing = [str(p.name) for p in required if not p.exists()]
    missing_optional = [str(p.name) for p in optional if not p.exists()]
    return {
        'ok': not missing,
        'missing': missing,
        'missing_optional': missing_optional,
    }
