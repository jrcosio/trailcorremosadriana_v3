"""Feature 015 · Configuración de los pagos en línea (research R3, FR-047, FR-050, FR-051).

Las credenciales de estas pruebas son ficticias: solo tienen el prefijo de las de Stripe.
"""

import pytest
from pydantic import ValidationError

from app.core.config import Settings

URL = "postgresql+psycopg://trail:clave@127.0.0.1:1/trail"
PRODUCCION = {
    "database_url": URL,
    "entorno": "produccion",
    "public_origin": "https://xn--trailpeasagra-okb.com",
    "area_activa": "si",
    "correo_transporte": "smtp",
    "smtp_host": "smtp.example.test",
    "correo_remitente": "Trail Peñasagra <no-responder@example.test>",
    "condiciones_version": "2027-01",
    "carnet_secreto": "c" * 32,
}
CLAVE = "sk_test_clave_ficticia_que_no_se_imprime"
SECRETO = "whsec_secreto_ficticio_que_no_se_imprime"


# --- T006: validador de producción (FR-051) ----------------------------------------------------


@pytest.mark.parametrize(
    ("clave", "secreto", "nombrada"),
    [
        ("", SECRETO, "STRIPE_SECRET_KEY"),
        ("pk_test_publicable", SECRETO, "STRIPE_SECRET_KEY"),
        ("clave_sin_prefijo", SECRETO, "STRIPE_SECRET_KEY"),
        (CLAVE, "", "STRIPE_WEBHOOK_SECRET"),
        (CLAVE, "secreto_sin_prefijo", "STRIPE_WEBHOOK_SECRET"),
    ],
)
def test_produccion_con_pagos_activos_exige_credenciales_con_formato(clave, secreto, nombrada):
    with pytest.raises(ValidationError) as error:
        Settings(
            **PRODUCCION,
            pagos_activos="si",
            stripe_secret_key=clave,
            stripe_webhook_secret=secreto,
        )
    texto = str(error.value)
    assert nombrada in texto
    # El mensaje nombra solo las variables, nunca sus valores (FR-051, FR-053).
    for valor in (clave, secreto):
        assert not valor or valor not in texto


@pytest.mark.parametrize("clave", [CLAVE, "rk_test_restringida_ficticia", "sk_live_x", "rk_live_x"])
def test_produccion_con_credenciales_con_formato_arranca(clave):
    s = Settings(
        **PRODUCCION, pagos_activos="si", stripe_secret_key=clave, stripe_webhook_secret=SECRETO
    )
    assert s.pagos_disponibles


def test_produccion_con_pagos_apagados_no_exige_credenciales():
    s = Settings(**PRODUCCION)
    assert s.pagos_activos == "no"
    assert s.estado_pagos == "desactivados"
    assert not s.pagos_disponibles


def test_produccion_con_area_apagada_no_exige_credenciales_aunque_pida_pagos():
    ajustes = {**PRODUCCION, "area_activa": "no"}
    s = Settings(**ajustes, pagos_activos="si")
    assert not s.pagos_disponibles


def test_fuera_de_produccion_arranca_sin_credenciales():
    s = Settings(database_url=URL, area_activa="si", pagos_activos="si")
    assert s.estado_pagos == "sin_configurar"
    assert not s.pagos_disponibles


# --- T006: propiedades derivadas (research R3) -------------------------------------------------


@pytest.mark.parametrize(
    ("ajustes", "configurados", "disponibles", "real", "estado"),
    [
        ({}, False, False, False, "desactivados"),
        ({"pagos_activos": "si"}, False, False, False, "sin_configurar"),
        (
            {"pagos_activos": "si", "stripe_secret_key": CLAVE},
            False,
            False,
            False,
            "sin_configurar",
        ),
        (
            {"pagos_activos": "si", "stripe_secret_key": CLAVE, "stripe_webhook_secret": SECRETO},
            True,
            True,
            False,
            "activos_pruebas",
        ),
        (
            {
                "pagos_activos": "si",
                "stripe_secret_key": "rk_live_x",
                "stripe_webhook_secret": SECRETO,
            },
            True,
            True,
            True,
            "activos_reales",
        ),
        (
            {"pagos_activos": "no", "stripe_secret_key": CLAVE, "stripe_webhook_secret": SECRETO},
            True,
            False,
            False,
            "desactivados",
        ),
        (
            {
                "area_activa": "no",
                "pagos_activos": "si",
                "stripe_secret_key": CLAVE,
                "stripe_webhook_secret": SECRETO,
            },
            True,
            False,
            False,
            "activos_pruebas",
        ),
    ],
)
def test_estado_de_los_pagos(ajustes, configurados, disponibles, real, estado):
    s = Settings(database_url=URL, **{"area_activa": "si", **ajustes})
    assert s.pagos_configurados is configurados
    assert s.pagos_disponibles is disponibles
    assert s.stripe_modo_real is real
    assert s.estado_pagos == estado


def test_las_credenciales_no_se_imprimen():
    s = Settings(
        database_url=URL, pagos_activos="si", stripe_secret_key=CLAVE, stripe_webhook_secret=SECRETO
    )
    for texto in (repr(s), str(s), str(s.model_dump()), s.model_dump_json()):
        assert CLAVE not in texto
        assert SECRETO not in texto
    assert s.stripe_secret_key.get_secret_value() == CLAVE
