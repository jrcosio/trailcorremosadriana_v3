"""Feature 025 · US10: la limpieza diaria de datos (FR-034 a FR-036, R10 y R11; T017)."""

import io
import threading
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import cli
from app.core.seguridad import huella
from app.models import Base
from app.services import cuentas, limpieza, lotes
from app.storage import AlmacenamientoNoDisponible
from app.storage.local import AlmacenamientoLocal
from tests.conftest import (
    PASSWORD_CUENTA,
    conceder,
    consultar,
    crear_admin,
    crear_cliente,
    crear_cuenta,
    entrar_cuenta,
    pago_pendiente,
)

# 13 meses antes es el 31-01-2027; 30 días antes, el 29-01-2028.
AHORA = datetime(2028, 2, 28, 5, 20, tzinfo=UTC)
RASTRO = AHORA - timedelta(days=30)
REGISTRO = datetime(2027, 1, 28, 5, 20, tzinfo=UTC)
SEGUNDO = timedelta(seconds=1)


class Limpiador:
    def __init__(self, avisador, carpeta) -> None:
        self.a = avisador
        self.base = avisador.base
        self.almacen = AlmacenamientoLocal(str(carpeta))

    def pasar(self, ahora: datetime = AHORA, simular: bool = False) -> dict[str, int]:
        r = limpieza.limpiar(self.a.fabrica, self.a.ajustes, self.almacen, ahora, simular)
        assert r.fallos == []
        return r.borrado

    def sql(self, sentencia: str, **p):
        return consultar(self.base, sentencia, **p)

    def cuantas(self, tabla: str, donde: str = "true") -> int:
        return self.sql(f"SELECT count(*) FROM {tabla} WHERE {donde}")[0][0]  # noqa: S608

    def sin_confirmar(self, correo: str = "nadie@example.test", creada=RASTRO - SEGUNDO) -> int:
        cuenta = crear_cuenta(self.base, correo, verificada=False)
        self.sql("UPDATE cuentas SET creado_en = :c WHERE id = :i", c=creada, i=cuenta)
        return cuenta

    def enlace(self, cuenta: int, *, creado, expira, usado=None, token: str | None = None) -> str:
        token = token or uuid.uuid4().hex
        self.sql(
            "INSERT INTO tokens_cuenta (cuenta_id, proposito, token_hash, creado_en, expira_en, "
            "usado_en) VALUES (:c, 'verificar_correo', :h, :cr, :e, :u)",
            c=cuenta,
            h=huella(token),
            cr=creado,
            e=expira,
            u=usado,
        )
        return token

    def correo(self, estado: str, *, cuando, cuenta: int | None = None, **otros) -> int:
        valores = {
            "destinatario": "ana@example.test",
            "plantilla": "verificar_correo",
            "estado": estado,
            "cuenta_id": cuenta,
            "creado_en": cuando,
            "disponible_en": cuando,
            **otros,
        }
        columnas, marcas = ", ".join(valores), ", ".join(f":{c}" for c in valores)
        return self.sql(
            f"INSERT INTO correos ({columnas}) VALUES ({marcas}) RETURNING id",  # noqa: S608
            **valores,
        )[0][0]

    def aviso(self, cuando: datetime, pago: int | None = None) -> int:
        return self.sql(
            "INSERT INTO eventos_stripe (stripe_event_id, tipo, pago_id, modo_real, estado, "
            "recibido_en, procesado_en) VALUES (:e, 'checkout.session.completed', :p, false, "
            "'procesado', :c, :c) RETURNING id",
            e=f"evt_{uuid.uuid4().hex}",
            p=pago,
            c=cuando,
        )[0][0]


@pytest.fixture
def limpiador(avisador, tmp_path) -> Limpiador:
    return Limpiador(avisador, tmp_path)


# ── Sesiones, enlaces y contadores ───────────────────────────────────────────────────────────


def _sesion(li: Limpiador, tabla: str, dueno: tuple[str, int], expira, revocada=None) -> None:
    li.sql(
        f"INSERT INTO {tabla} ({dueno[0]}, token_hash, csrf_hash, expira_en, revocada_en) "  # noqa: S608
        "VALUES (:d, :t, 'x', :e, :r)",
        d=dueno[1],
        t=uuid.uuid4().hex,
        e=expira,
        r=revocada,
    )


