"""Feature 024 · US5 y US6: cómo sale un envío (FR-015, FR-020 a FR-026 y FR-036; T018)."""

import threading
from collections import Counter
from datetime import UTC, datetime, timedelta

import pytest

from app.correo.transporte import ErrorPermanente, ErrorTemporal, TransporteNinguno
from app.services import baja, correo, envios, salida_envios
from app.services.fechas import MADRID
from tests import publicado
from tests.avisador import madrid
from tests.conftest import consultar, escribir
from tests.corredores import en_sesion
from tests.oficina import (
    MEDIODIA,
    PANEL,
    Cartero,
    acciones,
    alta,
    confirmar,
    muchas,
    panel,
    permitir_informacion,
    persona,
    ver,
)

ANIO = MEDIODIA.astimezone(MADRID).year


@pytest.fixture
def base(base_con_admin):
    return base_con_admin


@pytest.fixture
def c(base):
    with panel(base) as cliente:
        yield cliente


@pytest.fixture
def cartero(base):
    x = Cartero(base)
    yield x
    x.cerrar()


def lento(base: str, por_minuto: int) -> Cartero:
    return Cartero(base, correo_max_por_minuto=por_minuto)


def otro_correo(cartero: Cartero, a: str = "clave@example.test") -> None:
    """Uno de los de siempre, pedido en este instante."""
    datos = {"fecha": "2027-01-01T10:00:00Z"}
    cartero.en_base(lambda db: correo.encolar(db, a, "prueba", datos))
    cartero.filas("UPDATE correos SET disponible_en = :t WHERE envio_id IS NULL", t=cartero.ahora)


# ── Uno por persona (FR-015, FR-021) ─────────────────────────────────────────────────────────


def test_cada_persona_recibe_el_suyo(c, base, cartero):
    p = publicado.publicacion(base)
    ana = persona(base, "ana@example.test", nombre="Ana")
    persona(base, "bea@example.test", nombre="Bea")
    persona(base, "sin@example.test", acepta=False)
    persona(base, "sinverificar@example.test", verificada=False)
    e = confirmar(c, alta(c, publicacion_id=p)).json()
    assert cartero.repartir() == 2
    assert cartero.quienes() == ["ana@example.test", "bea@example.test"]
    de_ana, de_bea = cartero.enviados
    assert "Hola, Ana:" in de_ana.texto and "Hola, Bea:" in de_bea.texto
    assert "bea@" not in de_ana.texto + de_ana.html and "ana@" not in de_bea.html
    assert f"/area-penasagra/asociacion/{p}" in de_ana.texto
    codigo = baja.codigo(cartero.ajustes, ana)
    assert f"/area-penasagra/comunicaciones/baja?token={codigo}" in de_ana.texto
    assert dict(de_ana.cabeceras) == {
        "List-Unsubscribe": f"<{baja.enlace_un_clic(cartero.ajustes, codigo)}>",
        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
    }
    f = ver(c, e)
    assert (f["estado"], f["cifras"]["enviados"], f["cifras"]["destinatarios"]) == ("enviado", 2, 2)
    assert f["iniciado_en"] and f["terminado_en"] and f["version"] == 4
    assert acciones(base)[-1] == ("sistema", "envio.iniciado", {"destinatarios": 2})


def test_en_la_cola_no_quedan_ni_la_direccion_ni_el_texto(c, base, cartero):
    """R8: solo la cuenta, y lo demás se lee al entregarlo."""
    persona(base, "ana@example.test")
    confirmar(c, alta(c))
    cartero.transporte.fallos = [ErrorTemporal("Servidor ocupado")]
    cartero.vuelta()
    [fila] = cartero.filas("SELECT destinatario, datos, estado, plantilla FROM correos")
    assert fila == ("", {}, "pendiente", "envio")
    cartero.pasar(minutes=2)
    assert cartero.repartir() == 1 and cartero.quienes() == ["ana@example.test"]


