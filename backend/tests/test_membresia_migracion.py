"""Feature 014 · Migración 0012: subida y bajada sobre una base poblada y restricciones (T010)."""

import pytest
from alembic.config import Config
from sqlalchemy.exc import IntegrityError

from alembic import command
from tests.conftest import RAIZ, aplicar_migraciones, consultar, crear_admin, importar_datos

NUEVAS = {"planes_socio", "socios", "anualidades", "carnets", "contadores"}


def _tablas(url: str) -> set[str]:
    filas = consultar(url, "SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
    return {f[0] for f in filas}


def _recuento(url: str) -> dict[str, int]:
    return {
        t: consultar(url, f"SELECT count(*) FROM {t}")[0][0]  # noqa: S608 - nombres fijos
        for t in ("ediciones", "carreras", "configuracion", "cuentas", "tokens_cuenta")
    }


def _cuenta(url: str, correo: str, **valores) -> int:
    fila = {
        "correo": correo,
        "hash_password": "x",
        "nombre": "Ana",
        "apellidos": "Prueba",
        "condiciones_version": "pendiente",
        **valores,
    }
    columnas = ", ".join(fila)
    marcas = ", ".join(f":{c}" for c in fila)
    sql = f"INSERT INTO cuentas ({columnas}) VALUES ({marcas}) RETURNING id"  # noqa: S608
    return consultar(url, sql, **fila)[0][0]


def _bajar(url: str, revision: str) -> None:
    cfg = Config(str(RAIZ / "alembic.ini"))
    cfg.attributes["database_url"] = url
    command.downgrade(cfg, revision)


def test_sube_y_baja_sobre_base_poblada_sin_tocar_los_datos(base_temporal):
    aplicar_migraciones(base_temporal, "0011_area_cuentas")
    importar_datos(base_temporal)
    _cuenta(base_temporal, "ana@example.test")
    _cuenta(base_temporal, "luis@example.test", estado="suspendida", suspendida_en="2026-12-01")
    antes = _recuento(base_temporal)
    filas_antes = consultar(base_temporal, "SELECT * FROM cuentas ORDER BY id")
    existentes = _tablas(base_temporal)

    aplicar_migraciones(base_temporal)
    assert NUEVAS <= _tablas(base_temporal)
    assert _recuento(base_temporal) == antes
    # Las columnas nuevas quedan nulas; las de la 013, intactas.
    despues = consultar(base_temporal, "SELECT * FROM cuentas ORDER BY id")
    assert [f[: len(filas_antes[0])] for f in despues] == filas_antes
    assert consultar(base_temporal, "SELECT invitada_en, invitada_por FROM cuentas") == [
        (None, None),
        (None, None),
    ]

    # Una cuenta invitada sin activar y un enlace de invitación (P22).
    invitada = _cuenta(
        base_temporal,
        "invitada@example.test",
        hash_password="!",
        condiciones_version=None,
        condiciones_aceptadas_en=None,
        invitada_en="2026-12-21",
    )
    consultar(
        base_temporal,
        "INSERT INTO tokens_cuenta (cuenta_id, proposito, token_hash, expira_en) "
        "VALUES (:c, 'invitacion', :h, now() + interval '7 days')",
        c=invitada,
        h="i" * 64,
    )

    _bajar(base_temporal, "0011_area_cuentas")
    assert _tablas(base_temporal) == existentes
    # La invitada queda suspendida y con condiciones «pendientes»; sus enlaces, fuera (R12).
    [(estado, motivo, version, aceptadas, creada)] = consultar(
        base_temporal,
        "SELECT estado, motivo_suspension, condiciones_version, condiciones_aceptadas_en, "
        "creado_en FROM cuentas WHERE id = :i",
        i=invitada,
    )
    assert (estado, version, aceptadas) == ("suspendida", "pendiente", creada)
    assert "0012" in motivo
    assert consultar(base_temporal, "SELECT count(*) FROM tokens_cuenta")[0][0] == 0
    # Las demás cuentas no cambian.
    otras = consultar(base_temporal, "SELECT * FROM cuentas WHERE id <> :i ORDER BY id", i=invitada)
    assert otras == filas_antes
    # El CHECK de la 013 vuelve a rechazar el propósito nuevo y las condiciones nulas.
    with pytest.raises(IntegrityError):
        consultar(
            base_temporal,
            "INSERT INTO tokens_cuenta (cuenta_id, proposito, token_hash, expira_en) "
            "VALUES (:c, 'invitacion', :h, now())",
            c=invitada,
            h="j" * 64,
        )
    with pytest.raises(IntegrityError):
        _cuenta(base_temporal, "nula@example.test", condiciones_version=None)
    # La extensión se conserva.
    assert consultar(base_temporal, "SELECT 1 FROM pg_extension WHERE extname = 'btree_gist'")

    aplicar_migraciones(base_temporal)
    assert NUEVAS <= _tablas(base_temporal)


def test_planes_sembrados_sin_importe_y_contador_a_cero(base_migrada):
    planes = consultar(
        base_migrada,
        "SELECT codigo, nombre, descripcion, importe_centimos, moneda, visible, "
        "renovacion_manual, renovacion_automatica, stripe_price_unico, stripe_price_recurrente, "
        "version FROM planes_socio ORDER BY id",
    )
    assert planes == [
        ("base", "Base", "", None, "EUR", True, True, False, None, None, 1),
        ("colaborador", "Colaborador", "", None, "EUR", True, True, False, None, None, 1),
    ]
    assert consultar(base_migrada, "SELECT nombre, valor FROM contadores") == [("socios", 0)]


# --- Restricciones -----------------------------------------------------------------------------


@pytest.fixture
def base_socio(base_migrada):
    """Base con un administrador, una cuenta y su socio n.º 1 (plan base)."""
    crear_admin(base_migrada)
    cuenta = _cuenta(base_migrada, "ana@example.test")
    [(plan,)] = consultar(base_migrada, "SELECT id FROM planes_socio WHERE codigo = 'base'")
    [(socio,)] = consultar(
        base_migrada,
        "INSERT INTO socios (cuenta_id, numero, plan_id) VALUES (:c, 1, :p) RETURNING id",
        c=cuenta,
        p=plan,
    )
    return {"url": base_migrada, "cuenta": cuenta, "plan": plan, "socio": socio}


ANUALIDAD = (
    "INSERT INTO anualidades (socio_id, plan_id, inicio, fin, origen, medio, importe_centimos, "
    "motivo, cobrado_el, pago_id, revocada_en, motivo_revocacion) VALUES (:socio, :plan, "
    ":inicio, :fin, :origen, :medio, :importe, :motivo, :cobrado, :pago, :revocada, :motivo_rev)"
)


def _anualidad(b: dict, **valores) -> None:
    fila = {
        "socio": b["socio"],
        "plan": b["plan"],
        "inicio": "2027-01-01T00:00:00Z",
        "fin": "2028-01-01T00:00:00Z",
        "origen": "manual",
        "medio": "efectivo",
        "importe": 2000,
        "motivo": "Cobro en la carrera",
        "cobrado": None,
        "pago": None,
        "revocada": None,
        "motivo_rev": None,
        **valores,
    }
    consultar(b["url"], ANUALIDAD, **fila)


def test_socios_rechazan_numero_no_valido_y_dos_por_cuenta(base_socio):
    b = base_socio
    otra = _cuenta(b["url"], "luis@example.test")
    insertar = "INSERT INTO socios (cuenta_id, numero, plan_id) VALUES (:c, :n, :p)"
    with pytest.raises(IntegrityError):
        consultar(b["url"], insertar, c=otra, n=0, p=b["plan"])
    with pytest.raises(IntegrityError):
        consultar(b["url"], insertar, c=otra, n=1, p=b["plan"])  # número repetido
    with pytest.raises(IntegrityError):
        consultar(b["url"], insertar, c=b["cuenta"], n=2, p=b["plan"])  # dos por cuenta
    with pytest.raises(IntegrityError):
        consultar(
            b["url"],
            "UPDATE socios SET suspendido_en = now() WHERE id = :s",  # sin motivo
            s=b["socio"],
        )
    consultar(b["url"], insertar, c=otra, n=2, p=b["plan"])


@pytest.mark.parametrize(
    "valores",
    [
        {"fin": "2027-01-01T00:00:00Z"},  # fin = inicio
        {"medio": None},  # manual sin medio
        {"importe": 0},  # manual sin importe
        {"motivo": None},  # manual sin motivo
        {"medio": "cheque"},
        {"origen": "regalo"},
        {"origen": "cortesia", "medio": None, "importe": 500},  # cortesía con importe
        {"origen": "cortesia", "medio": None, "importe": 0, "cobrado": "2026-12-01"},
        {"origen": "cortesia", "medio": "bizum", "importe": 0},
        {"origen": "stripe", "medio": None, "motivo": None},  # stripe sin pago_id
        {"pago": 7},  # manual con pago_id
        {"revocada": "2027-02-01T00:00:00Z"},  # revocación sin motivo
        {"importe": -1},
    ],
)
def test_anualidades_rechazan_datos_incoherentes(base_socio, valores):
    with pytest.raises(IntegrityError):
        _anualidad(base_socio, **valores)


def test_anualidades_validas_y_pago_unico(base_socio):
    b = base_socio
    # Feature 015: `pago_id` es ya una clave ajena a `pagos` (FR-026); hace falta un pago real.
    [(pago,)] = consultar(
        b["url"],
        "INSERT INTO pagos (cuenta_id, plan_id, finalidad, renovacion, importe_centimos, "
        "modo_real, clave_idempotencia) VALUES (:c, :p, 'cuota_alta', 'manual', 2000, false, "
        "'pago-prueba-014') RETURNING id",
        c=b["cuenta"],
        p=b["plan"],
    )
    _anualidad(b, cobrado="2026-12-01")
    _anualidad(
        b,
        inicio="2028-01-01T00:00:00Z",
        fin="2029-01-01T00:00:00Z",
        origen="cortesia",
        medio=None,
        importe=0,
    )
    _anualidad(
        b,
        inicio="2029-01-01T00:00:00Z",
        fin="2030-01-01T00:00:00Z",
        origen="stripe",
        medio=None,
        motivo=None,
        pago=pago,
    )
    with pytest.raises(IntegrityError):  # dos anualidades del mismo pago (FR-008)
        _anualidad(
            b,
            inicio="2030-01-01T00:00:00Z",
            fin="2031-01-01T00:00:00Z",
            origen="stripe",
            medio=None,
            motivo=None,
            pago=pago,
        )


def test_la_exclusion_impide_solapes_entre_no_revocadas(base_socio):
    b = base_socio
    _anualidad(b)
    # Encadenada: `[)` permite que el fin de una sea el inicio de la siguiente.
    _anualidad(b, inicio="2028-01-01T00:00:00Z", fin="2029-01-01T00:00:00Z")
    with pytest.raises(IntegrityError) as error:
        _anualidad(b, inicio="2027-06-01T00:00:00Z", fin="2028-06-01T00:00:00Z")
    assert "ex_anualidades_sin_solape" in str(error.value)
    # Solapada con una revocada sí se admite.
    _anualidad(
        b,
        inicio="2030-01-01T00:00:00Z",
        fin="2031-01-01T00:00:00Z",
        revocada="2027-01-02T00:00:00Z",
        motivo_rev="Error de alta",
    )
    _anualidad(b, inicio="2030-06-01T00:00:00Z", fin="2031-06-01T00:00:00Z")


def test_un_solo_carnet_vigente_y_huella_unica(base_socio):
    b = base_socio
    carnet = "INSERT INTO carnets (socio_id, token_hash, revocado_en) VALUES (:s, :h, :r)"
    consultar(b["url"], carnet, s=b["socio"], h="a" * 64, r=None)
    with pytest.raises(IntegrityError):
        consultar(b["url"], carnet, s=b["socio"], h="b" * 64, r=None)
    consultar(b["url"], carnet, s=b["socio"], h="c" * 64, r="2027-01-01T00:00:00Z")
    with pytest.raises(IntegrityError):
        consultar(b["url"], carnet, s=b["socio"], h="a" * 64, r="2027-01-01T00:00:00Z")


@pytest.mark.parametrize(
    ("sql", "params"),
    [
        ("UPDATE planes_socio SET importe_centimos = 0 WHERE codigo = 'base'", {}),
        ("UPDATE planes_socio SET moneda = 'USD' WHERE codigo = 'base'", {}),
        ("UPDATE planes_socio SET nombre = '  ' WHERE codigo = 'base'", {}),
        ("INSERT INTO planes_socio (codigo, nombre) VALUES ('oro', 'Oro')", {}),
        ("UPDATE contadores SET valor = -1", {}),
    ],
)
def test_planes_y_contador_rechazan_datos_no_validos(base_migrada, sql, params):
    with pytest.raises(IntegrityError):
        consultar(base_migrada, sql, **params)


def test_cuentas_sin_condiciones_solo_si_estan_invitadas(base_migrada):
    with pytest.raises(IntegrityError):  # sin condiciones y sin invitación
        _cuenta(
            base_migrada, "a@example.test", condiciones_version=None, condiciones_aceptadas_en=None
        )
    with pytest.raises(IntegrityError):  # condiciones a medias
        _cuenta(base_migrada, "b@example.test", condiciones_version=None, invitada_en="2026-12-21")
    _cuenta(
        base_migrada,
        "c@example.test",
        condiciones_version=None,
        condiciones_aceptadas_en=None,
        invitada_en="2026-12-21",
    )


def test_tokens_admiten_invitacion_y_rechazan_un_proposito_desconocido(base_migrada):
    cuenta = _cuenta(base_migrada, "ana@example.test")
    token = (
        "INSERT INTO tokens_cuenta (cuenta_id, proposito, token_hash, expira_en) "
        "VALUES (:c, :p, :h, now())"
    )
    consultar(base_migrada, token, c=cuenta, p="invitacion", h="a" * 64)
    with pytest.raises(IntegrityError):
        consultar(base_migrada, token, c=cuenta, p="otro", h="b" * 64)