@pytest.mark.parametrize("tabla", ["sesiones_cuenta", "sesiones"])
def test_las_sesiones_treinta_dias_despues_de_caducar_o_cerrarse(limpiador, tabla):
    if tabla == "sesiones":
        crear_admin(limpiador.base)
        dueno = ("administrador_id", limpiador.sql("SELECT id FROM administradores")[0][0])
    else:
        dueno = ("cuenta_id", crear_cuenta(limpiador.base))
    futuro = AHORA + timedelta(days=5)
    _sesion(limpiador, tabla, dueno, RASTRO - SEGUNDO)
    _sesion(limpiador, tabla, dueno, futuro, RASTRO - SEGUNDO)
    for expira, revocada in ((RASTRO, None), (futuro, RASTRO), (futuro, None)):
        _sesion(limpiador, tabla, dueno, expira, revocada)
    assert limpiador.pasar()["sesiones"] == 2
    assert limpiador.cuantas(tabla) == 3
    assert limpiador.pasar()["sesiones"] == 0


def test_los_enlaces_treinta_dias_despues_de_caducar_o_usarse(limpiador):
    cuenta = crear_cuenta(limpiador.base)
    antes = RASTRO - timedelta(days=2)
    futuro = AHORA + timedelta(days=5)
    limpiador.enlace(cuenta, creado=antes, expira=RASTRO - SEGUNDO)
    limpiador.enlace(cuenta, creado=antes, expira=futuro, usado=RASTRO - SEGUNDO)
    limpiador.enlace(cuenta, creado=antes, expira=RASTRO)
    limpiador.enlace(cuenta, creado=antes, expira=futuro, usado=RASTRO)
    assert limpiador.pasar()["enlaces"] == 2
    assert limpiador.cuantas("tokens_cuenta") == 2


@pytest.mark.parametrize(("minutos_panel", "ventana"), [(15, 60), (180, 180)])
def test_los_contadores_que_ya_no_frenan_a_nadie(limpiador, minutos_panel, ventana):
    limpiador.a.ajustes = limpiador.a.ajustes.model_copy(
        update={"login_ventana_minutos": minutos_panel}
    )
    limite = AHORA - timedelta(minutes=ventana)
    for clave, inicio in (("viejo", limite - SEGUNDO), ("vale", limite)):
        limpiador.sql("INSERT INTO limites_login VALUES (:c, 3, :i)", c=clave, i=inicio)
    assert limpiador.pasar()["limites"] == 1
    assert limpiador.sql("SELECT clave FROM limites_login") == [("vale",)]


# ── Cuentas sin confirmar (FR-035) ───────────────────────────────────────────────────────────


def test_se_borra_la_que_nunca_confirmo_y_no_queda_su_direccion(limpiador):
    cuenta = limpiador.sin_confirmar()
    viejo = RASTRO - timedelta(days=1)
    limpiador.enlace(cuenta, creado=viejo, expira=AHORA)
    _sesion(limpiador, "sesiones_cuenta", ("cuenta_id", cuenta), AHORA + timedelta(days=1))
    limpiador.correo("enviado", cuando=viejo, cuenta=cuenta, enviado_en=viejo)
    limpiador.correo("fallido", cuando=viejo, cuenta=cuenta)

    assert limpiador.pasar()["cuentas"] == 1
    assert limpiador.cuantas("cuentas") == 0
    assert limpiador.cuantas("tokens_cuenta") == limpiador.cuantas("sesiones_cuenta") == 0
    assert limpiador.sql("SELECT destinatario, cuenta_id FROM correos") == [("", None)] * 2
    [fila] = limpiador.a.filas("SELECT * FROM auditoria")
    assert (fila["accion"], fila["actor_tipo"], fila["entidad_id"], fila["datos"]) == (
        "cuenta.eliminada",
        "sistema",
        str(cuenta),
        {"motivo": "sin_confirmar"},
    )
    # La persona puede volver a registrarse con la misma dirección.
    crear_cuenta(limpiador.base, "nadie@example.test", verificada=False)


