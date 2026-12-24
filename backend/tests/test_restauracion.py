"""Feature 025 · US5: una copia restaurada no repite correos ni devuelve lo retirado (R14; T025)."""

import io
import json
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import cli
from app.services import correo, cuentas, restauracion
from app.services.inventario import CON_DATOS
from tests.automatica import Caso, ajustes
from tests.avisador import DIA, HORA, Avisador, madrid
from tests.conftest import (
    CORREO_CUENTA,
    conceder,
    consultar,
    crear_cuenta,
    entrar,
    entrar_cuenta,
    socio_vigente,
    token_carnet,
)
from tests.copias import copia_de, situaciones
from tests.corredores import en_sesion
from tests.oficina import Cartero, acciones, alta, confirmar, muchas, panel, ver
from tests.pasarela_simulada import PasarelaSimulada
from tests.salidas import en_dias

CLAVE = "clave-corredor-segura"
CAUSA = "copia_restaurada"


def preparar(copia, *, original=None, pasarela=None, ahora=None, **cambios):
    """Como `restore.sh`: con lo que constaba en la base que se sustituye."""
    engine = create_engine(copia)
    try:
        return restauracion.preparar(
            sessionmaker(bind=engine, expire_on_commit=False),
            ajustes(**cambios),
            pasarela,
            restauracion.leer_situaciones(situaciones(original)) if original else [],
            ahora or datetime.now(UTC),
        )
    finally:
        engine.dispose()


def filas(url, sql, **p):
    return [tuple(f) for f in consultar(url, sql, **p)]


# ── La cola (FR-040) ─────────────────────────────────────────────────────────────────────────


def test_ningun_correo_de_la_cola_sale(base_migrada):
    cuenta = crear_cuenta(base_migrada)
    for clave in ("espera", "a-medias", "enviado", "fallido"):
        en_sesion(
            base_migrada,
            lambda db, clave=clave: correo.encolar(
                db,
                CORREO_CUENTA,
                "prueba",
                {"origen": "https://ejemplo.test"},
                cuenta_id=cuenta,
                clave_unica=clave,
            ),
        )
    consultar(
        base_migrada,
        "UPDATE correos SET estado = 'enviando', reclamado_hasta = now(), intentos = 1"
        " WHERE clave_unica = 'a-medias'",
    )
    for estado in ("enviado", "fallido"):
        consultar(base_migrada, "UPDATE correos SET estado = :e WHERE clave_unica = :e", e=estado)
    r = preparar(base_migrada)
    assert (r.correos, r.detenidos, r.devueltos) == (2, 0, 0)
    assert dict(filas(base_migrada, "SELECT clave_unica, estado FROM correos")) == {
        "espera": "cancelado",
        "a-medias": "cancelado",
        "enviado": "enviado",
        "fallido": "fallido",
    }
    # Los cancelados tampoco conservan su enlace.
    assert filas(
        base_migrada,
        "SELECT DISTINCT datos::text, reclamado_hasta FROM correos WHERE estado = 'cancelado'",
    ) == [("{}", None)]
    c = Cartero(base_migrada)
    assert c.repartir() == 0
    c.cerrar()


