"""Feature 024 · US8 y US9: detener, cancelar a la vez que empieza y reintentar (T019)."""

import pytest

from app.correo.transporte import ErrorPermanente, ErrorTemporal
from app.services import envios, salida_envios
from app.services.errores import Conflicto
from tests.conftest import consultar
from tests.corredores import admin_de
from tests.oficina import (
    MEDIODIA,
    Cartero,
    acciones,
    alta,
    cambiar,
    confirmar,
    hacer,
    muchas,
    panel,
    permitir_informacion,
    persona,
    ver,
)
from tests.test_ventajas_concurrencia import _a_la_vez


@pytest.fixture
def base(base_con_admin):
    return base_con_admin


@pytest.fixture
def c(base):
    with panel(base) as cliente:
        yield cliente


@pytest.fixture
def cartero(base):
    x = Cartero(base, correo_max_por_minuto=3)
    yield x
    x.cerrar()


# ── Detener (FR-027) ─────────────────────────────────────────────────────────────────────────


def test_detener_a_medias(c, base, cartero):
    muchas(base, 10)
    confirmar(c, alta(c))
    assert cartero.repartir() == 3
    [e] = c.get("/api/admin/area/envios").json()["envios"]
    e = ver(c, e["id"])
    f = hacer(c, e, "detener").json()
    assert (f["estado"], f["version"]) == ("detenido", e["version"] + 1) and f["terminado_en"]
    assert f["cifras"] == {
        "destinatarios": 10,
        "enviados": 3,
        "pendientes": 0,
        "fallidos": 0,
        "omitidos": 7,
    }
    assert f["omitidos"] == [{"motivo": "detenido", "cuantos": 7}]
    cartero.pasar(hours=1)
    assert cartero.repartir() == 0
    assert ver(c, e) == f
    assert acciones(base)[-1] == ("administrador", "envio.detenido", {"omitidos": 7})
    # No se reanuda ni se edita: solo se puede duplicar.
    for accion in ("detener", "reintentar", "borrador", "cancelar"):
        assert "«Detenido»" in hacer(c, f, accion).json()["error"]
    assert cambiar(c, f, asunto="Otro asunto").status_code == 409


def test_detener_mientras_se_entrega_uno(c, base, cartero):
    """El que ya está en manos del servidor de correo, acaba; el siguiente no empieza."""
    muchas(base, 5)
    e = confirmar(c, alta(c)).json()
    admin, original = admin_de(base), cartero.transporte.enviar

    def enviar(mensaje):
        if not cartero.enviados:
            cartero.en_base(lambda db: envios.detener(db, e["id"], 3, admin, cartero.ahora))
        original(mensaje)

    cartero.transporte.enviar = enviar
    assert cartero.repartir() == 1
    f = ver(c, e)
    assert (f["estado"], f["cifras"]["enviados"], f["cifras"]["omitidos"]) == ("detenido", 1, 4)
    assert f["cifras"]["pendientes"] == 0


def test_si_el_que_se_entregaba_falla_tampoco_se_reintenta(c, base, cartero):
    muchas(base, 5)
    e = confirmar(c, alta(c)).json()
    admin = admin_de(base)

    def enviar(_):
        cartero.en_base(lambda db: envios.detener(db, e["id"], 3, admin, cartero.ahora))
        raise ErrorTemporal("SMTPServerDisconnected")

    cartero.transporte.enviar = enviar
    cartero.vuelta()
    cifras = ver(c, e)["cifras"]
    assert (cifras["pendientes"], cifras["omitidos"], cifras["enviados"]) == (0, 5, 0)