def test_la_informacion_llega_tambien_sin_la_casilla_y_sin_baja_de_un_clic(c, base, cartero):
    permitir_informacion(base)
    persona(base, "ana@example.test", acepta=False)
    persona(base, "antigua@example.test", "caducada")
    confirmar(c, alta(c, categoria="informacion"))
    assert cartero.repartir() == 1
    [m] = cartero.enviados
    assert (m.destinatario, m.cabeceras) == ("ana@example.test", ())
    assert "comunicaciones/baja?token=" in m.texto


def test_los_destinatarios_se_calculan_al_empezar(c, base, cartero):
    """FR-015: quien se apunta o se va entre medias cuenta como esté a la hora de salir."""
    ana = persona(base, "ana@example.test")
    persona(base, "bea@example.test")
    e = confirmar(c, alta(c)).json()
    consultar(base, "UPDATE cuentas SET acepta_comunicaciones = false WHERE id = :i", i=ana)
    persona(base, "nueva@example.test")
    cartero.repartir()
    assert cartero.quienes() == ["bea@example.test", "nueva@example.test"]
    assert ver(c, e)["cifras"]["omitidos"] == 0


def test_si_ya_no_queda_nadie_termina_con_cero(c, base, cartero):
    persona(base, "ana@example.test")
    e = confirmar(c, alta(c)).json()
    consultar(base, "UPDATE cuentas SET acepta_comunicaciones = false")
    assert cartero.repartir() == 0
    f = ver(c, e)
    assert (f["estado"], f["cifras"]["destinatarios"]) == ("enviado", 0)


def test_al_pararlo_termina_el_que_esta_entregando_y_no_toma_otro(c, base, cartero):
    """Un despliegue a mitad de un envío: Docker mata al que tarda, y ese correo se repetiría."""
    muchas(base, 5)
    e = confirmar(c, alta(c)).json()
    ordenes = dict(reloj=lambda: cartero.ahora, ajustes=cartero.ajustes)
    dos = lambda: len(cartero.enviados) >= 2  # noqa: E731
    correo.procesar_lote(cartero.fabrica, cartero.transporte, parar=dos, **ordenes)
    assert len(cartero.enviados) == 2
    estados = cartero.filas("SELECT estado, count(*) FROM correos GROUP BY 1 ORDER BY 1")
    assert estados == [("enviado", 2), ("pendiente", 3)]
    # Al volver a encenderlo sigue por donde iba.
    assert cartero.repartir() == 3 and len(set(cartero.quienes())) == 5
    assert ver(c, e)["estado"] == "enviado"


# ── Cuándo (FR-016, FR-020) ──────────────────────────────────────────────────────────────────


def _programado(c, base, para: datetime) -> dict:
    e = confirmar(c, alta(c)).json()
    consultar(base, "UPDATE envios SET programado_para = :p WHERE id = :i", p=para, i=e["id"])
    return e


def test_no_sale_nada_antes_de_su_hora(c, base, cartero):
    persona(base, "ana@example.test")
    para = madrid(ANIO, 6, 16, 10, 30)
    e = _programado(c, base, para)
    assert cartero.repartir(para - timedelta(seconds=1)) == 0
    assert ver(c, e)["estado"] == "programado"
    assert cartero.repartir(para) == 1


@pytest.mark.parametrize(
    ("hora", "sale"), [((8, 59), 0), ((9, 0), 1), ((20, 59), 1), ((21, 0), 0), ((23, 30), 0)]
)
def test_solo_de_nueve_a_nueve(c, base, cartero, hora, sale):
    persona(base, "ana@example.test")
    e = _programado(c, base, madrid(ANIO, 1, 10, 0))
    assert cartero.repartir(madrid(ANIO, 1, 10, *hora)) == sale
    assert ver(c, e)["estado"] == ("enviado" if sale else "programado")


