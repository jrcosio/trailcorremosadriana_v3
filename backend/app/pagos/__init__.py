"""Pagos con Stripe alojado (feature 015, research R2).

`pasarela_de(ajustes)` devuelve la implementación real o lanza `PasarelaNoDisponible` sin
configuración. `obtener_pasarela(request)` es la dependencia de FastAPI de las rutas: sin
configuración devuelve `None`, para que cada ruta responda lo suyo (409 «indisponible» al
iniciar, 503 en el aviso, el estado guardado en la consulta).

Ninguna variable ni opción elige otra implementación: el doble de las pruebas vive en
`tests/pasarela_simulada.py`, fuera de `app`, y solo entra por `app.dependency_overrides`
(FR-052).
"""

from __future__ import annotations

from fastapi import Request

from app.core.config import Settings
from app.pagos.pasarela import Pasarela, PasarelaNoDisponible


def pasarela_de(ajustes: Settings) -> Pasarela:
    if not ajustes.pagos_configurados:
        raise PasarelaNoDisponible("Los pagos no están configurados.")
    # Importación diferida: el SDK solo se carga cuando hay credenciales.
    from app.pagos.stripe import PasarelaStripe

    return PasarelaStripe(ajustes)


def obtener_pasarela(request: Request) -> Pasarela | None:
    try:
        return pasarela_de(request.app.state.settings)
    except PasarelaNoDisponible:
        return None
