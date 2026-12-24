"""US7 · Tras la baja no queda nada de la persona, salvo lo económico (FR-031, FR-032, SC-007)."""

import pytest

from app.services import huella, quedadas
from tests.conftest import conceder, consultar, crear_cuenta, escribir_cuenta
from tests.corredores import admin_de, en_sesion
from tests.personas import CONTRASENA, Persona, donde, dos_personas, filas_con

BAJA = "/api/area/yo/baja"


def dar_de_baja(quien: Persona, **datos: str) -> None:
    r = escribir_cuenta(quien.c, "POST", BAJA, json={"password": CONTRASENA, **datos})
    assert r.status_code == 200, r.text


def valores(url: str, sql: str, **p: object) -> list[tuple]:
    return [tuple(f) for f in consultar(url, sql, **p)]


@pytest.fixture
def personas(puesto, tmp_path) -> tuple[Persona, Persona]:
    return dos_personas(puesto, tmp_path)


def test_la_baja_no_deja_rastro_de_la_persona_y_conserva_lo_economico(personas, puesto):
    z, b = personas
    url = puesto.base
    # La búsqueda encuentra de verdad cada texto antes de la baja.
    for texto in [*z.suyos, *z.anotados]:
        assert donde(url, texto), f"«{texto}» no estaba: la prueba no buscaría nada"
    economico = {
        "anualidades": "SELECT a.id, inicio, fin, origen, importe_centimos FROM anualidades a"
        " JOIN socios s ON s.id = a.socio_id WHERE s.cuenta_id = :c ORDER BY 1",
        "pagos": "SELECT id, estado, importe_centimos, pagado_en FROM pagos"
        " WHERE cuenta_id = :c ORDER BY 1",
        "aceptaciones": "SELECT id, importe_centimos, aceptada_en FROM aceptaciones_renovacion"
        " WHERE cuenta_id = :c ORDER BY 1",
        "número": "SELECT numero FROM socios WHERE cuenta_id = :c",
        "pagado": "SELECT id, estado_economico, estado_logistico FROM pedidos"
        " WHERE cuenta_id = :c AND modalidad = 'de_pago' ORDER BY 1",
    }
    antes = {k: valores(url, sql, c=z.id) for k, sql in economico.items()}
    assert all(antes.values())
    registro = "SELECT id, creado_en, actor_tipo, actor_id, accion, entidad, entidad_id, datos"
    auditoria = valores(url, f"{registro} FROM auditoria ORDER BY id")
    de_berta = {t: donde(url, t) for t in [*b.suyos, *b.anotados]}

    dar_de_baja(z)

    for texto in [*z.suyos, *z.anotados]:
        assert filas_con(url, texto) == [], texto
    # Quién hizo qué y cuándo se conserva entero.
    despues = valores(url, f"{registro} FROM auditoria ORDER BY id")
    assert despues[: len(auditoria)] == auditoria
    assert {k: valores(url, sql, c=z.id) for k, sql in economico.items()} == antes
    # Lo que escribió para el grupo sigue, y lo de otra persona también.
    assert donde(url, z.para_todos("Ruta")) == ["rutas"]
    assert donde(url, z.para_todos("Salida proxima")) == ["quedadas"]
    assert {t: donde(url, t) for t in [*b.suyos, *b.anotados]} == de_berta


def test_la_baja_aplica_las_reglas_de_cada_modulo_a_la_vez(personas, puesto):
    z, b = personas
    url = puesto.base
    dar_de_baja(z)
    # Sin más cargos y con el carnet anulado.
    assert puesto.pasarela.suscripciones[z.suscripcion].cancelada
    assert valores(url, "SELECT desactivada_en IS NOT NULL FROM suscripciones ORDER BY id") == [
        (True,),
        (False,),
    ]
    carnets = (
        "SELECT count(*) FROM carnets k JOIN socios s ON s.id = k.socio_id"
        " WHERE s.cuenta_id = :c AND k.revocado_en IS NULL"
    )
    assert valores(url, carnets, c=z.id) == [(0,)]
    assert valores(url, carnets, c=b.id) == [(1,)]
    # Las plazas de las próximas se liberan; la de la que ya pasó se queda, sin nombre.
    plazas = (
        "SELECT q.inicio > now(), i.estado FROM inscripciones_quedada i"
        " JOIN quedadas q ON q.id = i.quedada_id WHERE i.cuenta_id = :c ORDER BY 1, 2"
    )
    assert valores(url, plazas, c=z.id) == [
        (False, "confirmada"),
        (True, "cancelada"),
        (True, "cancelada"),
        (True, "cancelada"),
    ]
    assert valores(url, plazas, c=b.id) == [
        (False, "confirmada"),
        (True, "cancelada"),
        (True, "confirmada"),
    ]
    # Sus quedadas siguen, a cargo de la organización, y ya no puede organizar.
    assert {
        r for (r,) in valores(url, "SELECT responsable FROM quedadas WHERE id = ANY(:q)",
                              q=list(z.quedadas.values()))
    } == {quedadas.LA_ASOCIACION}  # fmt: skip
    assert valores(
        url,
        "SELECT revocada_en IS NULL, motivo FROM designaciones_organizador"
        " WHERE cuenta_id = :c ORDER BY id",
        c=z.id,
    ) == [(False, huella.RETIRADO), (False, "Baja de la cuenta")]
    # El regalo sin entregar se anula y el pedido pagado se conserva.
    assert puesto.fila(z.pedidos["regalo"])["estado_economico"] == "cancelado"
    assert puesto.fila(z.pedidos["pagado"])["estado_economico"] == "confirmado"
    assert puesto.fila(b.pedidos["regalo"])["estado_economico"] == "confirmado"
    # Sus archivos siguen donde se usan, sin el nombre que les puso.
    assert valores(
        url,
        "SELECT count(*), count(nombre_original), count(recurso_id) FROM archivos_privados"
        " WHERE subido_por_cuenta = :c",
        c=z.id,
    ) == [(3, 0, 2)]


