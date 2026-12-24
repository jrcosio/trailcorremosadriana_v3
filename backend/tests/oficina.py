"""Personas, envíos y reparto ficticios para las pruebas de la feature 024.

Las personas se escriben por SQL, sin contraseña válida: hacen falta muchas y ninguna entra. Sus
cuotas valen o no con independencia del año en que se ejecuten las pruebas. Nada es contenido real.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.correo.transporte import Mensaje, TransporteMemoria
from app.services import correo
from tests.avisador import madrid
from tests.conftest import consultar, crear_cliente, entrar, escribir

PANEL = "/api/admin/area/envios"
BAJA = "/api/area/comunicaciones/baja"
# Un mediodía dentro del horario de envío, siempre después de lo que programe la API al probar.
MEDIODIA = madrid(datetime.now().year + 1, 6, 15, 12)
PERIODOS = {"activa": ("2020-01-01", "2099-01-01"), "caducada": ("2019-01-01", "2020-01-01")}


def _insertar(url: str, tabla: str, **fila: Any) -> int:
    marcas = ", ".join(f":{c}" for c in fila)
    sql = f"INSERT INTO {tabla} ({', '.join(fila)}) VALUES ({marcas}) RETURNING id"  # noqa: S608
    return consultar(url, sql, **fila)[0][0]


def plan(url: str, codigo: str = "base") -> int:
    return consultar(url, "SELECT id FROM planes_socio WHERE codigo = :c", c=codigo)[0][0]


def persona(
    url: str,
    correo_: str,
    membresia: str | None = "activa",
    *,
    modalidad: str = "base",
    acepta: bool = True,
    verificada: bool = True,
    estado: str = "activa",
    nombre: str = "Ana",
) -> int:
    """Una cuenta en la situación pedida; devuelve su identificador."""
    marca = "2026-01-01T10:00:00Z"
    cuenta = _insertar(
        url,
        "cuentas",
        correo=correo_,
        hash_password="sin-acceso",
        nombre=nombre,
        apellidos="Ficticia Prueba",
        condiciones_version="x",
        correo_verificado_en=marca if verificada else None,
        acepta_comunicaciones=acepta,
        acepta_comunicaciones_en=marca if acepta else None,
        estado=estado,
        suspendida_en=marca if estado == "suspendida" else None,
    )
    if membresia is not None:
        hacer_socio(url, cuenta, membresia, modalidad)
    return cuenta


def hacer_socio(url: str, cuenta: int, membresia: str = "activa", modalidad: str = "base") -> int:
    suspendida = membresia == "suspendida"
    socio = _insertar(
        url,
        "socios",
        cuenta_id=cuenta,
        numero=cuenta,
        plan_id=plan(url, modalidad),
        suspendido_en="2026-01-01T10:00:00Z" if suspendida else None,
        motivo_suspension="Prueba" if suspendida else None,
    )
    inicio, fin = PERIODOS["activa" if suspendida else membresia]
    _insertar(
        url,
        "anualidades",
        socio_id=socio,
        plan_id=plan(url, modalidad),
        inicio=inicio,
        fin=fin,
        origen="cortesia",
        importe_centimos=0,
        motivo="Alta de prueba",
    )
    return socio


def caducar(url: str, cuenta: int) -> None:
    consultar(
        url,
        "UPDATE anualidades SET inicio = '2019-01-01', fin = '2020-01-01' FROM socios s "
        "WHERE s.id = socio_id AND s.cuenta_id = :c",
        c=cuenta,
    )


def muchas(url: str, cuantas: int, acepta: bool = True) -> None:
    """Socios vigentes de una sola vez, para medir y para los envíos grandes."""
    consultar(
        url,
        "WITH c AS (INSERT INTO cuentas (correo, hash_password, nombre, apellidos,"
        " condiciones_version, correo_verificado_en, acepta_comunicaciones)"
        " SELECT 'p' || n || '@example.test', 'sin-acceso', 'Persona' || n, 'Ficticia', 'x', now(),"
        " :acepta FROM generate_series(1, :n) n RETURNING id),"
        " s AS (INSERT INTO socios (cuenta_id, numero, plan_id)"
        " SELECT id, 100000 + id, :plan FROM c RETURNING id)"
        " INSERT INTO anualidades (socio_id, plan_id, inicio, fin, origen, importe_centimos,"
        " motivo) SELECT id, :plan, '2020-01-01', '2099-01-01', 'cortesia', 0, 'Prueba' FROM s",
        n=cuantas,
        plan=plan(url),
        acepta=acepta,
    )


def permitir_informacion(url: str, valor: bool = True) -> None:
    consultar(url, "UPDATE ajustes_area SET informacion_a_socios = :v", v=valor)


# ── Panel ────────────────────────────────────────────────────────────────────────────────────


@contextmanager
def panel(url: str, **ajustes: Any) -> Iterator[TestClient]:
    with crear_cliente(url, **ajustes) as c:
        assert entrar(c).status_code == 200
        yield c


def cuerpo(**cambios: Any) -> dict[str, Any]:
    return {"asunto": "Envío inventado", "cuerpo": "Un texto inventado.", **cambios}


def alta(c: TestClient, **cambios: Any) -> dict[str, Any]:
    r = escribir(c, "POST", PANEL, json=cuerpo(**cambios))
    assert r.status_code == 201, r.text
    return r.json()


def ver(c: TestClient, envio: dict[str, Any] | int) -> dict[str, Any]:
    i = envio if isinstance(envio, int) else envio["id"]
    r = c.get(f"{PANEL}/{i}")
    assert r.status_code == 200, r.text
    return r.json()


def cambiar(c: TestClient, e: dict[str, Any], **cambios: Any):
    return escribir(c, "PATCH", f"{PANEL}/{e['id']}", json={"version": e["version"], **cambios})


def hacer(c: TestClient, e: dict[str, Any], accion: str, **datos: Any):
    return escribir(
        c, "POST", f"{PANEL}/{e['id']}/{accion}", json={"version": e["version"], **datos}
    )


def recuento(c: TestClient, **filtros: Any):
    datos = {"categoria": "novedades", "audiencia": "socios", **filtros}
    return c.get(f"{PANEL}/audiencia", params=datos)


def confirmar(c: TestClient, e: dict[str, Any], accion: str = "enviar", **datos: Any):
    """Como la pantalla: mira a cuántas personas llega y lo confirma con ese número."""
    filtros = {k: e[k] for k in ("categoria", "audiencia", "plan_id") if e[k] is not None}
    n = recuento(c, **filtros).json()["destinatarios"]
    return hacer(c, e, accion, destinatarios=n, **datos)


def acciones(url: str) -> list[tuple]:
    """Quién, qué y con qué datos, de cada registro de los envíos, por orden."""
    return [
        tuple(f)
        for f in consultar(
            url,
            "SELECT actor_tipo, accion, datos FROM auditoria WHERE accion LIKE 'envio.%' "
            "ORDER BY id",
        )
    ]


# ── Reparto ──────────────────────────────────────────────────────────────────────────────────


class Cartero:
    """El `worker` con el reloj en la mano: `vuelta` es una pasada y `repartir`, las necesarias."""

    def __init__(self, base: str, **ajustes: Any) -> None:
        self.base = base
        self.engine = create_engine(base)
        self.fabrica = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.transporte = TransporteMemoria()
        ajustes.setdefault("correo_max_por_minuto", 600)
        self.ajustes = Settings(database_url=base, area_activa="si", **ajustes)
        self.ahora = MEDIODIA

    def cerrar(self) -> None:
        self.engine.dispose()

    def pasar(self, **tiempo: float) -> None:
        self.ahora += timedelta(**tiempo)

    def vuelta(self, ahora: datetime | None = None) -> correo.ResultadoLote:
        if ahora is not None:
            self.ahora = ahora
        return correo.procesar_lote(
            self.fabrica, self.transporte, reloj=lambda: self.ahora, ajustes=self.ajustes
        )

    def repartir(self, ahora: datetime | None = None, vueltas: int = 100) -> int:
        """Vueltas seguidas mientras quede algo que pueda salir ya; cuántos correos han salido."""
        antes = len(self.transporte.enviados)
        self.vuelta(ahora)
        for _ in range(vueltas):
            if not self.vuelta().quedan:
                break
        return len(self.transporte.enviados) - antes

    @property
    def enviados(self) -> list[Mensaje]:
        return self.transporte.enviados

    def quienes(self) -> list[str]:
        return sorted(m.destinatario for m in self.enviados)

    def filas(self, sql: str, **p: Any) -> list[tuple]:
        return [tuple(f) for f in consultar(self.base, sql, **p)]

    def en_base(self, accion) -> Any:
        with Session(self.engine, expire_on_commit=False) as db:
            resultado = accion(db)
            db.commit()
            return resultado