def test_un_envio_a_medias_se_detiene_y_uno_vencido_vuelve_a_borrador(base_con_admin):
    base = base_con_admin
    muchas(base, 5)
    cartero = Cartero(base, correo_max_por_minuto=2)

    def mover(e, cuando):
        consultar(
            base,
            "UPDATE envios SET programado_para = :t WHERE id = :e",
            t=cuando,
            e=e["id"],
        )

    with panel(base) as c:
        a_medias, vencido, futuro, terminado = (alta(c) for _ in range(4))
        for e in (vencido, futuro):
            assert confirmar(c, e, "programar", cuando=en_dias(30)).status_code == 200
            mover(e, cartero.ahora + DIA)
        for e, vueltas in ((terminado, 3), (a_medias, 1)):
            assert confirmar(c, e).status_code == 200
            for _ in range(vueltas):
                cartero.pasar(minutes=2)
                cartero.repartir()
        mover(vencido, cartero.ahora - HORA)
        mover(futuro, cartero.ahora + HORA)
        assert len(cartero.enviados) == 7  # los cinco del primero y dos del segundo
        r = preparar(base, ahora=cartero.ahora)
        assert (r.correos, r.detenidos, r.devueltos) == (3, 1, 1)
        assert entrar(c).status_code == 200  # las sesiones de la copia se han cerrado
        f = ver(c, a_medias["id"])
        assert f["estado"] == "detenido" and f["terminado_en"]
        assert (f["cifras"]["enviados"], f["cifras"]["pendientes"]) == (2, 0)
        assert ver(c, vencido["id"])["estado"] == "borrador"
        assert ver(c, futuro["id"])["estado"] == "programado"
        assert ver(c, terminado["id"])["estado"] == "enviado"
        # El programado para después sale a su hora, una vez; el borrador espera a una persona.
        for _ in range(12):
            cartero.pasar(minutes=10)
            cartero.repartir()
        assert len(cartero.enviados) == 7 + 5
        assert confirmar(c, ver(c, vencido["id"])).status_code == 200
    cartero.cerrar()
    ultimas = [a for a in acciones(base) if a[2].get("causa") == CAUSA]
    assert sorted((a[0], a[1]) for a in ultimas) == [
        ("sistema", "envio.detenido"),
        ("sistema", "envio.devuelto"),
    ]


# ── Los avisos de la cuota (R14: «después de la copia» no se repite) ─────────────────────────

INICIO = madrid(2027, 3, 10, 18, 30)
FIN = madrid(2028, 3, 10, 18, 30)


@pytest.mark.parametrize("hora", [3, 12, 23])
def test_un_recordatorio_enviado_tras_la_copia_no_se_repite(avisador, hora):
    """También si se restaura de noche, cuando los avisos esperan a las 9:00."""
    socio_vigente(avisador.base, ahora=INICIO)
    avisador.engine.dispose()
    with copia_de(avisador.base) as copia:
        assert len(avisador.recorrer(FIN - 31 * DIA, FIN - 8 * DIA)) == 1  # el de 30 días
        preparar(copia, ahora=madrid(2028, 3, 2, hora))
        b = Avisador(copia)
        assert b.resumen() == [("vencimiento", 30, "omitido", CAUSA)]
        salidas = b.recorrer(madrid(2028, 3, 2, hora) + HORA / 2, FIN - HORA)
        b.cerrar()
        # Solo los que aún no habían llegado: 7 días antes y la víspera.
        assert [m.date().isoformat() for m, _ in salidas] == ["2028-03-03", "2028-03-09"]


def test_un_aviso_que_estaba_en_la_cola_no_sale(avisador):
    socio_vigente(avisador.base, ahora=INICIO)
    ahora = madrid(2028, 3, 3, 12)
    avisador.lote(ahora)
    r = preparar(avisador.base, ahora=ahora)
    assert r.correos == 1
    assert avisador.resumen()[0] == ("vencimiento", 7, "omitido", CAUSA)
    assert avisador.recorrer(ahora, ahora + 12 * HORA) == []


# ── Los números que salen fuera ──────────────────────────────────────────────────────────────


def test_los_numeros_dados_tras_la_copia_no_se_repiten(base_migrada):
    """El QR, el enlace de baja y el cliente de Stripe salen del número: no pueden cambiar de
    persona."""
    socio_vigente(base_migrada)
    with copia_de(base_migrada) as copia:
        otra = crear_cuenta(base_migrada, "berta@example.test")
        socia = conceder(base_migrada, otra)
        qr = token_carnet(base_migrada, socia["socio_id"])
        preparar(copia, original=base_migrada)
        nueva = crear_cuenta(copia, "carla@example.test")
        con_carnet = conceder(copia, nueva)
        assert nueva > otra
        assert token_carnet(copia, con_carnet["socio_id"]) != qr
        assert not filas(
            copia,
            "SELECT 1 FROM carnets WHERE token_hash IN"
            " (SELECT encode(sha256(convert_to(:t, 'UTF8')), 'hex'))",
            t=qr,
        )
        # Una segunda restauración, sin altas entre medias, tampoco los repite.
        preparar(copia)
        assert crear_cuenta(copia, "dora@example.test") > nueva + restauracion.MARGEN


