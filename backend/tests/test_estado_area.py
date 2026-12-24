"""Feature 025 · US4: la orden `estado-area`, lo que mira quien opera el servidor (FR-041, R16)."""

import io
from datetime import datetime, timedelta

import pytest

from app import cli
from app.services import lotes
from tests.automatica import ajustes as con_stripe
from tests.avisador import HORA, madrid
from tests.conftest import consultar, crear_cuenta, pago_pendiente

AHORA = madrid(2028, 3, 3, 12)
MINUTO = timedelta(minutes=1)


class Operador:
    def __init__(self, avisador, monkeypatch) -> None:
        self.a = avisador
        self.base = avisador.base
        monkeypatch.setattr(cli, "get_settings", lambda: self.a.ajustes)
        for nombre in (lotes.AVISOS, lotes.CORREOS, lotes.LIMPIEZA):
            self.proceso(nombre, AHORA - MINUTO)

    def proceso(
        self, nombre: str, exito: datetime | None, intento: datetime | None = None, error=None
    ) -> None:
        self.sql("DELETE FROM procesos WHERE nombre = :n", n=nombre)
        self.sql(
            "INSERT INTO procesos (nombre, ultimo_exito_en, ultimo_intento_en, ultimo_error) "
            "VALUES (:n, :e, :i, :x)",
            n=nombre,
            e=exito,
            i=intento or exito,
            x=error,
        )

    def sql(self, sentencia: str, **p):
        return consultar(self.base, sentencia, **p)

    def correo(self, estado: str, creado: datetime, **campos) -> int:
        valores = {
            "destinatario": "ana@example.test",
            "plantilla": "verificacion",
            "estado": estado,
            "creado_en": creado,
            "disponible_en": creado,
            **campos,
        }
        columnas = ", ".join(valores)
        marcas = ", ".join(f":{c}" for c in valores)
        return self.sql(
            f"INSERT INTO correos ({columnas}) VALUES ({marcas}) RETURNING id",  # noqa: S608
            **valores,
        )[0][0]

    def mirar(self) -> tuple[int, list[str], list[str]]:
        """El código de salida, los datos y lo que necesita atención."""
        salida = io.StringIO()
        codigo = cli._estado_area(self.a.engine, lambda t: print(t, file=salida), AHORA)
        lineas = salida.getvalue().splitlines()
        if "Necesita atención:" not in lineas:
            assert lineas[-1] == "Nada necesita atención."
            return codigo, lineas[:-1], []
        corte = lineas.index("Necesita atención:")
        return codigo, lineas[:corte], lineas[corte + 1 :]


@pytest.fixture
def operador(avisador, monkeypatch) -> Operador:
    return Operador(avisador, monkeypatch)


def test_todo_al_dia(operador):
    codigo, lineas, atencion = operador.mirar()
    assert (codigo, atencion) == (0, [])
    assert "Correos en la cola: 0, y 0 de envíos masivos" in lineas
    assert "Incidencias de pago abiertas: 0" in lineas
    assert any(linea.endswith("última vez bien, 03/03/2028 a las 11:59") for linea in lineas)


def test_dice_el_estado_de_cada_modulo(operador):
    operador.a.configurar(
        pasaporte_acceso="cuentas",
        entrenamientos_estado="abierto",
        articulos_estado="pausa",
        asociacion_estado="cerrado",
    )
    _, lineas, atencion = operador.mirar()
    estados = [linea.rsplit(": ", 1)[1] for linea in lineas if linea.startswith("Módulo «")]
    assert estados == ["abierto"] * 5 + ["en pausa", "cerrado"]
    # Es una decisión de la administración, no un fallo.
    assert atencion == []


def test_un_proceso_retrasado_o_con_error(operador):
    operador.proceso(lotes.LIMPIEZA, None)
    operador.proceso(lotes.AVISOS, AHORA - HORA, AHORA - MINUTO, "Error temporal: OperationalError")
    codigo, lineas, atencion = operador.mirar()
    assert codigo == 1
    assert any(linea.endswith("última vez bien, nunca") for linea in lineas)
    assert len(atencion) == 2
    assert any("Todavía no se ha ejecutado bien ninguna vez" in linea for linea in atencion)
    assert any("Error temporal: OperationalError" in linea for linea in atencion)