@pytest.mark.parametrize(
    "cambio",
    [
        "creado_en = '2028-01-29 05:20+00'",
        "correo_verificado_en = now()",
        "estado = 'suspendida', suspendida_en = now()",
        "estado = 'baja'",
        "invitada_en = now()",
    ],
)
def test_cada_condicion_por_separado_la_conserva(limpiador, cambio):
    cuenta = limpiador.sin_confirmar()
    limpiador.sql(f"UPDATE cuentas SET {cambio} WHERE id = :i", i=cuenta)  # noqa: S608
    assert limpiador.pasar()["cuentas"] == 0
    assert limpiador.cuantas("cuentas") == 1


def test_si_pidio_otro_enlace_hace_poco_se_queda(limpiador):
    cuenta = limpiador.sin_confirmar()
    limpiador.enlace(cuenta, creado=RASTRO, expira=RASTRO + timedelta(days=2))
    assert limpiador.pasar()["cuentas"] == 0
    assert limpiador.pasar(AHORA + SEGUNDO)["cuentas"] == 1


@pytest.mark.parametrize("estado", ["pendiente", "enviando"])
def test_con_un_correo_en_la_cola_se_deja_para_otro_dia(limpiador, estado):
    cuenta = limpiador.sin_confirmar()
    limpiador.correo(estado, cuando=RASTRO - SEGUNDO, cuenta=cuenta)
    assert limpiador.pasar()["cuentas"] == 0
    limpiador.sql("UPDATE correos SET estado = 'cancelado'")
    assert limpiador.pasar()["cuentas"] == 1


def _columnas_hacia_cuentas() -> list[tuple[str, str]]:
    propias = {"sesiones_cuenta", "tokens_cuenta", "correos"}
    return [
        (tabla.name, columna.name)
        for tabla in Base.metadata.sorted_tables
        for columna in tabla.columns
        if tabla.name not in propias
        and any(fk.column.table.name == "cuentas" for fk in columna.foreign_keys)
    ]


def test_con_algo_asociado_en_cualquier_tabla_se_queda(limpiador):
    """Una fila mínima en cada tabla que apunta a la cuenta, también en las que lleguen después."""
    casos = _columnas_hacia_cuentas()
    assert {t for t, _ in casos} >= {
        "socios",
        "pagos",
        "pedidos",
        "quedadas",
        "solicitudes_vinculo",
    }
    con_algo = set()
    for n, (tabla, columna) in enumerate(casos):
        cuenta = limpiador.sin_confirmar(f"con{n}@example.test")
        for (regla,) in limpiador.sql(
            "SELECT conname FROM pg_constraint WHERE conrelid = CAST(:t AS regclass) "
            "AND contype = 'c'",
            t=tabla,
        ):
            limpiador.sql(f'ALTER TABLE {tabla} DROP CONSTRAINT "{regla}"')
        for c in Base.metadata.tables[tabla].columns:
            if not c.primary_key:
                limpiador.sql(f"ALTER TABLE {tabla} ALTER COLUMN {c.name} DROP NOT NULL")
        limpiador.sql(f"INSERT INTO {tabla} ({columna}) VALUES (:c)", c=cuenta)  # noqa: S608
        con_algo.add(cuenta)
    limpiador.sin_confirmar("sola@example.test")
    r = limpieza.limpiar(limpiador.a.fabrica, limpiador.a.ajustes, limpiador.almacen, AHORA)
    assert r.borrado["cuentas"] == 1 and "cuentas" not in r.fallos
    assert {i for (i,) in limpiador.sql("SELECT id FROM cuentas")} == con_algo


# ── A la vez que la persona hace algo (R11) ──────────────────────────────────────────────────


def test_quien_esta_confirmando_no_pierde_la_cuenta(limpiador):
    cuenta = limpiador.sin_confirmar()
    token = limpiador.enlace(cuenta, creado=RASTRO - SEGUNDO, expira=AHORA)
    engine = create_engine(limpiador.base)
    with Session(engine) as db:
        assert cuentas.verificar_correo(db, token) == "verificado"
        # La persona tiene la cuenta bloqueada: la limpieza la deja y sigue con lo demás.
        limpiador.sin_confirmar("otra@example.test")
        assert limpiador.pasar()["cuentas"] == 1
        db.commit()
    engine.dispose()
    assert limpiador.sql("SELECT id FROM cuentas") == [(cuenta,)]
    assert limpiador.pasar()["cuentas"] == 0