@pytest.mark.parametrize("dia", [(3, 25), (3, 31), (10, 25), (10, 31)])
def test_en_los_cambios_de_hora_abre_a_las_nueve_peninsulares(c, base, cartero, dia):
    """El último domingo de marzo o de octubre cae siempre entre esos dos días."""
    persona(base, "ana@example.test")
    _programado(c, base, madrid(ANIO, *dia, 0))
    assert cartero.repartir(madrid(ANIO, *dia, 8, 59)) == 0
    assert cartero.repartir(madrid(ANIO, *dia, 9)) == 1


def test_lo_que_falta_a_las_nueve_de_la_noche_sigue_al_dia_siguiente(c, base):
    muchas(base, 5)
    cartero = lento(base, 2)
    e = _programado(c, base, madrid(ANIO, 6, 15, 20))
    assert cartero.repartir(madrid(ANIO, 6, 15, 20, 59)) == 2
    assert cartero.repartir(madrid(ANIO, 6, 15, 21)) == 0
    assert cartero.repartir(madrid(ANIO, 6, 16, 8, 59)) == 0
    noche = madrid(ANIO, 6, 15, 22)
    sigue = en_sesion(base, lambda db: envios.ficha(db, e["id"], noche).sale_en)
    assert (ver(c, e)["estado"], sigue) == ("enviando", madrid(ANIO, 6, 16, 9))
    assert cartero.repartir(madrid(ANIO, 6, 16, 9)) == 2
    assert cartero.repartir(madrid(ANIO, 6, 16, 9, 1)) == 1
    assert ver(c, e)["estado"] == "enviado" and len(set(cartero.quienes())) == 5
    cartero.cerrar()


def test_una_prueba_sale_a_cualquier_hora(c, base, cartero):
    e = alta(c)
    escribir(c, "POST", f"{PANEL}/{e['id']}/prueba", json={"correo": "yo@example.test"})
    assert cartero.repartir(madrid(ANIO, 6, 15, 3)) == 1
    [m] = cartero.enviados
    assert m.asunto.startswith("[Prueba] ") and m.cabeceras == ()
    assert "comunicaciones/baja?token=prueba" in m.texto


# ── Nadie de más ni de menos (FR-022, SC-004) ────────────────────────────────────────────────


class Muere(BaseException):
    """El proceso se corta sin poder hacer nada más."""


def test_doscientas_personas_con_el_proceso_reiniciado_a_medias(c, base, cartero, monkeypatch):
    """Se corta al empezar, al reclamar, al preparar, al entregar y al cerrar.

    Solo si muere justo después de entregar puede repetirse ese correo (FR-022): ahí el servidor de
    correo ya lo tiene y nadie lo sabe. Aquí se corta en los demás puntos.
    """
    muchas(base, 200)
    e = confirmar(c, alta(c)).json()

    def cortar(modulo, nombre, veces_antes=0, despues=False):
        original, quedan = getattr(modulo, nombre), [veces_antes]

        def falso(*args, **kw):
            if quedan[0] > 0:
                quedan[0] -= 1
                return original(*args, **kw)
            if despues:
                original(*args, **kw)
            raise Muere

        with monkeypatch.context() as m:
            m.setattr(modulo, nombre, falso)
            with pytest.raises(Muere):
                for _ in range(50):
                    cartero.vuelta()

    cortar(salida_envios, "_generar", despues=True)
    assert cartero.filas("SELECT count(*) FROM correos") == [(0,)]
    assert ver(c, e)["estado"] == "programado"
    cortar(correo, "_hay_otros", 1)
    cortar(salida_envios, "reclamar", 7, despues=True)
    cortar(salida_envios, "preparar", 13)
    cortar(cartero.transporte, "enviar", 9)
    cortar(salida_envios, "terminar")
    assert 0 < len(cartero.enviados) < 200
    # Los que se quedaron a medias se vuelven a tomar cuando vence su plazo.
    cartero.repartir()
    cartero.pasar(minutes=6)
    cartero.repartir()
    assert Counter(cartero.quienes()) == Counter(f"p{i}@example.test" for i in range(1, 201))
    f = ver(c, e)
    assert (f["estado"], f["cifras"]["enviados"], f["cifras"]["destinatarios"]) == (
        "enviado",
        200,
        200,
    )


