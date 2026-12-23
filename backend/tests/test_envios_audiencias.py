"""Feature 024 · Quién recibe un envío (T007; FR-007 a FR-009, FR-011, FR-012, SC-003 y SC-008)."""

import itertools
import time

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models import Cuenta
from app.services import audiencias
from app.services.audiencias import Audiencia
from tests.conftest import consultar
from tests.oficina import MEDIODIA, muchas, persona, plan

ESTADOS = ("activa", "suspendida", "baja")
MEMBRESIAS = (None, "activa", "caducada", "suspendida")
SITUACIONES = list(
    itertools.product(ESTADOS, (True, False), (True, False), MEMBRESIAS, ("base", "colaborador"))
)
# La modalidad de quien no es socio no existe.
SITUACIONES = [s for s in SITUACIONES if not (s[3] is None and s[4] == "colaborador")]
CASOS = [
    ("novedades", "socios", None),
    ("novedades", "modalidad", "base"),
    ("novedades", "modalidad", "colaborador"),
    ("novedades", "antiguos", None),
    ("novedades", "cuentas", None),
    ("informacion", "socios", None),
    ("informacion", "modalidad", "colaborador"),
]


@pytest.fixture
def sesion(base_migrada):
    motor = create_engine(base_migrada)
    with Session(motor) as db:
        yield db
    motor.dispose()


def _esperado(situacion, categoria, grupo, modalidad) -> str | None:
    """La tabla de data-model.md, escrita otra vez a mano y sin mirar el servicio."""
    estado, verificada, acepta, membresia, suya = situacion
    if estado != "activa":
        return "cuenta_no_activa"
    if not verificada:
        return "sin_verificar"
    es_del_grupo = {
        "cuentas": True,
        "antiguos": membresia == "caducada",
        "socios": membresia == "activa",
        "modalidad": membresia == "activa" and suya == modalidad,
    }[grupo]
    if not es_del_grupo:
        return "fuera_de_audiencia"
    if categoria == "novedades" and not acepta:
        return "sin_consentimiento"
    return None


def _del_grupo(situacion, grupo, modalidad) -> bool:
    estado, _, _, membresia, suya = situacion
    if estado == "baja":
        return False
    return _esperado(("activa", True, True, membresia, suya), "novedades", grupo, modalidad) is None


@pytest.fixture
def todas(base_migrada):
    """Una persona en cada combinación posible."""
    return {
        persona(
            base_migrada,
            f"p{n}@example.test",
            membresia,
            modalidad=modalidad,
            acepta=acepta,
            verificada=verificada,
            estado=estado,
        ): (estado, verificada, acepta, membresia, modalidad)
        for n, (estado, verificada, acepta, membresia, modalidad) in enumerate(SITUACIONES)
    }


@pytest.mark.parametrize(("categoria", "grupo", "modalidad"), CASOS)
def test_recuento_generacion_y_comprobacion_coinciden(
    base_migrada, sesion, todas, categoria, grupo, modalidad
):
    a = Audiencia(categoria, grupo, plan(base_migrada, modalidad) if modalidad else None)
    esperados = {i: _esperado(s, categoria, grupo, modalidad) for i, s in todas.items()}
    reciben = {i for i, motivo in esperados.items() if motivo is None}
    assert reciben, "el caso no prueba nada"

    generados = sesion.scalars(audiencias.destinatarios(a, MEDIODIA, Cuenta.id)).all()
    assert len(generados) == len(reciben) and set(generados) == reciben
    for i, motivo in esperados.items():
        assert audiencias.motivo_de(sesion, a, i, MEDIODIA) == motivo, todas[i]

    contado = audiencias.contar(sesion, a, MEDIODIA)
    assert contado.destinatarios == len(reciben)
    fuera = {}
    for i, s in todas.items():
        if _del_grupo(s, grupo, modalidad) and esperados[i] is not None:
            fuera[esperados[i]] = fuera.get(esperados[i], 0) + 1
    assert dict(contado.excluidos) == fuera
    assert "fuera_de_audiencia" not in fuera


def test_los_motivos_salen_en_su_orden(base_migrada, sesion, todas):
    contado = audiencias.contar(sesion, Audiencia("novedades", "cuentas"), MEDIODIA)
    assert [m for m, _ in contado.excluidos] == [
        "cuenta_no_activa",
        "sin_verificar",
        "sin_consentimiento",
    ]


def test_sin_nadie(sesion):
    for categoria, grupo in (("novedades", "cuentas"), ("informacion", "socios")):
        contado = audiencias.contar(sesion, Audiencia(categoria, grupo), MEDIODIA)
        assert contado == audiencias.Recuento(0, ())


def test_una_cuenta_que_no_existe_no_recibe(sesion):
    a = Audiencia("novedades", "cuentas")
    assert audiencias.motivo_de(sesion, a, 999_999, MEDIODIA) == "cuenta_no_activa"


def test_la_vigencia_se_mira_en_ese_instante(base_migrada, sesion):
    """El último día de la cuota aún es socio; en el instante en que termina, antiguo socio."""
    i = persona(base_migrada, "ana@example.test")
    consultar(base_migrada, "UPDATE anualidades SET fin = :f", f=MEDIODIA)
    antes = MEDIODIA.replace(minute=MEDIODIA.minute, hour=MEDIODIA.hour - 1)
    for grupo, instante, motivo in (
        ("socios", antes, None),
        ("socios", MEDIODIA, "fuera_de_audiencia"),
        ("antiguos", antes, "fuera_de_audiencia"),
        ("antiguos", MEDIODIA, None),
    ):
        assert audiencias.motivo_de(sesion, Audiencia("novedades", grupo), i, instante) == motivo


def test_la_modalidad_es_la_de_la_anualidad_vigente(base_migrada, sesion):
    """No la que consta en el socio, que puede ser la que eligió para la siguiente."""
    i = persona(base_migrada, "ana@example.test", modalidad="colaborador")
    consultar(base_migrada, "UPDATE socios SET plan_id = :p", p=plan(base_migrada, "base"))
    for modalidad, motivo in (("colaborador", None), ("base", "fuera_de_audiencia")):
        a = Audiencia("novedades", "modalidad", plan(base_migrada, modalidad))
        assert audiencias.motivo_de(sesion, a, i, MEDIODIA) == motivo


def test_con_cinco_mil_cuentas_se_cuenta_en_menos_de_un_segundo(base_migrada, sesion):
    muchas(base_migrada, 5000)
    for categoria, grupo, modalidad in CASOS:
        a = Audiencia(categoria, grupo, plan(base_migrada, modalidad) if modalidad else None)
        antes = time.perf_counter()
        audiencias.contar(sesion, a, MEDIODIA)
        assert time.perf_counter() - antes < 1, (categoria, grupo)