def _durante_el_borrado(limpiador, monkeypatch, hacer) -> list:
    """Ejecuta `hacer` en otro hilo cuando la cuenta ya está borrada y sin confirmar."""
    resultado: list = []
    hilos: list[threading.Thread] = []
    original = limpieza.auditoria.registrar

    def registrar(*args, **kw):
        hilo = threading.Thread(target=lambda: resultado.append(hacer()))
        hilo.start()
        hilos.append(hilo)
        hilo.join(0.5)  # espera el bloqueo de la limpieza
        assert hilo.is_alive()
        return original(*args, **kw)

    monkeypatch.setattr(limpieza.auditoria, "registrar", registrar)
    assert limpiador.pasar()["cuentas"] == 1
    monkeypatch.undo()
    for hilo in hilos:
        hilo.join(10)
    return resultado


def test_quien_confirma_un_instante_tarde_recibe_enlace_no_valido(limpiador, monkeypatch):
    cuenta = limpiador.sin_confirmar()
    token = limpiador.enlace(cuenta, creado=RASTRO - SEGUNDO, expira=AHORA)
    with crear_cliente(limpiador.base) as c:
        [r] = _durante_el_borrado(
            limpiador,
            monkeypatch,
            lambda: c.post("/api/area/correo/verificar", json={"token": token}),
        )
    assert (r.status_code, r.json()) == (400, {"error": cuentas.ENLACE_NO_VALIDO})


def test_quien_entra_un_instante_tarde_recibe_el_mensaje_de_siempre(limpiador, monkeypatch):
    limpiador.sin_confirmar()
    with crear_cliente(limpiador.base) as c:
        [r] = _durante_el_borrado(
            limpiador, monkeypatch, lambda: entrar_cuenta(c, "nadie@example.test", PASSWORD_CUENTA)
        )
    assert (r.status_code, r.json()) == (401, {"error": cuentas.CREDENCIALES_INCORRECTAS})
    assert limpiador.cuantas("sesiones_cuenta") == 0


@pytest.mark.parametrize("ruta", ["correo/reenviar", "password/solicitar"])
def test_quien_pide_otro_enlace_a_la_vez_recibe_la_respuesta_de_siempre(
    limpiador, monkeypatch, ruta
):
    limpiador.sin_confirmar()
    with crear_cliente(limpiador.base) as c:
        [r] = _durante_el_borrado(
            limpiador,
            monkeypatch,
            lambda: c.post(f"/api/area/{ruta}", json={"correo": "nadie@example.test"}),
        )
        normal = c.post(f"/api/area/{ruta}", json={"correo": "no-existe@example.test"})
    assert (r.status_code, r.json()) == (normal.status_code, normal.json())
    assert r.status_code == 200
    assert limpiador.cuantas("tokens_cuenta") == limpiador.cuantas("correos") == 0


# ── Correos (FR-034) ─────────────────────────────────────────────────────────────────────────


def test_trece_meses_naturales():
    assert limpieza._hace_meses(AHORA, 13) == REGISTRO
    # Del 31 de marzo al último día de febrero.
    assert limpieza._hace_meses(datetime(2028, 3, 31, tzinfo=UTC), 13) == datetime(
        2027, 2, 28, tzinfo=UTC
    )


def test_los_correos_cerrados_olvidan_la_direccion_y_conservan_su_registro(limpiador):
    viejo, limite = REGISTRO - SEGUNDO, REGISTRO
    olvidan = [
        limpiador.correo("enviado", cuando=viejo, enviado_en=viejo, intentado_en=viejo),
        limpiador.correo("fallido", cuando=viejo, ultimo_error="Buzón lleno"),
        limpiador.correo("cancelado", cuando=viejo),
    ]
    siguen = [
        limpiador.correo("enviado", cuando=limite),
        limpiador.correo("enviado", cuando=viejo, enviado_en=limite),
        limpiador.correo("fallido", cuando=viejo, intentado_en=limite),
        limpiador.correo("cancelado", cuando=viejo, disponible_en=limite),
        limpiador.correo("pendiente", cuando=viejo),
        limpiador.correo("enviando", cuando=viejo),
    ]
    antes = limpiador.sql("SELECT estado, count(*) FROM correos GROUP BY 1 ORDER BY 1")
    assert limpiador.pasar()["correos"] == len(olvidan)
    filas = dict(tuple(f) for f in limpiador.sql("SELECT id, destinatario FROM correos"))
    assert [filas[i] for i in olvidan] == [""] * 3
    assert {filas[i] for i in siguen} == {"ana@example.test"}
    assert limpiador.sql("SELECT estado, count(*) FROM correos GROUP BY 1 ORDER BY 1") == antes
    # Lo demás del registro sigue: qué se envió, cuándo y qué falló.
    assert limpiador.cuantas("correos", "ultimo_error = 'Buzón lleno'") == 1
    assert limpiador.pasar()["correos"] == 0