def test_dos_procesos_a_la_vez(c, base):
    muchas(base, 60)
    e = confirmar(c, alta(c)).json()
    carteros = [Cartero(base) for _ in range(2)]
    barrera = threading.Barrier(2)

    def trabajar(x: Cartero) -> None:
        barrera.wait(timeout=30)
        for _ in range(60):
            x.vuelta()

    hilos = [threading.Thread(target=trabajar, args=(x,)) for x in carteros]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(timeout=60)
    todos = [m.destinatario for x in carteros for m in x.enviados]
    assert Counter(todos) == Counter(f"p{i}@example.test" for i in range(1, 61))
    assert ver(c, e)["estado"] == "enviado"
    assert [a[1] for a in acciones(base)].count("envio.iniciado") == 1
    for x in carteros:
        x.cerrar()


# ── Detrás de los demás (FR-023, SC-005) ─────────────────────────────────────────────────────


def test_un_correo_de_cuenta_pasa_delante(c, base, cartero):
    muchas(base, 50)
    confirmar(c, alta(c))
    original = cartero.transporte.enviar

    def enviar(mensaje):
        original(mensaje)
        if len(cartero.enviados) == 7:
            otro_correo(cartero)

    cartero.transporte.enviar = enviar
    cartero.repartir()
    assert len(cartero.enviados) == 51
    assert cartero.enviados[7].destinatario == "clave@example.test"


def test_con_muchos_de_siempre_el_envio_ni_empieza(c, base, cartero):
    persona(base, "ana@example.test")
    e = confirmar(c, alta(c)).json()
    for i in range(correo.LOTE + 5):
        otro_correo(cartero, f"x{i}@example.test")
    lote = cartero.vuelta()
    assert (lote.enviados, lote.quedan, ver(c, e)["estado"]) == (correo.LOTE, True, "programado")
    cartero.repartir()
    assert cartero.enviados[-1].destinatario == "ana@example.test"


# ── El ritmo (FR-024, SC-006) ────────────────────────────────────────────────────────────────


def test_en_ningun_minuto_salen_mas_de_los_que_permite(c, base):
    """Varios minutos, con vueltas cada cinco segundos y correos de cuenta entre medias."""
    muchas(base, 40)
    confirmar(c, alta(c))
    cartero = lento(base, 10)
    salidas: list[tuple[datetime, str]] = []
    original = cartero.transporte.enviar

    def enviar(mensaje):
        # Entregarlo también lleva su tiempo.
        cartero.pasar(seconds=0.7)
        original(mensaje)
        salidas.append((cartero.ahora, mensaje.destinatario))

    cartero.transporte.enviar = enviar
    for vuelta in range(80):
        if vuelta % 9 == 0:
            otro_correo(cartero, f"cuenta{vuelta}@example.test")
        cartero.vuelta()
        cartero.pasar(seconds=5)
    del_envio = [t for t, a in salidas if a.startswith("p")]
    assert len(del_envio) == 40
    for i, (t, _) in enumerate(salidas):
        ventana = [a for u, a in salidas[i:] if u < t + timedelta(seconds=60)]
        suyos = sum(a.startswith("p") for a in ventana)
        assert suyos <= 10
        # Los demás cuentan: si salen tres, al envío le quedan siete.
        if suyos and ventana[-1].startswith("p"):
            assert len(ventana) <= 10
    cartero.cerrar()


def test_los_demas_correos_no_esperan_al_ritmo(c, base):
    persona(base, "ana@example.test")
    confirmar(c, alta(c))
    cartero = lento(base, 1)
    for i in range(5):
        otro_correo(cartero, f"x{i}@example.test")
    assert cartero.repartir() == 5
    assert "ana@example.test" not in cartero.quienes()
    cartero.pasar(seconds=61)
    assert cartero.repartir() == 1
    cartero.cerrar()