def test_se_apartan_todas_las_tablas_con_numero_fuera(base_migrada):
    leer = (
        "SELECT sequencename, coalesce(last_value, 0) FROM pg_sequences WHERE schemaname = 'public'"
    )
    antes = dict(filas(base_migrada, leer))
    preparar(base_migrada)
    movidas = {s for s, v in filas(base_migrada, leer) if v - antes[s] >= restauracion.MARGEN}
    assert movidas == {f"{t}_id_seq" for t in restauracion.CON_NUMERO_FUERA}


# ── Lo que la persona ya había retirado ──────────────────────────────────────────────────────


def test_quien_se_dio_de_baja_tras_la_copia_vuelve_a_estarlo(base_migrada):
    caso = Caso(base_migrada)
    suscripcion = caso.activar()
    otra = crear_cuenta(base_migrada, "berta@example.test", nombre="Berta")
    with copia_de(base_migrada) as copia:
        assert caso.post("/api/area/yo/baja", password=CLAVE, motivo="Me mudo").status_code == 200
        r = preparar(copia, original=base_migrada, pasarela=caso.pasarela)
        assert (r.bajas, r.permisos, r.sin_repetir, r.errores_stripe) == (1, 0, {}, 0)
        [(estado, nombre, direccion)] = filas(
            copia, "SELECT estado, nombre, correo FROM cuentas WHERE id = :c", c=caso.cuenta
        )
        assert (estado, nombre) == ("baja", "") and CORREO_CUENTA not in direccion
        assert filas(copia, "SELECT nombre FROM cuentas WHERE id = :c", c=otra) == [("Berta",)]
        # La renovación termina otra vez y Stripe confirma que ya no hay cargos.
        assert filas(
            copia, "SELECT situacion, motivo_fin, cancelacion_pendiente FROM suscripciones"
        ) == [("terminada", "baja", False)]
        assert caso.pasarela.suscripciones[suscripcion].estado == "canceled"
        [(actor, motivo, datos)] = filas(
            copia, "SELECT actor_tipo, motivo, datos FROM auditoria WHERE accion = 'cuenta.baja'"
        )
        assert (actor, motivo, datos) == ("sistema", None, {"causa": CAUSA})
        for tabla in set(CON_DATOS) - {"clasificacion_filas"}:
            suyo = filas(copia, f'SELECT t::text FROM "{tabla}" t')  # noqa: S608
            assert CORREO_CUENTA not in json.dumps(suyo, ensure_ascii=False), tabla
    caso.cerrar()


def test_los_permisos_retirados_siguen_retirados(base_migrada):
    quien = crear_cuenta(base_migrada)
    consultar(
        base_migrada,
        "UPDATE cuentas SET acepta_comunicaciones = true, acepta_comunicaciones_en = now(),"
        " visible_en_listados = true, visible_en_listados_en = now()",
    )
    leer = "SELECT acepta_comunicaciones, visible_en_listados FROM cuentas WHERE id = :c"
    with copia_de(base_migrada) as copia:
        assert preparar(copia, original=base_migrada).permisos == 0
        assert filas(copia, leer, c=quien) == [(True, True)]
        consultar(
            base_migrada,
            "UPDATE cuentas SET acepta_comunicaciones = false, acepta_comunicaciones_en = now()",
        )
        assert preparar(copia, original=base_migrada).permisos == 1
        assert filas(copia, leer, c=quien) == [(False, True)]
        assert filas(
            copia, "SELECT actor_tipo, datos FROM auditoria WHERE accion = 'cuenta.consentimiento'"
        ) == [
            ("sistema", {"consentimiento": "comunicaciones", "valor": False, "origen": CAUSA}),
        ]