# ── Avisos de Stripe (FR-034) ────────────────────────────────────────────────────────────────


def test_los_avisos_de_stripe_salvo_los_de_una_incidencia_abierta(limpiador):
    cuenta = crear_cuenta(limpiador.base)
    pago, _ = pago_pendiente(limpiador.base, cuenta)
    viejo = REGISTRO - SEGUNDO
    _solo, abierta, resuelta = (limpiador.aviso(viejo, pago) for _ in range(3))
    reciente = limpiador.aviso(REGISTRO, pago)
    for evento, tipo, estado, nota, cuando in (
        (abierta, "importe", "abierta", None, None),
        (resuelta, "moneda", "resuelta", "Comprobado en Stripe.", viejo),
    ):
        limpiador.sql(
            "INSERT INTO incidencias_pago (cuenta_id, evento_id, tipo, detalle, estado, "
            "nota_resolucion, resuelta_en) VALUES (:c, :e, :t, 'Detalle.', :s, :n, :r)",
            c=cuenta,
            e=evento,
            t=tipo,
            s=estado,
            n=nota,
            r=cuando,
        )
    assert limpiador.pasar()["avisos_stripe"] == 2
    assert {i for (i,) in limpiador.sql("SELECT id FROM eventos_stripe")} == {abierta, reciente}
    assert limpiador.a.filas(
        "SELECT estado, evento_id, detalle, nota_resolucion FROM incidencias_pago ORDER BY id"
    ) == [
        {
            "estado": "abierta",
            "evento_id": abierta,
            "detalle": "Detalle.",
            "nota_resolucion": None,
        },
        {
            "estado": "resuelta",
            "evento_id": None,
            "detalle": "Detalle.",
            "nota_resolucion": "Comprobado en Stripe.",
        },
    ]
    # Al resolver la otra, su aviso se va en la limpieza siguiente.
    limpiador.sql(
        "UPDATE incidencias_pago SET estado = 'resuelta', nota_resolucion = 'Hecho.', "
        "resuelta_en = now()"
    )
    assert limpiador.pasar()["avisos_stripe"] == 1


# ── Subidas que nadie usó ────────────────────────────────────────────────────────────────────


def _suelto(li: Limpiador, cuando: datetime) -> str:
    clave = f"privado/{uuid.uuid4().hex}.gpx"
    li.almacen.guardar(clave, b"<gpx/>", "application/gpx+xml")
    li.sql(
        "INSERT INTO archivos_privados (clave, tipo, tamano, sha256, nombre_original, "
        "recurso_tipo, creado_en) "
        "VALUES (:k, 'application/gpx+xml', 6, :s, 'ruta.gpx', 'quedada', :c)",
        k=clave,
        s="0" * 64,
        c=cuando,
    )
    return clave


def test_los_archivos_que_nadie_llego_a_usar(limpiador):
    limite = AHORA - timedelta(hours=24)
    viejo, reciente = _suelto(limpiador, limite - SEGUNDO), _suelto(limpiador, limite)
    assert limpiador.pasar(simular=True)["subidas"] == 1
    assert limpiador.almacen.leer(viejo)
    assert limpiador.pasar()["subidas"] == 1
    assert limpiador.almacen.leer(viejo) is None and limpiador.almacen.leer(reciente)