def test_dos_procesos_no_se_pasan_del_ritmo(c, base):
    muchas(base, 30)
    confirmar(c, alta(c))
    carteros = [lento(base, 7) for _ in range(2)]
    hilos = [threading.Thread(target=lambda x=x: [x.vuelta() for _ in range(10)]) for x in carteros]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(timeout=60)
    assert sum(len(x.enviados) for x in carteros) == 7
    for x in carteros:
        x.cerrar()


@pytest.mark.parametrize("valor", [0, 601, "x"])
def test_un_ritmo_imposible_no_arranca(base, valor):
    with pytest.raises(ValueError):
        lento(base, valor)


# ── Fallos de entrega (US8) ──────────────────────────────────────────────────────────────────


def test_un_fallo_pasajero_se_reintenta_y_uno_definitivo_no(c, base, cartero):
    for n in ("ana", "bea", "cris"):
        persona(base, f"{n}@example.test")
    e = confirmar(c, alta(c)).json()
    cartero.transporte.fallos = [
        ErrorTemporal("SMTPServerDisconnected"),
        ErrorPermanente("SMTPRecipientsRefused (código 550)"),
    ]
    assert cartero.repartir() == 1
    f = ver(c, e)
    assert (f["estado"], f["cifras"]["pendientes"], f["cifras"]["fallidos"]) == ("enviando", 1, 1)
    cartero.pasar(minutes=1)
    assert cartero.repartir() == 1
    f = ver(c, e)
    assert (f["estado"], f["cifras"]["enviados"], f["cifras"]["fallidos"]) == ("enviado", 2, 1)
    assert cartero.quienes() == ["ana@example.test", "cris@example.test"]


def test_con_el_servidor_caido_acaba_en_fallido_tras_todos_los_intentos(c, base, cartero):
    persona(base, "ana@example.test")
    e = confirmar(c, alta(c)).json()
    cartero.transporte.fallos = [ErrorTemporal("ConnectionRefusedError")] * correo.MAX_INTENTOS
    cartero.ahora = madrid(ANIO, 6, 15, 9)
    for _ in range(correo.MAX_INTENTOS):
        assert ver(c, e)["estado"] != "enviado"
        cartero.repartir()
        cartero.pasar(hours=5)
        if not 9 <= cartero.ahora.astimezone(MADRID).hour < 21:
            cartero.pasar(hours=12)
    f = ver(c, e)
    assert (f["estado"], f["cifras"]["fallidos"]) == ("enviado", 1)
    # Sin pasar por el reintento, ya no se toca más.
    assert cartero.repartir() == 0


def test_sin_transporte_no_empieza(c, base, cartero):
    persona(base, "ana@example.test")
    e = confirmar(c, alta(c)).json()
    correo.procesar_lote(cartero.fabrica, TransporteNinguno(), MEDIODIA, ajustes=cartero.ajustes)
    assert ver(c, e)["estado"] == "programado"


def test_con_el_area_apagada_no_sale_nada(c, base):
    """FR-036: ni empieza ni sigue, pero los demás correos sí salen."""
    muchas(base, 3)
    e = confirmar(c, alta(c)).json()
    apagado = Cartero(base)
    apagado.ajustes.area_activa = "no"
    otro_correo(apagado)
    assert apagado.repartir() == 1 and ver(c, e)["estado"] == "programado"
    encendido = lento(base, 2)
    encendido.pasar(minutes=2)
    assert encendido.repartir() == 2
    apagado.pasar(minutes=10)
    assert apagado.repartir() == 0 and ver(c, e)["estado"] == "enviando"
    encendido.pasar(minutes=10)
    assert encendido.repartir() == 1 and ver(c, e)["estado"] == "enviado"
    apagado.cerrar()
    encendido.cerrar()


# ── Lo que ha cambiado desde que se programó (FR-026) ────────────────────────────────────────


