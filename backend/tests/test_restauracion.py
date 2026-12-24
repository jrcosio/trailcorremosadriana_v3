"""Feature 025 · US5: una copia restaurada no repite correos ni devuelve lo retirado (R14; T025)."""

import io
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app import cli
from app.core.seguridad import hash_password
from app.services import (
    administradores,
    carnets,
    correo,
    cuentas,
    designaciones,
    membresia,
    restauracion,
)
from app.services.inventario import CON_DATOS
from app.services.situacion import Persona, Situacion
from tests.automatica import Caso, ajustes
from tests.avisador import DIA, HORA, Avisador, madrid
from tests.conftest import (
    CORREO_CUENTA,
    aplicar_migraciones,
    conceder,
    consultar,
    crear_admin,
    crear_cliente,
    crear_cuenta,
    entrar,
    entrar_cuenta,
    secreto_de_pruebas,
    socio_vigente,
    token_carnet,
)
from tests.copias import copia_de, situacion_de
from tests.corredores import en_sesion
from tests.oficina import Cartero, acciones, alta, confirmar, muchas, panel, ver
from tests.pasarela_simulada import PasarelaSimulada
from tests.salidas import en_dias, organizador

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
            situacion_de(original, copia) if original else Situacion(),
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
        r = preparar(base, original=base, ahora=cartero.ahora)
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


def test_un_envio_cancelado_o_enviado_tras_la_copia_no_sale(base_con_admin):
    """La copia aún lo tiene programado: saldría lo que alguien decidió parar, o por segunda vez."""
    base = base_con_admin
    muchas(base, 2)
    with panel(base) as c:
        sigue, cancelado, movido, enviado = (alta(c) for _ in range(4))
        for e in (sigue, cancelado, movido, enviado):
            assert confirmar(c, e, "programar", cuando=en_dias(30)).status_code == 200
    with copia_de(base) as copia:
        cambios = {
            cancelado["id"]: "estado = 'borrador', programado_para = NULL",
            movido["id"]: "programado_para = programado_para + interval '1 day'",
            enviado["id"]: "estado = 'enviado', iniciado_en = now(), terminado_en = now()",
        }
        for i, cambio in cambios.items():
            consultar(base, f"UPDATE envios SET {cambio} WHERE id = :e", e=i)  # noqa: S608
        assert preparar(copia, original=base).devueltos == 3
        leer = "SELECT id, estado FROM envios"
        assert dict(filas(copia, leer)) == dict.fromkeys(cambios, "borrador") | {
            sigue["id"]: "programado"
        }
        # Sin la base que se sustituye no se sabe qué fue de él: lo decide una persona.
        assert preparar(copia).devueltos == 1
        assert set(dict(filas(copia, leer)).values()) == {"borrador"}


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


def test_el_numero_de_socio_no_se_repite(base_migrada):
    """Lo lleva impreso el carnet: el de quien se asoció después de la copia no es para otro."""
    leer = "SELECT max(numero) FROM socios"
    socio_vigente(base_migrada)
    with copia_de(base_migrada) as copia:
        socio_vigente(base_migrada, "berta@example.test")
        [(ultimo,)] = filas(base_migrada, leer)
        preparar(copia, original=base_migrada)
        socio_vigente(copia, "carla@example.test")
        assert filas(copia, leer) == [(ultimo + 1,)]
        # Y nunca hacia atrás: la base que se sustituye puede ir por detrás de la copia.
        preparar(copia, original=base_migrada)
        socio_vigente(copia, "dora@example.test")
        assert filas(copia, leer) == [(ultimo + 2,)]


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
    antigua = datetime(2020, 1, 1, tzinfo=UTC)
    otras = [Persona(i, antigua, "baja", None, False, False, "otra") for i in (quien, 999)]
    engine = create_engine(base_migrada)
    r = restauracion.preparar(
        sessionmaker(bind=engine, expire_on_commit=False),
        ajustes(),
        None,
        Situacion(cuentas=otras),
        datetime.now(UTC),
    )
    engine.dispose()
    assert (r.bajas, r.claves, r.sin_repetir) == (0, 0, {})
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
        base = make_url(base_migrada).database
        assert cli._tras_restaurar(engine, base, dicho.append) == cli.ERROR
        engine.dispose()
        assert f"{una} (RuntimeError)" in dicho[-2]
        assert "ana@example.test" not in "".join(dicho)