def test_detener_con_el_proceso_muerto(c, base, cartero, monkeypatch):
    """El que tenía reclamado se omite en cuanto vence su plazo, aunque sea de noche."""
    muchas(base, 4)
    e = confirmar(c, alta(c)).json()

    class Muere(BaseException):
        pass

    def morir(*_):
        raise Muere

    with monkeypatch.context() as m:
        m.setattr(salida_envios, "preparar", morir)
        with pytest.raises(Muere):
            cartero.vuelta()
    f = hacer(c, ver(c, e), "detener").json()
    assert (f["cifras"]["pendientes"], f["cifras"]["omitidos"]) == (1, 3)
    assert cartero.repartir() == 0
    assert ver(c, e)["cifras"]["pendientes"] == 1
    cartero.pasar(hours=11)
    assert cartero.repartir() == 0
    assert ver(c, e)["cifras"]["omitidos"] == 4


def test_detener_a_la_vez_que_sale(c, base):
    """Con un proceso de verdad en marcha: nadie queda sin contar ni recibe dos."""
    muchas(base, 80)
    confirmar(c, alta(c))
    x = Cartero(base)
    x.vuelta()
    admin = admin_de(base)
    [(envio_id, version)] = x.filas("SELECT id, version FROM envios")
    errores = _a_la_vez(
        base,
        lambda db: envios.detener(db, envio_id, version, admin),
        lambda _: x.repartir(),
    )
    assert errores == [None, None]
    f = ver(c, envio_id)
    assert (f["estado"], f["cifras"]["pendientes"]) == ("detenido", 0)
    assert f["cifras"]["enviados"] == len(x.quienes()) == len(set(x.quienes()))
    assert f["cifras"]["enviados"] + f["cifras"]["omitidos"] == 80
    x.cerrar()


# ── Cancelar contra empezar (FR-018) ─────────────────────────────────────────────────────────


@pytest.mark.parametrize("ronda", range(4))
def test_cancelar_en_el_instante_en_que_empieza(c, base, ronda):
    """Gana uno de los dos, y el otro recibe el estado real."""
    muchas(base, 20)
    e = confirmar(c, alta(c)).json()
    x = Cartero(base)
    admin = admin_de(base)
    cancelar, empezar = _a_la_vez(
        base,
        lambda db: envios.cancelar(db, e["id"], e["version"], admin),
        lambda db: salida_envios.empezar(db, x.ajustes, MEDIODIA),
    )
    f = ver(c, e)
    assert empezar is None
    if cancelar is None:
        assert (f["estado"], f["cifras"]["destinatarios"]) == ("cancelado", 0)
    else:
        assert isinstance(cancelar, Conflicto) and "«Enviando»" in cancelar.mensaje
        assert (f["estado"], f["cifras"]["pendientes"]) == ("enviando", 20)
    x.repartir()
    assert len(x.enviados) == (0 if cancelar is None else 20)
    x.cerrar()


def test_cancelado_no_sale_nunca(c, base, cartero):
    persona(base, "ana@example.test")
    e = confirmar(c, alta(c)).json()
    otro = confirmar(c, alta(c, asunto="El otro")).json()
    hacer(c, e, "cancelar")
    assert cartero.repartir() == 1
    assert [m.asunto for m in cartero.enviados] == ["El otro"]
    assert (ver(c, e)["estado"], ver(c, otro)["estado"]) == ("cancelado", "enviado")


# ── Reintentar (FR-034) ──────────────────────────────────────────────────────────────────────


def _con_fallidos(c, base, cartero, n=3, **datos) -> dict:
    """Un envío a cinco personas terminado con las `n` primeras fallidas."""
    muchas(base, 5)
    cartero.ajustes.correo_max_por_minuto = 600
    e = confirmar(c, alta(c, **datos)).json()
    cartero.transporte.fallos = [ErrorPermanente("SMTPRecipientsRefused (código 550)")] * n
    assert cartero.repartir() == 5 - n
    cartero.pasar(minutes=5)
    return ver(c, e)