def test_el_motivo_de_la_baja_es_lo_unico_que_se_conserva_de_lo_que_escribe(personas, puesto):
    z, _ = personas
    dar_de_baja(z, motivo="Me mudo lejos del valle")
    assert donde(puesto.base, "Me mudo lejos del valle") == ["auditoria"]


def test_un_socio_suspendido_se_va_sin_dejar_los_motivos(base_con_admin):
    """La suspensión consta, porque es un hecho; por qué fue, no."""
    from app.services import cuentas, membresia
    from tests.conftest import crear_cliente, entrar_cuenta

    url = base_con_admin
    cuenta = crear_cuenta(url)
    socio = conceder(url, cuenta)["socio_id"]
    admin = admin_de(url)
    motivo = "Motivo inventado de la suspensión"
    en_sesion(url, lambda db: cuentas.suspender(db, cuenta, admin, motivo, 1) and 0)
    en_sesion(url, lambda db: cuentas.reactivar(db, cuenta, admin, "Ya está resuelto", 2) and 0)
    version = valores(url, "SELECT version FROM socios")[0][0]
    en_sesion(url, lambda db: membresia.suspender(db, socio, motivo, version, admin) and 0)
    # Un motivo que quedara en la cuenta tras reactivarla tampoco sobrevive.
    consultar(url, "UPDATE cuentas SET motivo_suspension = :m", m=motivo)
    with crear_cliente(url) as c:
        assert entrar_cuenta(c).status_code == 200
        r = escribir_cuenta(c, "POST", BAJA, json={"password": CONTRASENA})
        assert r.status_code == 200, r.text
    assert donde(url, motivo) == []
    assert valores(url, "SELECT suspendido_en IS NOT NULL, motivo_suspension FROM socios") == [
        (True, huella.RETIRADO)
    ]


def test_lo_que_escribe_el_sistema_no_cambia(base_con_admin):
    from app.services import economia, renovacion

    url = base_con_admin
    cuenta = crear_cuenta(url)
    datos = conceder(url, cuenta)
    consultar(
        url,
        "UPDATE anualidades SET revocada_en = now(), motivo_revocacion = :m",
        m=economia.MOTIVO_REVOCACION,
    )
    for nota in (renovacion.COBRO_RECUPERADO, "Lo ha visto la tesorería"):
        consultar(
            url,
            "INSERT INTO incidencias_pago (cuenta_id, tipo, detalle, estado, nota_resolucion,"
            " resuelta_en) VALUES (:c, 'importe', 'x', 'resuelta', :n, now())",
            c=cuenta,
            n=nota,
        )
    consultar(
        url,
        "INSERT INTO incidencias_pago (cuenta_id, tipo, detalle) VALUES (:c, 'moneda', 'x')",
        c=cuenta,
    )
    en_sesion(url, lambda db: huella.vaciar(db, datos["cuenta_id"]))
    assert valores(url, "SELECT motivo, motivo_revocacion FROM anualidades") == [
        (huella.RETIRADO, economia.MOTIVO_REVOCACION)
    ]
    assert valores(url, "SELECT estado, nota_resolucion FROM incidencias_pago ORDER BY id") == [
        ("resuelta", renovacion.COBRO_RECUPERADO),
        ("resuelta", huella.RETIRADO),
        ("abierta", None),
    ]