def test_la_situacion_de_otra_cuenta_con_el_mismo_numero_no_cuenta(base_migrada):
    """Una copia de otra instalación: el número coincide, la persona no."""
    quien = crear_cuenta(base_migrada)
    ajena = f"{quien}|2020-01-01 10:00:00+00|t|f|f"
    desconocida = "999|2020-01-01 10:00:00+00|t|f|f"
    engine = create_engine(base_migrada)
    r = restauracion.preparar(
        sessionmaker(bind=engine, expire_on_commit=False),
        ajustes(),
        None,
        restauracion.leer_situaciones([ajena, desconocida, "\n"]),
        datetime.now(UTC),
    )
    engine.dispose()
    assert (r.bajas, r.sin_repetir) == (0, {})
    assert filas(base_migrada, "SELECT estado FROM cuentas") == [("activa",)]


def test_una_baja_que_falla_no_deja_usar_la_copia(base_migrada, monkeypatch):
    """`restore.sh` deshace: si siguiera, volverían los datos de quien se fue (FR-040)."""
    una, otra = crear_cuenta(base_migrada), crear_cuenta(base_migrada, "berta@example.test")
    with copia_de(base_migrada) as copia:
        for c in (una, otra):
            en_sesion(
                base_migrada,
                lambda db, c=c: cuentas.repetir_baja(db, cuentas.obtener_cuenta(db, c), "prueba"),
            )
        buena = cuentas.repetir_baja

        def falla(db, cuenta, causa):
            if cuenta.id == una:
                raise RuntimeError("ana@example.test")
            buena(db, cuenta, causa)

        monkeypatch.setattr(cuentas, "repetir_baja", falla)
        r = preparar(copia, original=base_migrada)
        assert (r.bajas, r.sin_repetir) == (1, {una: "RuntimeError"})
        estados = dict(filas(copia, "SELECT id, estado FROM cuentas"))
        assert estados == {una: "activa", otra: "baja"}

        dicho = []
        engine = create_engine(copia)
        entrada = io.StringIO("\n".join(situaciones(base_migrada)))
        assert cli._tras_restaurar(engine, entrada, dicho.append) == cli.ERROR
        engine.dispose()
        assert f"{una} (RuntimeError)" in dicho[-2]
        assert "ana@example.test" not in "".join(dicho)


def test_las_sesiones_del_panel_se_cierran(cliente_admin, base_con_admin):
    assert cliente_admin.get("/api/admin/area/cuentas").status_code == 200
    r = preparar(base_con_admin)
    assert r.sesiones >= 1
    assert cliente_admin.get("/api/admin/area/cuentas").status_code == 401
    assert filas(base_con_admin, "SELECT count(*) FROM sesiones WHERE revocada_en IS NULL") == [
        (0,)
    ]


def test_las_sesiones_del_area_se_cierran(cliente_cuenta, base_con_cuenta):
    assert entrar_cuenta(cliente_cuenta).status_code == 200
    assert cliente_cuenta.get("/api/area/yo").status_code == 200
    assert preparar(base_con_cuenta).sesiones >= 1
    assert cliente_cuenta.get("/api/area/yo").status_code == 401


# ── Stripe ───────────────────────────────────────────────────────────────────────────────────


def test_un_cobro_posterior_a_la_copia_se_recupera_sin_repetir_su_correo(base_migrada):
    caso = Caso(base_migrada)
    hace_un_ano = datetime.now(UTC) - timedelta(days=366)
    suscripcion = caso.activar(ahora=hace_un_ano)
    with copia_de(base_migrada) as copia:
        caso.renovar(suscripcion)
        assert len(caso.anualidades()) == 2
        r = preparar(copia, original=base_migrada, pasarela=caso.pasarela)
        assert r.errores_stripe == 0
        assert filas(copia, "SELECT inicio, fin FROM anualidades ORDER BY inicio") == [
            (a["inicio"], a["fin"]) for a in caso.anualidades()
        ]
        assert not filas(copia, "SELECT 1 FROM correos WHERE estado IN ('pendiente', 'enviando')")
        b = Avisador(copia)
        assert b.hora(datetime.now(UTC).replace(hour=11)) == 0
        b.cerrar()
    caso.cerrar()