def test_con_la_informacion_desactivada_vuelve_a_borrador(c, base, cartero):
    permitir_informacion(base)
    persona(base, "ana@example.test")
    e = confirmar(c, alta(c, categoria="informacion")).json()
    permitir_informacion(base, False)
    assert cartero.repartir() == 0
    f = ver(c, e)
    assert (f["estado"], f["programado_para"]) == ("borrador", None)
    assert f["aviso"] == envios.AVISOS_TEXTO["informacion_desactivada"]
    assert cartero.filas("SELECT count(*) FROM correos") == [(0,)]
    datos = {"aviso": "informacion_desactivada"}
    assert acciones(base)[-1] == ("sistema", "envio.devuelto", datos)


@pytest.mark.parametrize("como", ["retirada", "de socios"])
def test_con_la_publicacion_ya_no_enlazable_vuelve_a_borrador(c, base, cartero, como):
    p = publicado.publicacion(base, audiencia="cuentas")
    persona(base, "ana@example.test")
    e = confirmar(c, alta(c, audiencia="cuentas", publicacion_id=p)).json()
    f = c.get(f"{publicado.PANEL}/{p}").json()
    if como == "retirada":
        publicado.hacer(c, f, "retirar", motivo="Una errata")
    else:
        publicado.cambiar(c, f, audiencia="socios")
    assert cartero.repartir() == 0
    f = ver(c, e)
    assert (f["estado"], f["aviso"]) == (
        "borrador",
        envios.AVISOS_TEXTO["publicacion_no_disponible"],
    )
    assert f["falta"]


def test_ya_empezado_no_se_para_por_eso(c, base):
    """FR-010: apagar el ajuste no lo para. Y la publicación retirada deja de salir (R8)."""
    permitir_informacion(base)
    p = publicado.publicacion(base)
    muchas(base, 3)
    confirmar(c, alta(c, categoria="informacion", publicacion_id=p))
    cartero = lento(base, 1)
    assert cartero.repartir() == 1
    permitir_informacion(base, False)
    f = c.get(f"{publicado.PANEL}/{p}").json()
    publicado.hacer(c, f, "retirar", motivo="Una errata")
    for _ in range(2):
        cartero.pasar(minutes=2)
        assert cartero.repartir() == 1
    primero, *resto = cartero.enviados
    assert "Entrada inventada" in primero.texto and "/asociacion/" in primero.texto
    for m in resto:
        assert "Entrada inventada" not in m.texto and "/asociacion/" not in m.html
    cartero.cerrar()


def test_uno_devuelto_no_impide_que_salga_el_siguiente(c, base, cartero):
    permitir_informacion(base)
    persona(base, "ana@example.test")
    confirmar(c, alta(c, categoria="informacion"))
    e = confirmar(c, alta(c)).json()
    permitir_informacion(base, False)
    assert cartero.repartir() == 1 and ver(c, e)["estado"] == "enviado"


# ── Los demás correos, como siempre (FR-038) ─────────────────────────────────────────────────


def test_los_correos_de_siempre_no_ganan_nada_mas(base, cartero):
    otro_correo(cartero)
    assert cartero.repartir() == 1
    [fila] = cartero.filas(
        "SELECT destinatario, estado, datos, envio_id, motivo_omision, intentado_en FROM correos"
    )
    assert fila == ("clave@example.test", "enviado", {}, None, None, cartero.ahora)
    assert cartero.enviados[0].cabeceras == ()


def test_el_ritmo_no_cuenta_lo_que_no_se_intento(c, base):
    """Quien ya no lo recibe no le quita el turno a nadie."""
    muchas(base, 6)
    confirmar(c, alta(c))
    cartero = lento(base, 2)
    cartero.repartir()
    consultar(
        base,
        "UPDATE cuentas SET acepta_comunicaciones = false WHERE id IN"
        " (SELECT cuenta_id FROM correos WHERE estado = 'pendiente' ORDER BY id LIMIT 2)",
    )
    cartero.pasar(seconds=61)
    assert cartero.repartir() == 2
    assert cartero.filas("SELECT count(*) FROM correos WHERE motivo_omision IS NOT NULL") == [(2,)]
    cartero.cerrar()


def test_la_hora_de_las_pruebas_vale_todo_el_ano():
    assert datetime.now(UTC) < MEDIODIA