def test_reintentar_solo_los_fallidos(c, base, cartero):
    e = _con_fallidos(c, base, cartero)
    ya = set(cartero.quienes())
    f = hacer(c, e, "reintentar").json()
    assert (f["estado"], f["terminado_en"], f["cifras"]["pendientes"]) == ("enviando", None, 3)
    assert f["iniciado_en"] == e["iniciado_en"]
    assert cartero.repartir() == 3
    assert not ya & {m.destinatario for m in cartero.enviados[2:]}
    assert len(set(cartero.quienes())) == 5
    f = ver(c, e)
    assert (f["estado"], f["cifras"]["enviados"], f["cifras"]["fallidos"]) == ("enviado", 5, 0)
    assert ("administrador", "envio.reintentado", {"correos": 3}) in acciones(base)
    r = hacer(c, f, "reintentar")
    assert (r.status_code, r.json()["error"]) == (409, envios.SIN_FALLIDOS)
    assert ver(c, e) == f


def test_al_reintentar_se_comprueba_otra_vez(c, base, cartero):
    e = _con_fallidos(c, base, cartero)
    consultar(
        base,
        "UPDATE cuentas SET acepta_comunicaciones = false WHERE id ="
        " (SELECT min(cuenta_id) FROM correos WHERE estado = 'fallido')",
    )
    hacer(c, e, "reintentar")
    assert cartero.repartir() == 2
    f = ver(c, e)
    assert f["omitidos"] == [{"motivo": "sin_consentimiento", "cuantos": 1}]
    assert (f["estado"], f["cifras"]["enviados"], f["cifras"]["fallidos"]) == ("enviado", 4, 0)


def test_no_se_reintenta_una_informacion_que_ya_no_esta_autorizada(c, base, cartero):
    permitir_informacion(base)
    e = _con_fallidos(c, base, cartero, categoria="informacion")
    permitir_informacion(base, False)
    r = hacer(c, e, "reintentar")
    assert (r.status_code, r.json()["error"]) == (409, envios.LA_AUTORIZACION.texto)
    assert ver(c, e) == e


def test_dos_reintentos_a_la_vez(c, base, cartero):
    e, admin = _con_fallidos(c, base, cartero), admin_de(base)
    errores = _a_la_vez(base, *[lambda db: envios.reintentar(db, e["id"], e["version"], admin)] * 2)
    assert sorted(type(x) for x in errores if x) == [Conflicto]
    assert cartero.repartir() == 3 and len(set(cartero.quienes())) == 5


# ── Las cifras, en cada paso ─────────────────────────────────────────────────────────────────


def test_las_cifras_cuadran_en_cada_paso(c, base, cartero):
    muchas(base, 12)
    e = confirmar(c, alta(c)).json()
    cartero.transporte.fallos = [ErrorPermanente("x"), ErrorTemporal("y")]
    vistos = 0
    for _ in range(12):
        cartero.repartir()
        f = ver(c, e)["cifras"]
        assert (
            f["destinatarios"]
            == 12
            == sum(f[k] for k in ("enviados", "pendientes", "fallidos", "omitidos"))
        )
        assert f["enviados"] == len(cartero.enviados) >= vistos
        vistos = f["enviados"]
        cartero.pasar(minutes=2)
    assert ver(c, e)["estado"] == "enviado" and vistos == 11


def test_la_auditoria_no_dice_a_quien_ni_que(c, base, cartero):
    """FR-035."""
    persona(base, "ana@example.test")
    e = alta(c, asunto="Asunto secreto", cuerpo="Texto secreto")
    e = confirmar(c, cambiar(c, e, asunto="Otro secreto").json()).json()
    cartero.repartir()
    todo = str(consultar(base, "SELECT * FROM auditoria WHERE accion LIKE 'envio.%'"))
    assert "secreto" not in todo and "example.test" not in todo
    assert [a[:2] for a in acciones(base)] == [
        ("administrador", "envio.creado"),
        ("administrador", "envio.editado"),
        ("administrador", "envio.programado"),
        ("sistema", "envio.iniciado"),
    ]
    assert ver(c, e)["estado"] == "enviado"