# ── Los accesos que la asociación, o la propia persona, había cortado ────────────────────────


def test_los_accesos_cortados_tras_la_copia_siguen_cortados(base_con_admin):
    base = base_con_admin
    caso = Caso(base)
    caso.activar()
    socia = socio_vigente(base, "berta@example.test")
    olga = organizador(base)
    qr = token_carnet(base, socia["socio_id"])
    with copia_de(base) as copia:
        admin = 1
        motivo = "Un motivo inventado"
        version = "SELECT version FROM {} WHERE id = :i"
        [(v_cuenta,)] = filas(base, version.format("cuentas"), i=caso.cuenta)
        [(v_socio,)] = filas(base, version.format("socios"), i=socia["socio_id"])
        [(designacion,)] = filas(base, "SELECT id FROM designaciones_organizador")

        def cortar(db):
            cuentas.suspender(db, caso.cuenta, admin, motivo, v_cuenta)
            membresia.suspender(db, socia["socio_id"], motivo, v_socio, admin)
            membresia.regenerar_carnet(
                db, socia["socio_id"], motivo, admin, secreto_de_pruebas(base)
            )
            designaciones.revocar(db, designacion, admin, motivo)

        en_sesion(base, cortar)
        r = preparar(copia, original=base, pasarela=caso.pasarela)
        assert (r.accesos, r.bajas, r.sin_repetir) == (4, 0, {})
        leer = "SELECT id, motivo_suspension FROM {} WHERE suspendid{}_en IS NOT NULL"
        assert filas(copia, leer.format("cuentas", "a")) == [(caso.cuenta, motivo)]
        assert filas(copia, leer.format("socios", "o")) == [(socia["socio_id"], motivo)]
        assert filas(
            copia, "SELECT cuenta_id, motivo, revocada_en IS NULL FROM designaciones_organizador"
        ) == [(olga, motivo, False)]
        # Tampoco se le vuelve a cobrar: la renovación termina, también en Stripe.
        assert filas(copia, "SELECT situacion, motivo_fin FROM suscripciones") == [
            ("terminada", "cuenta_suspendida")
        ]
        # Su primer carnet ya no vale; al volver a abrir el área recibe otro.
        assert not filas(
            copia,
            "SELECT 1 FROM carnets WHERE socio_id = :s AND revocado_en IS NULL",
            s=socia["socio_id"],
        )
        with crear_cliente(copia) as c:
            assert c.get(f"/api/area/verificar/{qr}").json()["resultado"] == "no_activo"
            assert entrar_cuenta(c).status_code == 403
        assert filas(
            copia,
            "SELECT accion, actor_tipo, datos ->> 'causa' FROM auditoria WHERE accion IN"
            " ('cuenta.suspendida', 'socio.suspendido', 'carnet.revocado', 'organizador.revocado')"
            " ORDER BY accion",
        ) == [
            ("carnet.revocado", "sistema", CAUSA),
            ("cuenta.suspendida", "sistema", CAUSA),
            ("organizador.revocado", "sistema", CAUSA),
            ("socio.suspendido", "sistema", CAUSA),
        ]
        # Repetirla no encuentra nada más que cortar.
        assert preparar(copia, original=base).accesos == 0
    caso.cerrar()


def test_vale_la_ultima_contrasena_y_no_la_de_la_copia(base_migrada):
    """Pudo cambiarse porque la sabía otra persona."""
    quien = crear_cuenta(base_migrada)
    invitada = crear_cuenta(base_migrada, "berta@example.test")
    with copia_de(base_migrada) as copia:
        nueva = "otra-clave-bien-larga"
        consultar(
            base_migrada,
            "UPDATE cuentas SET hash_password = :h",
            h=hash_password(nueva),
        )
        consultar(
            copia,
            "UPDATE cuentas SET condiciones_aceptadas_en = NULL, condiciones_version = NULL,"
            " invitada_en = now() WHERE id = :c",
            c=invitada,
        )
        antes = filas(copia, "SELECT hash_password FROM cuentas WHERE id = :c", c=invitada)
        assert preparar(copia, original=base_migrada).claves == 1
        assert filas(copia, "SELECT hash_password FROM cuentas WHERE id = :c", c=invitada) == antes
        with crear_cliente(copia) as c:
            assert entrar_cuenta(c).status_code == 401
            assert entrar_cuenta(c, password=nueva).status_code == 200
        assert filas(
            copia,
            "SELECT entidad_id, datos FROM auditoria WHERE accion = 'cuenta.password_cambiada'",
        ) == [(str(quien), {"causa": CAUSA})]