def test_sin_stripe_se_vacia_la_cola_y_se_avisa(base_migrada, monkeypatch):
    caso = Caso(base_migrada)
    caso.activar()
    consultar(base_migrada, "UPDATE suscripciones SET periodo_fin = now() - interval '1 day'")
    monkeypatch.setattr(cli, "get_settings", ajustes)
    monkeypatch.setattr(cli, "pasarela_de", lambda s: PasarelaSimulada())  # no conoce nada
    codigo, texto = ejecutar(base_migrada)
    assert codigo == 0, texto
    assert "ATENCIÓN: Stripe ha fallado" in texto
    assert not filas(base_migrada, "SELECT 1 FROM correos WHERE estado = 'pendiente'")
    caso.cerrar()


# ── La orden ─────────────────────────────────────────────────────────────────────────────────


def ejecutar(url, *args, entrada=""):
    salida = io.StringIO()
    codigo = cli.main(
        ["tras-restaurar", *args], database_url=url, entrada=io.StringIO(entrada), salida=salida
    )
    return codigo, salida.getvalue()


def test_la_orden_dice_cuanto_y_deja_constancia(base_migrada):
    quien = crear_cuenta(base_migrada)
    en_sesion(
        base_migrada,
        lambda db: correo.encolar(db, CORREO_CUENTA, "prueba", {}, cuenta_id=quien),
    )
    [linea] = situaciones(base_migrada)
    codigo, texto = ejecutar(base_migrada, "--situaciones", entrada=linea.replace("|f|", "|t|", 1))
    assert codigo == 0
    assert texto == (
        "Correos cancelados: 0. Envíos detenidos: 0. Envíos devueltos a borrador: 0.\n"
        "Bajas repetidas: 1. Permisos retirados otra vez: 0. Sesiones cerradas: 0.\n"
    )
    [(actor, entidad, datos)] = filas(
        base_migrada,
        "SELECT actor_tipo, entidad, datos FROM auditoria WHERE accion = 'copia.restaurada'",
    )
    assert (actor, entidad, datos["bajas"]) == ("sistema", "copia", 1)
    assert CORREO_CUENTA not in texto


@pytest.mark.parametrize("linea", ["hola", "1|ayer|t|f|f", "1|2026-01-01 10:00:00+00|t|f"])
def test_si_no_se_entiende_la_entrada_no_cambia_nada(base_migrada, linea):
    quien = crear_cuenta(base_migrada)
    en_sesion(
        base_migrada,
        lambda db: correo.encolar(db, CORREO_CUENTA, "prueba", {}, cuenta_id=quien),
    )
    codigo, texto = ejecutar(base_migrada, "--situaciones", entrada=linea)
    assert codigo == 2 and "no se ha cambiado nada" in texto
    assert filas(base_migrada, "SELECT estado FROM correos") == [("pendiente",)]


def test_repetirla_no_cambia_nada(base_con_admin):
    base = base_con_admin
    socio_vigente(base)
    muchas(base, 3)
    with panel(base) as c:
        confirmar(c, alta(c))
        ejecutar(base)
        leer = (
            "SELECT 'c' || id || estado || coalesce(motivo_omision, '') FROM correos UNION ALL"
            " SELECT 'e' || id || estado || version FROM envios UNION ALL"
            " SELECT 'a' || id || estado FROM avisos ORDER BY 1"
        )
        antes = filas(base, leer)
        codigo, texto = ejecutar(base)
    assert codigo == 0 and "Correos cancelados: 0." in texto
    assert filas(base, leer) == antes


def test_una_base_sin_nadie_se_prepara_sin_errores(base_migrada):
    assert ejecutar(base_migrada)[0] == 0