def test_la_conciliacion_solo_cuenta_con_stripe(operador):
    codigo, lineas, _ = operador.mirar()
    assert codigo == 0
    assert any(linea.endswith("Stripe no está configurado") for linea in lineas)
    operador.a.ajustes = con_stripe()
    codigo, _, atencion = operador.mirar()
    assert codigo == 1
    assert len(atencion) == 1


@pytest.mark.parametrize(
    ("campos", "atascado"),
    [
        ({"creado_en": AHORA - 4 * HORA, "disponible_en": AHORA - 4 * HORA}, True),
        # Recién llegado, o dentro del plazo de la alerta (3 horas).
        ({"creado_en": AHORA - 2 * HORA, "disponible_en": AHORA - 2 * HORA}, False),
        # Un recordatorio que esperaba a las 9:00 acaba de quedar libre.
        ({"creado_en": AHORA - 12 * HORA, "disponible_en": AHORA - MINUTO}, False),
        # Falla una y otra vez: su próxima hora siempre está por delante.
        ({"creado_en": AHORA - 4 * HORA, "disponible_en": AHORA + HORA, "intentos": 4}, True),
    ],
)
def test_un_correo_atascado(operador, campos, atascado):
    operador.correo("pendiente", campos.pop("creado_en"), **campos)
    codigo, lineas, atencion = operador.mirar()
    assert "Correos en la cola: 1, y 0 de envíos masivos" in lineas
    assert (codigo, len(atencion)) == ((1, 1) if atascado else (0, 0))
    if atascado:
        assert atencion[0].startswith("- 1 correo lleva más de 3 h en la cola.")


def test_un_correo_fallido_solo_cuenta_un_dia(operador):
    operador.correo("fallido", AHORA - 30 * HORA, intentado_en=AHORA - 25 * HORA)
    assert operador.mirar()[0] == 0
    operador.correo("fallido", AHORA - 30 * HORA, intentado_en=AHORA - 23 * HORA)
    codigo, _, atencion = operador.mirar()
    assert (codigo, atencion) == (1, ["- 1 correo ha fallado en las últimas 24 horas."])


def test_un_aviso_fallido_cuenta_hasta_que_se_reintenta_y_solo_una_vez(operador):
    cuenta = crear_cuenta(operador.base, "ana@example.test")
    pago, _ = pago_pendiente(operador.base, cuenta)
    correo = operador.correo("fallido", AHORA - 9 * HORA, intentado_en=AHORA - 8 * HORA)
    operador.sql(
        "INSERT INTO avisos (cuenta_id, tipo, pago_id, clave, debido_en, estado, resuelto_en, "
        "correo_id) VALUES (:c, 'cobro_fallido', :p, 'prueba', :d, 'fallido', :d, :m)",
        c=cuenta,
        p=pago,
        d=AHORA - 9 * HORA,
        m=correo,
    )
    codigo, _, atencion = operador.mirar()
    assert (codigo, atencion) == (1, ["- 1 aviso fallido por reintentar en el panel, «Avisos»."])
    operador.sql("UPDATE avisos SET estado = 'enviado'")
    assert operador.mirar()[0] == 0


def test_una_incidencia_de_pago_abierta(operador):
    operador.sql("INSERT INTO incidencias_pago (tipo, detalle) VALUES ('importe', 'No coincide')")
    codigo, lineas, atencion = operador.mirar()
    assert codigo == 1
    assert "Incidencias de pago abiertas: 1" in lineas
    assert atencion == ["- 1 incidencia de pago abierta: se revisa en el panel, «Pagos»."]


def test_sin_datos_personales(operador):
    crear_cuenta(operador.base, "ana@example.test")
    operador.correo(
        "fallido", AHORA - HORA, intentado_en=AHORA - HORA, ultimo_error="ana@example.test"
    )
    _, lineas, atencion = operador.mirar()
    assert "ana" not in " ".join(lineas + atencion).lower().replace("semana", "")


def test_con_el_area_apagada_no_mira_nada(operador):
    operador.a.ajustes = operador.a.ajustes.model_copy(update={"area_activa": "no"})
    salida = io.StringIO()
    assert cli._estado_area(operador.a.engine, lambda t: print(t, file=salida), AHORA) == 0
    assert "apagada" in salida.getvalue()


def test_la_orden(operador):
    salida = io.StringIO()
    codigo = cli.main(["estado-area"], database_url=operador.base, salida=salida)
    # Con la hora real, los procesos de la prueba quedan en el futuro: van al día.
    assert codigo == 0, salida.getvalue()
