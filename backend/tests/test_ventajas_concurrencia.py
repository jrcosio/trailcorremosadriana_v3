"""Feature 018 · Dos personas a la vez, con conexiones reales (T028; SC-006; research R2 y R8)."""

import threading
from collections.abc import Callable

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.schemas.entidades import EntidadEntrada
from app.services import entidades, ventajas
from app.services.errores import Conflicto, NoEncontrado
from tests.avisador import madrid
from tests.conftest import consultar, crear_admin
from tests.escaparate import CONDICIONES, LOGO, colaborador, empresa, ventaja

AHORA = madrid(2026, 6, 15, 12)
VUELTAS = 8
MINIMA = {
    "titulo": "Ficticia",
    "tipo_beneficio": "regalo",
    "valor": "Un café",
    "condiciones": CONDICIONES,
    "desde": AHORA.date(),
}


@pytest.fixture
def admin(base_migrada) -> int:
    crear_admin(base_migrada)
    [(admin_id,)] = consultar(base_migrada, "SELECT id FROM administradores")
    return admin_id


def _a_la_vez(url: str, *acciones: Callable[[Session], object]) -> list[BaseException | None]:
    """Cada acción en su hilo y su conexión; devuelve su error, o nada si se ha guardado."""
    engine = create_engine(url, pool_size=len(acciones))
    barrera = threading.Barrier(len(acciones))
    errores: list[BaseException | None] = [None] * len(acciones)

    def ejecutar(i: int, accion: Callable[[Session], object]) -> None:
        try:
            with Session(engine) as db:
                barrera.wait(timeout=30)
                accion(db)
                db.commit()
        except BaseException as error:  # noqa: BLE001 - se comprueba en la prueba
            errores[i] = error

    hilos = [threading.Thread(target=ejecutar, args=(i, a)) for i, a in enumerate(acciones)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(timeout=30)
    assert not any(h.is_alive() for h in hilos)
    engine.dispose()
    return errores


def _uno_solo(errores: list[BaseException | None], mensaje: str | None = None) -> None:
    fallos = [e for e in errores if e is not None]
    assert len(fallos) == 1 and isinstance(fallos[0], Conflicto), errores
    assert mensaje is None or fallos[0].mensaje == mensaje


def test_dos_ediciones_de_la_misma_ventaja(base_migrada, admin):
    v = ventaja(base_migrada, empresa(base_migrada))
    for version in range(1, VUELTAS + 1):
        _uno_solo(
            _a_la_vez(
                base_migrada,
                *(
                    lambda db, t=f"{version}-{quien}", n=version: ventajas.actualizar_ventaja(
                        db, v, {"titulo": t}, n, admin
                    )
                    for quien in "ab"
                ),
            )
        )
    assert consultar(base_migrada, "SELECT version FROM ventajas")[0][0] == VUELTAS + 1
    assert consultar(base_migrada, "SELECT count(*) FROM auditoria")[0][0] == VUELTAS


def test_dos_ediciones_de_la_misma_empresa(base_migrada, admin):
    e = empresa(base_migrada)
    for version in range(1, VUELTAS + 1):
        _uno_solo(
            _a_la_vez(
                base_migrada,
                *(
                    lambda db, t=f"{version}-{quien}", n=version: ventajas.actualizar_empresa(
                        db, e, {"descripcion": t}, n, None, admin, AHORA
                    )
                    for quien in "ab"
                ),
            )
        )
    assert consultar(base_migrada, "SELECT version FROM fichas_colaborador")[0][0] == VUELTAS + 1


def test_la_ficha_y_colaboradores_editan_el_mismo_nombre(base_migrada, admin):
    e = empresa(base_migrada)
    [(slug,)] = consultar(base_migrada, "SELECT slug FROM entidades")
    for version in range(1, VUELTAS + 1):
        entrada = EntidadEntrada(name=f"Web {version}", image=LOGO, version=version)
        _uno_solo(
            _a_la_vez(
                base_migrada,
                lambda db, v=version: ventajas.actualizar_empresa(
                    db, e, {"nombre": f"Área {v}"}, 1, v, admin, AHORA
                ),
                lambda db, x=entrada: entidades.guardar(db, "colaborador", slug, x),
            )
        )
    assert consultar(base_migrada, "SELECT version FROM entidades")[0][0] == VUELTAS + 1
    assert consultar(base_migrada, "SELECT version FROM fichas_colaborador")[0][0] == 1


def test_dos_altas_del_mismo_colaborador(base_migrada, admin):
    for _ in range(VUELTAS):
        c = colaborador(base_migrada)
        alta = [lambda db, c=c: ventajas.anadir_colaborador(db, c, admin)] * 2
        _uno_solo(_a_la_vez(base_migrada, *alta), ventajas.YA_TIENE_FICHA)
    assert consultar(base_migrada, "SELECT count(*) FROM fichas_colaborador")[0][0] == VUELTAS


def test_dos_empresas_nuevas_con_el_mismo_nombre(base_migrada, admin):
    alta = [lambda db: ventajas.crear_colaborador(db, "Café Ñandú", LOGO, "", admin)] * 4
    assert _a_la_vez(base_migrada, *alta) == [None] * 4
    slugs = consultar(base_migrada, "SELECT slug FROM entidades ORDER BY slug")
    assert [s for (s,) in slugs] == ["cafe-nandu", "cafe-nandu-2", "cafe-nandu-3", "cafe-nandu-4"]


def test_alta_y_borrado_del_mismo_colaborador(base_migrada, admin):
    """O gana el alta y no se borra, o gana el borrado y no hay ficha: nunca a medias."""
    for vuelta in range(VUELTAS):
        c = colaborador(base_migrada, slug=f"c-{vuelta}")
        alta, borrado = _a_la_vez(
            base_migrada,
            lambda db, c=c: ventajas.anadir_colaborador(db, c, admin),
            lambda db, v=vuelta: entidades.borrar(db, "colaborador", f"c-{v}", 1),
        )
        fichas = consultar(
            base_migrada, "SELECT count(*) FROM fichas_colaborador WHERE entidad_id = :c", c=c
        )[0][0]
        if alta is None:
            assert isinstance(borrado, Conflicto) and fichas == 1
            assert borrado.mensaje == entidades.CON_FICHA_EN_EL_AREA
        else:
            assert isinstance(alta, NoEncontrado) and borrado is None and fichas == 0


def test_archivar_mientras_se_crea_una_ventaja(base_migrada, admin):
    for _ in range(VUELTAS):
        e = empresa(base_migrada)
        archivado, alta = _a_la_vez(
            base_migrada,
            lambda db, e=e: ventajas.actualizar_empresa(
                db, e, {"archivada": True}, 1, None, admin, AHORA
            ),
            lambda db, e=e: ventajas.crear_ventaja(db, e, dict(MINIMA), admin),
        )
        assert archivado is None
        [(n,)] = consultar(base_migrada, "SELECT count(*) FROM ventajas WHERE ficha_id = :e", e=e)
        if alta is None:
            assert n == 1
        else:
            assert isinstance(alta, Conflicto) and alta.mensaje == ventajas.CREAR_EN_ARCHIVADA
            assert n == 0