def test_quien_ya_no_entraba_en_el_panel_sigue_sin_entrar(base_con_admin):
    crear_admin(base_con_admin, "otra")
    with copia_de(base_con_admin) as copia:
        en_sesion(base_con_admin, lambda db: administradores.desactivar(db, "otra"))
        en_sesion(
            base_con_admin,
            lambda db: administradores.restablecer_password(db, "admin", "una-clave-nueva-larga"),
        )
        r = preparar(copia, original=base_con_admin)
        assert (r.accesos, r.claves) == (1, 1)
        with crear_cliente(copia) as c:
            assert entrar(c, "otra").status_code == 401
            assert entrar(c).status_code == 401
            assert entrar(c, password="una-clave-nueva-larga").status_code == 200


def test_si_un_acceso_no_se_puede_cortar_la_copia_no_se_usa(base_migrada, monkeypatch):
    socia = socio_vigente(base_migrada)
    with copia_de(base_migrada) as copia:
        consultar(base_migrada, "UPDATE carnets SET revocado_en = now()")

        def falla(*a):
            raise RuntimeError

        monkeypatch.setattr(carnets, "repetir_revocacion", falla)
        r = preparar(copia, original=base_migrada)
        assert (r.accesos, r.sin_repetir) == (0, {socia["cuenta_id"]: "RuntimeError"})


@pytest.mark.parametrize("revision", ["0010", "0011", "0012", "0018"])
def test_se_lee_una_base_anterior_al_area_o_de_una_version_antigua(base_temporal, revision):
    nombre = next(p.stem for p in Path("alembic/versions").glob(f"{revision}_*.py"))
    aplicar_migraciones(base_temporal, nombre)
    crear_admin(base_temporal)
    antes = situacion_de(base_temporal, None)
    assert len(antes.administradores) == 1
    assert (antes.cuentas, antes.ultimo_socio, antes.programados) == ([], 0, frozenset())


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


def ejecutar(url, *args):
    salida = io.StringIO()
    codigo = cli.main(["tras-restaurar", *args], database_url=url, salida=salida)
    return codigo, salida.getvalue()


def test_la_orden_dice_cuanto_y_deja_constancia(base_con_admin):
    base = base_con_admin
    quien = crear_cuenta(base)
    with copia_de(base) as copia:
        en_sesion(
            base, lambda db: cuentas.repetir_baja(db, cuentas.obtener_cuenta(db, quien), "prueba")
        )
        with panel(base) as c:
            e = alta(c)
        codigo, texto = ejecutar(copia, "--sustituida", make_url(base).database)
        assert codigo == 0, texto
        assert texto == (
            "Correos cancelados: 0. Envíos detenidos: 0. Envíos devueltos a borrador: 0.\n"
            "Bajas repetidas: 1. Permisos retirados otra vez: 0. Accesos cortados otra vez: 0. "
            "Contraseñas al día: 0. Sesiones cerradas: 0.\n"
            "La administración hizo esto después de la copia y ya no consta. Repásalo:\n"
            f"  envio.creado: {e['id']}\n"
        )
        [(actor, entidad, datos)] = filas(
            copia,
            "SELECT actor_tipo, entidad, datos FROM auditoria WHERE accion = 'copia.restaurada'",
        )
        assert (actor, entidad, datos["bajas"]) == ("sistema", "copia", 1)
        assert CORREO_CUENTA not in texto


def test_si_no_se_puede_leer_la_que_se_sustituye_no_cambia_nada(base_migrada):
    """No se confunde con que no hubiera cuentas: volverían las bajas sin avisar."""
    quien = crear_cuenta(base_migrada)
    en_sesion(
        base_migrada,
        lambda db: correo.encolar(db, CORREO_CUENTA, "prueba", {}, cuenta_id=quien),
    )
    codigo, texto = ejecutar(base_migrada, "--sustituida", "trail_test_no_existe")
    assert codigo == cli.ERROR
    assert "No se ha podido leer la base que se sustituye (OperationalError)" in texto
    assert "--sin-repetir-bajas" in texto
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