def test_un_archivo_que_no_se_deja_no_impide_los_demas(limpiador, monkeypatch):
    malo, bueno = (_suelto(limpiador, AHORA - timedelta(days=d)) for d in (3, 2))
    borrar = limpiador.almacen.borrar

    def a_veces(clave):
        if clave == malo:
            raise AlmacenamientoNoDisponible("no")
        borrar(clave)

    monkeypatch.setattr(limpiador.almacen, "borrar", a_veces)
    r = limpieza.limpiar(limpiador.a.fabrica, limpiador.a.ajustes, limpiador.almacen, AHORA)
    assert (r.borrado["subidas"], r.fallos) == (1, ["subidas"])
    assert limpiador.almacen.leer(bueno) is None
    assert limpiador.sql("SELECT clave FROM archivos_privados") == [(malo,)]


# ── El conjunto (FR-036) ─────────────────────────────────────────────────────────────────────


def _de_todo(li: Limpiador) -> int:
    """Una cosa que limpiar de cada parte. Devuelve la cuenta de un socio, que no se toca."""
    socia = crear_cuenta(li.base)
    conceder(li.base, socia)
    pago, _ = pago_pendiente(li.base, socia)
    muy_viejo = REGISTRO - timedelta(days=1)
    _sesion(li, "sesiones_cuenta", ("cuenta_id", socia), muy_viejo)
    li.enlace(socia, creado=muy_viejo, expira=muy_viejo)
    li.sql("INSERT INTO limites_login VALUES ('x', 1, :i)", i=muy_viejo)
    li.sin_confirmar()
    li.correo("enviado", cuando=muy_viejo, cuenta=socia)
    li.aviso(muy_viejo, pago)
    _suelto(li, muy_viejo)
    li.sql(
        "INSERT INTO auditoria (creado_en, actor_tipo, accion, entidad, entidad_id) "
        "VALUES (:c, 'sistema', 'prueba', 'cuenta', '1')",
        c=muy_viejo,
    )
    return socia


ECONOMICO = ("socios", "anualidades", "carnets", "pagos", "suscripciones", "pedidos", "auditoria")


def _foto(li: Limpiador, tablas) -> dict[str, list]:
    return {t: li.a.filas(f"SELECT * FROM {t} ORDER BY id") for t in tablas}  # noqa: S608


def test_simular_lo_cuenta_todo_y_no_borra_nada(limpiador):
    _de_todo(limpiador)
    tablas = (*ECONOMICO, "cuentas", "correos", "eventos_stripe", "tokens_cuenta")
    tablas += ("sesiones_cuenta", "archivos_privados")
    antes = _foto(limpiador, tablas)
    uno_de_cada = dict.fromkeys(limpieza.PARTES, 1)
    assert limpiador.pasar(simular=True) == uno_de_cada
    assert _foto(limpiador, tablas) == antes
    assert limpiador.pasar() == uno_de_cada
    assert limpiador.pasar() == dict.fromkeys(limpieza.PARTES, 0)


def test_lo_economico_y_la_auditoria_no_se_tocan(limpiador):
    _de_todo(limpiador)
    antes = _foto(limpiador, ECONOMICO)
    limpiador.pasar()
    despues = _foto(limpiador, ECONOMICO)
    eliminada = despues["auditoria"].pop()
    assert eliminada["accion"] == "cuenta.eliminada"
    assert despues == antes


@pytest.mark.parametrize("parte", list(limpieza.PARTES))
def test_si_falla_una_parte_las_demas_se_hacen(limpiador, monkeypatch, parte):
    _de_todo(limpiador)

    def romper(e):
        e.db.execute(limpieza.text("SELECT 1 / 0"))

    monkeypatch.setitem(limpieza.PARTES, parte, romper)
    r = limpieza.limpiar(limpiador.a.fabrica, limpiador.a.ajustes, limpiador.almacen, AHORA)
    assert r.fallos == [parte]
    assert r.borrado == {n: int(n != parte) for n in limpieza.PARTES}


# ── La orden y su salud ──────────────────────────────────────────────────────────────────────


def _orden(li: Limpiador, monkeypatch, simular=False) -> tuple[int, str]:
    monkeypatch.setattr(cli, "get_settings", lambda: li.a.ajustes)
    salida = io.StringIO()
    codigo = cli._limpiar_datos(
        li.a.engine, simular, lambda t: print(t, file=salida), li.almacen, AHORA
    )
    return codigo, salida.getvalue()


