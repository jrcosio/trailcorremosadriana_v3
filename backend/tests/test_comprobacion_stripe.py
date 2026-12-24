"""Feature 025 · US8: la orden `comprobar-stripe` (FR-045, R16). Solo lee y no enseña claves."""

import io

import pytest
from pydantic import SecretStr
from sqlalchemy import create_engine

from app import cli
from app.pagos.pasarela import OperacionRechazada, PasarelaCaida
from tests.automatica import ajustes
from tests.conftest import consultar, plan_automatico
from tests.pasarela_simulada import CLAVE_PRUEBAS, SECRETO_AVISOS_PRUEBAS, PasarelaSimulada


class Revisor:
    def __init__(self, base: str, monkeypatch) -> None:
        self.base = base
        self.pasarela = PasarelaSimulada()
        self.ajustes = ajustes()
        plan_automatico(base, self.pasarela, "base", 2000)
        plan_automatico(base, self.pasarela, "colaborador", 3500)
        self.aviso()
        self.pasarela.llamadas.clear()
        monkeypatch.setattr(cli, "get_settings", lambda: self.ajustes)
        monkeypatch.setattr(cli, "pasarela_de", lambda _: self.pasarela)

    def sql(self, sentencia: str, **p):
        return consultar(self.base, sentencia, **p)

    def aviso(self, real: bool = False, estado: str = "procesado", clave: str = "evt_1") -> None:
        self.sql(
            "INSERT INTO eventos_stripe (stripe_event_id, tipo, modo_real, estado, procesado_en) "
            "VALUES (:k, 'checkout.session.completed', :r, :e, now())",
            k=clave,
            r=real,
            e=estado,
        )

    def mirar(self) -> tuple[int, str, list[str]]:
        """El código, todo lo que dice y lo que necesita atención."""
        salida = io.StringIO()
        engine = create_engine(self.base)
        codigo = cli._comprobar_stripe(engine, lambda t: print(t, file=salida))
        engine.dispose()
        texto = salida.getvalue()
        assert CLAVE_PRUEBAS not in texto
        assert SECRETO_AVISOS_PRUEBAS not in texto
        return codigo, texto, [linea for linea in texto.splitlines() if linea.startswith("- ")]


@pytest.fixture
def revisor(base_migrada, monkeypatch) -> Revisor:
    return Revisor(base_migrada, monkeypatch)


def test_todo_coincide_y_solo_consulta_precios(revisor):
    codigo, texto, atencion = revisor.mirar()
    assert (codigo, atencion) == (0, [])
    assert "Clave de Stripe: modo de pruebas" in texto
    assert "Secreto de los avisos: configurado" in texto
    assert "checkout.session.completed" in texto
    assert texto.count("coincide con Stripe") == 4
    assert {nombre for nombre, _ in revisor.pasarela.llamadas} == {"obtener_precio"}


@pytest.mark.parametrize(
    ("cambio", "motivo"),
    [
        ({"importe": 2500}, "cobra 25,00"),
        ({"activo": False}, "archivado"),
        ({"moneda": "usd"}, "no está en euros"),
        ({"modo_real": True}, "es del modo real"),
        ({"tipo": "recurring"}, "recurrente"),
    ],
)
def test_un_precio_que_no_coincide(revisor, cambio, motivo):
    precio = revisor.sql("SELECT stripe_price_unico FROM planes_socio WHERE codigo = 'base'")[0][0]
    revisor.pasarela.precio(precio, **{"importe": 2000, **cambio})
    codigo, _, atencion = revisor.mirar()
    assert codigo == 1
    assert len(atencion) == 1
    assert motivo in atencion[0]


def test_un_plan_sin_precio_o_con_uno_que_no_existe(revisor):
    revisor.sql("UPDATE planes_socio SET stripe_price_unico = NULL WHERE codigo = 'base'")
    revisor.sql(
        "UPDATE planes_socio SET stripe_price_recurrente = 'price_noexiste' "
        "WHERE codigo = 'colaborador'"
    )
    codigo, _, atencion = revisor.mirar()
    assert codigo == 1
    assert ["No tiene precio" in atencion[0], "No existe ese precio" in atencion[1]] == [True, True]


def test_no_cuentan_ni_el_plan_oculto_ni_el_que_no_tiene_importe(revisor):
    revisor.sql(
        "UPDATE planes_socio SET visible = false, stripe_price_unico = NULL WHERE codigo = 'base'"
    )
    revisor.sql(
        "UPDATE planes_socio SET importe_centimos = NULL, stripe_price_unico = NULL, "
        "stripe_price_recurrente = NULL, renovacion_automatica = false WHERE codigo = 'colaborador'"
    )
    codigo, texto, _ = revisor.mirar()
    assert codigo == 0
    assert "sin importe, no se puede contratar" in texto


@pytest.mark.parametrize(
    ("cambios", "motivo"),
    [
        ({"entorno": "produccion"}, "nadie paga de verdad"),
        ({"stripe_secret_key": SecretStr("rk_live_inventada")}, "se cobraría de verdad"),
        ({"stripe_secret_key": SecretStr("pk_test_inventada")}, "no es una clave secreta"),
        ({"stripe_webhook_secret": SecretStr("otra-cosa")}, "no es un secreto de avisos"),
    ],
)
def test_las_claves_y_el_entorno(revisor, cambios, motivo):
    revisor.ajustes = revisor.ajustes.model_copy(update=cambios)
    codigo, texto, atencion = revisor.mirar()
    assert codigo == 1
    assert any(motivo in linea for linea in atencion)
    assert "inventada" not in texto
    assert "otra-cosa" not in texto


def test_en_produccion_con_todo_en_modo_real_no_hay_nada_que_decir(revisor):
    revisor.pasarela.modo_real = True
    plan_automatico(revisor.base, revisor.pasarela, "base", 2000)
    plan_automatico(revisor.base, revisor.pasarela, "colaborador", 3500)
    revisor.ajustes = revisor.ajustes.model_copy(
        update={"entorno": "produccion", "stripe_secret_key": SecretStr("rk_live_inventada")}
    )
    # El aviso que hay es del modo de pruebas: del real aún no ha llegado ninguno.
    codigo, _, atencion = revisor.mirar()
    assert codigo == 1
    assert len(atencion) == 1
    assert "ningún aviso real" in atencion[0]
    revisor.aviso(real=True, clave="evt_real")
    assert revisor.mirar()[0] == 0


def test_los_avisos_que_no_se_pudieron_procesar(revisor):
    revisor.aviso(estado="error", clave="evt_malo")
    codigo, _, atencion = revisor.mirar()
    assert (codigo, len(atencion)) == (1, 1)
    assert "no se han podido procesar: 1" in atencion[0]


@pytest.mark.parametrize(
    ("error", "motivo"),
    [
        (PasarelaCaida("tiempo agotado"), "Stripe no responde"),
        (OperacionRechazada("clave revocada"), "ha rechazado la comprobación"),
    ],
)
def test_stripe_caido_o_con_la_clave_rechazada(revisor, error, motivo):
    revisor.pasarela.fallar("obtener_precio", error)
    codigo, _, atencion = revisor.mirar()
    assert codigo == 1
    assert any(motivo in linea for linea in atencion)


def test_sin_configurar_lo_dice_y_no_llama_a_nadie(revisor):
    revisor.ajustes = ajustes(stripe_secret_key="", pagos_activos="no")
    codigo, texto, atencion = revisor.mirar()
    assert (codigo, atencion) == (0, [])
    assert "no están configurados" in texto
    assert revisor.pasarela.llamadas == []
