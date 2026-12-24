"""Filtros de los registros de la aplicación.

Feature 014 (research R10, FR-029): el código del carnet viaja en la URL del QR y uvicorn
escribe cada petición en su registro de acceso (`"GET /api/area/verificar/<token> HTTP/1.1"`).
`OcultarTokens` sustituye lo que sigue a `/verificar/` por `…` antes de formatear la línea, así
que el código nunca llega a un registro. Caddy no tiene registro de acceso (feature 013).

Feature 017 (research R19, FR-042): lo mismo con el texto que se busca en el panel (`?q=…`), que
suele ser un nombre o una dirección de correo.

Feature 024 (FR-037): y con el código del enlace de baja (`?token=…`), que no caduca.
"""

import logging
import re

_TOKEN_EN_RUTA = re.compile(r"(/verificar/)[^\s\"]+")
_PARAMETRO = re.compile(r"([?&](?:q|token)=)[^&\s\"]+")
OCULTO = "…"


def ocultar(texto: str) -> str:
    texto = _TOKEN_EN_RUTA.sub(rf"\g<1>{OCULTO}", texto)
    return _PARAMETRO.sub(rf"\g<1>{OCULTO}", texto)


class OcultarTokens(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(ocultar(a) if isinstance(a, str) else a for a in record.args)
        elif isinstance(record.args, dict):
            record.args = {
                k: ocultar(v) if isinstance(v, str) else v for k, v in record.args.items()
            }
        if isinstance(record.msg, str):
            record.msg = ocultar(record.msg)
        return True


def instalar() -> None:
    """Añade el filtro al registro de acceso de uvicorn una sola vez (se llama al crear la app)."""
    acceso = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, OcultarTokens) for f in acceso.filters):
        acceso.addFilter(OcultarTokens())