def test_la_orden_dice_cuanto_ha_borrado_y_queda_en_procesos(limpiador, monkeypatch):
    _de_todo(limpiador)
    recuento = (
        "sesiones: 1, enlaces: 1, contadores de intentos: 1, cuentas sin confirmar: 1, "
        "direcciones de correos: 1, avisos de Stripe: 1, archivos sin usar: 1.\n"
    )
    assert _orden(limpiador, monkeypatch, simular=True) == (0, f"Se borrarían: {recuento}")
    assert limpiador.cuantas("procesos") == 0
    assert _orden(limpiador, monkeypatch) == (0, f"Borrado: {recuento}")
    [p] = limpiador.a.filas("SELECT * FROM procesos")
    assert (p["nombre"], p["ultimo_exito_en"], p["ultimo_error"]) == ("limpieza", AHORA, None)
    assert p["detalle"] == dict.fromkeys(limpieza.PARTES, 1)


def test_un_fallo_se_dice_y_no_cuenta_como_exito(limpiador, monkeypatch):
    monkeypatch.setitem(limpieza.PARTES, "correos", lambda e: 1 // 0)
    codigo, texto = _orden(limpiador, monkeypatch)
    assert codigo == 1
    assert "Sin terminar: direcciones de correos." in texto
    [p] = limpiador.a.filas("SELECT * FROM procesos")
    assert (p["ultimo_exito_en"], p["ultimo_intento_en"]) == (None, AHORA)
    assert p["ultimo_error"] == "Sin terminar: direcciones de correos"


def test_dos_a_la_vez(limpiador, monkeypatch):
    with lotes.turno(limpiador.a.engine, lotes.LIMPIEZA):
        assert _orden(limpiador, monkeypatch) == (0, "Ya hay otra ejecución en marcha.\n")
    assert limpiador.cuantas("procesos") == 0


def test_sin_base_de_datos_lo_dice(monkeypatch, avisador):
    monkeypatch.setattr(cli, "get_settings", lambda: avisador.ajustes)
    salida = io.StringIO()
    codigo = cli.main(
        ["limpiar-datos"],
        database_url="postgresql+psycopg://nadie:nada@127.0.0.1:1/nada",
        salida=salida,
    )
    assert (codigo, salida.getvalue()) == (1, "La base de datos no está disponible.\n")


def test_la_salud_alerta_tras_un_dia_y_el_margen(limpiador):
    def alerta(ahora: datetime) -> str | None:
        estados = limpiador.a.en_base(lambda db: lotes.salud(db, 3, limpiador.a.ajustes, ahora))
        return {s.nombre: s.alerta for s in estados}["limpieza"]

    assert "Todavía no se ha ejecutado bien ninguna vez." in alerta(AHORA)
    limpiador.a.en_base(lambda db: lotes.registrar(db, lotes.LIMPIEZA, AHORA, {}, None))
    assert alerta(AHORA + timedelta(hours=27)) is None
    tarde = alerta(AHORA + timedelta(hours=27, seconds=1))
    assert "No se ejecuta bien desde el 28/02/2028 a las 06:20." in tarde
    assert "Comprueba en el servidor la tarea programada." in tarde


def test_quien_se_registra_otra_vez_mientras_se_borra_queda_dado_de_alta(limpiador, monkeypatch):
    """La cuenta que se iba a avisar ya no está: es un alta nueva, no un error."""
    vieja = limpiador.sin_confirmar()
    datos = {
        "nombre": "Nadia",
        "apellidos": "Prueba",
        "correo": "nadie@example.test",
        "password": PASSWORD_CUENTA,
        "acepta_condiciones": True,
    }
    with crear_cliente(limpiador.base) as c:
        [r] = _durante_el_borrado(
            limpiador, monkeypatch, lambda: c.post("/api/area/cuentas", json=datos)
        )
    assert (r.status_code, r.json()) == (201, {"ok": True, "mensaje": cuentas.MENSAJE_REGISTRO})
    [(nueva, nombre)] = limpiador.sql("SELECT id, nombre FROM cuentas")
    assert nueva != vieja and nombre == "Nadia"
    assert [f[0] for f in limpiador.sql("SELECT plantilla FROM correos")] == ["verificar_correo"]
    # El intento sigue contando, aunque la primera escritura se haya deshecho.
    assert limpiador.cuantas("limites_login") == 2
