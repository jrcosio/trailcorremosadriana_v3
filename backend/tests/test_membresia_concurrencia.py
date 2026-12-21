"""Feature 014 · Concesiones simultáneas con conexiones reales (SC-005, research R3–R5).

Dos altas a la vez para la misma cuenta dan un solo socio y dos anualidades encadenadas; altas
de cuentas distintas dan números consecutivos; una transacción deshecha no consume número; y la
base rechaza un solape aunque se salte el servicio.
"""

import threading

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.services import membresia
from tests.conftest import consultar, crear_cuenta, secreto_de_pruebas


def _conceder_a_la_vez(database_url: str, cuentas: list[int]) -> list[BaseException | None]:
    """Lanza una concesión por cuenta en hilos con su propia conexión y espera a todas."""
    engine = create_engine(database_url, pool_size=len(cuentas) + 1)
    secreto = secreto_de_pruebas(database_url)
    barrera = threading.Barrier(len(cuentas))
    errores: list[BaseException | None] = [None] * len(cuentas)

    def conceder(i: int, cuenta_id: int) -> None:
        try:
            with Session(engine) as db:
                barrera.wait()
                membresia.conceder_anualidad(
                    db,
                    cuenta_id,
                    plan="base",
                    origen="cortesia",
                    importe_centimos=0,
                    motivo="Alta simultánea",
                    secreto=secreto,
                )
                db.commit()
        except BaseException as error:  # noqa: BLE001 - se comprueba en la prueba
            errores[i] = error

    hilos = [threading.Thread(target=conceder, args=(i, c)) for i, c in enumerate(cuentas)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(timeout=30)
    engine.dispose()
    return errores


def test_dos_altas_simultaneas_de_la_misma_cuenta_dan_un_socio_y_dos_anualidades(base_migrada):
    for vuelta in range(20):
        cuenta_id = crear_cuenta(base_migrada, correo=f"misma{vuelta}@example.test")
        assert _conceder_a_la_vez(base_migrada, [cuenta_id, cuenta_id]) == [None, None]
        socios = consultar(base_migrada, "SELECT id FROM socios WHERE cuenta_id = :c", c=cuenta_id)
        assert len(socios) == 1
        anualidades = consultar(
            base_migrada,
            "SELECT inicio, fin FROM anualidades WHERE socio_id = :s ORDER BY inicio",
            s=socios[0].id,
        )
        assert len(anualidades) == 2
        assert anualidades[1].inicio == anualidades[0].fin  # encadenadas, sin solape
    numeros = [f[0] for f in consultar(base_migrada, "SELECT numero FROM socios ORDER BY numero")]
    assert numeros == list(range(1, 21))
    assert consultar(base_migrada, "SELECT count(*) FROM carnets")[0][0] == 20


def test_altas_simultaneas_de_cuentas_distintas_dan_numeros_consecutivos(base_migrada):
    cuentas = [crear_cuenta(base_migrada, correo=f"c{i}@example.test") for i in range(8)]
    assert _conceder_a_la_vez(base_migrada, cuentas) == [None] * 8
    numeros = [f[0] for f in consultar(base_migrada, "SELECT numero FROM socios ORDER BY numero")]
    assert numeros == list(range(1, 9))
    assert consultar(base_migrada, "SELECT valor FROM contadores")[0][0] == 8


def test_una_transaccion_deshecha_no_consume_numero(base_migrada):
    primera = crear_cuenta(base_migrada, correo="primera@example.test")
    segunda = crear_cuenta(base_migrada, correo="segunda@example.test")
    engine = create_engine(base_migrada)
    with Session(engine) as db:
        membresia.conceder_anualidad(
            db,
            primera,
            plan="base",
            origen="cortesia",
            importe_centimos=0,
            motivo="Se deshará",
            secreto=secreto_de_pruebas(base_migrada),
        )
        db.rollback()
    with Session(engine) as db:
        membresia.conceder_anualidad(
            db,
            segunda,
            plan="base",
            origen="cortesia",
            importe_centimos=0,
            motivo="Se queda",
            secreto=secreto_de_pruebas(base_migrada),
        )
        db.commit()
    engine.dispose()
    assert [tuple(f) for f in consultar(base_migrada, "SELECT cuenta_id, numero FROM socios")] == [
        (segunda, 1)
    ]


def test_la_base_rechaza_un_insert_directo_que_se_solapa(base_migrada):
    from tests.conftest import conceder

    datos = conceder(base_migrada, crear_cuenta(base_migrada))
    engine = create_engine(base_migrada)
    with engine.connect() as conn, pytest.raises(IntegrityError) as error:
        conn.execute(
            text(
                "INSERT INTO anualidades (socio_id, plan_id, inicio, fin, origen, "
                "importe_centimos, motivo) SELECT :s, 1, :i + interval '1 day', "
                ":i + interval '400 days', 'cortesia', 0, 'Solapada'"
            ),
            {"s": datos["socio_id"], "i": datos["inicio"]},
        )
    engine.dispose()
    assert error.value.orig.sqlstate == "23P01"
