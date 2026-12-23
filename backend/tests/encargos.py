"""Campañas, artículos y pedidos ficticios para las pruebas de la feature 022.

Los artículos, los precios y las condiciones son inventados: nada es contenido real (FR-045).
`Puesto` reúne la base, el doble de Stripe, el panel, quien envía los avisos y a los socios. Las
campañas se escriben por SQL, para ponerlas en cualquier momento de su plazo; los pedidos se hacen
siempre por la API.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient

from app.core.config import Settings
from tests.conftest import (
    aviso_objeto,
    aviso_sesion,
    cliente_pagos,
    conceder,
    consultar,
    crear_cuenta,
    entrar,
    entrar_cuenta,
    enviar_aviso,
    escribir,
    escribir_cuenta,
)
from tests.pasarela_simulada import CLAVE_PRUEBAS, SECRETO_AVISOS_PRUEBAS, PasarelaSimulada

FOTO = "/media/" + "b" * 32 + ".png"
CONDICIONES = "Una unidad por socio.\nSe recoge en persona."
RECOGIDA = "Local inventado, calle ficticia 1"
FECHAS = "Sábados de abril, de 10:00 a 13:00"
TALLAS = ["S", "M", "L"]

CAMPANAS = "/api/area/campanas"
ARTICULOS = "/api/area/articulos"
PEDIDOS = "/api/area/yo/pedidos"
PAGOS = "/api/area/yo/pagos"
PANEL_CAMPANAS = "/api/admin/area/campanas"
PANEL_ARTICULOS = "/api/admin/area/articulos"
PANEL_PEDIDOS = "/api/admin/area/pedidos"
COMPLETADA = "checkout.session.completed"
CADUCADA = "checkout.session.expired"


def en(dias: float) -> datetime:
    return datetime.now(UTC) + timedelta(days=dias)


def ajustes(url: str, **cambios: Any) -> Settings:
    """Los de `cliente_pagos`, para llamar a los servicios sin pasar por la API."""
    valores = {
        "database_url": url,
        "area_activa": "si",
        "correo_transporte": "memoria",
        "pagos_activos": "si",
        "stripe_secret_key": CLAVE_PRUEBAS,
        "stripe_webhook_secret": SECRETO_AVISOS_PRUEBAS,
    }
    return Settings(**{**valores, **cambios})


def _insertar(url: str, tabla: str, **fila: Any) -> int:
    columnas = ", ".join(fila)
    marcas = ", ".join(f":{c}" for c in fila)
    sql = f"INSERT INTO {tabla} ({columnas}) VALUES ({marcas}) RETURNING id"
    return consultar(url, sql, **fila)[0][0]


def campana(url: str, **valores: Any) -> int:
    """Abierta, en plazo y completa, salvo que se diga otra cosa."""
    fila = {
        "titulo": "Campaña ficticia",
        "descripcion": "Artículos inventados.",
        "inicio": en(-1),
        "fin": en(10),
        "recogida": RECOGIDA,
        "recogida_fechas": FECHAS,
        "condiciones": CONDICIONES,
        "estado": "abierta",
        **valores,
    }
    if fila["estado"] == "cerrada":
        fila.setdefault("cerrada_en", en(0))
    return _insertar(url, "campanas", **fila)


def articulo(url: str, campana_id: int, nombre: str = "Pulsera ficticia", **valores: Any) -> int:
    """Gratuito y sin variantes; con `precio`, de pago."""
    precio = valores.pop("precio", 0)
    fila = {
        "campana_id": campana_id,
        "nombre": nombre,
        "foto": FOTO,
        "modalidad": "de_pago" if precio else "gratis",
        "precio_centimos": precio,
        "variantes": [],
        **valores,
    }
    return _insertar(url, "articulos", **fila)


def cuerpo_campana(**cambios: Any) -> dict[str, Any]:
    return {
        "titulo": "Campaña ficticia",
        "descripcion": "Artículos inventados.",
        "inicio": "2099-03-01T10:00",
        "fin": "2099-03-31T23:59",
        "recogida": RECOGIDA,
        "recogida_fechas": FECHAS,
        "condiciones": CONDICIONES,
        "fabricacion": False,
        **cambios,
    }


def cuerpo_articulo(**cambios: Any) -> dict[str, Any]:
    return {
        "nombre": "Pulsera ficticia",
        "foto": FOTO,
        "descripcion": "Inventada.",
        "modalidad": "gratis",
        "precio_centimos": 0,
        "variantes": [],
        **cambios,
    }


class Puesto:
    def __init__(self, base: str) -> None:
        self.base = base
        self.pasarela = PasarelaSimulada()
        self.cuentas: dict[str, int] = {}
        self.clientes: dict[str, TestClient] = {}
        self.stripe = cliente_pagos(base, self.pasarela, ip="203.0.113.150")
        self.panel = cliente_pagos(base, self.pasarela, ip="203.0.113.151")
        assert entrar(self.panel).status_code == 200

    def cerrar_clientes(self) -> None:
        for c in (self.stripe, self.panel, *self.clientes.values()):
            c.close()

    # Personas ------------------------------------------------------------------------------

    def cliente(self, nombre: str, **ajustes_: Any) -> TestClient:
        """Otra sesión de esa persona, por ejemplo con los pagos apagados."""
        ip = f"203.0.113.{160 + len(self.clientes)}"
        c = cliente_pagos(self.base, self.pasarela, ip=ip, **ajustes_)
        assert entrar_cuenta(c, f"{nombre}@example.test").status_code == 200
        self.clientes[f"{nombre}-{len(self.clientes)}"] = c
        return c

    def cuenta(self, nombre: str, **kw: Any) -> TestClient:
        """Una cuenta verificada sin cuota, con su sesión."""
        self.cuentas[nombre] = crear_cuenta(
            self.base, f"{nombre}@example.test", nombre=nombre.capitalize(), **kw
        )
        self.clientes[nombre] = self.cliente(nombre)
        return self.clientes[nombre]

    def socio(self, nombre: str = "ana", **kw: Any) -> TestClient:
        c = self.cuenta(nombre)
        conceder(self.base, self.cuentas[nombre], **kw)
        return c

    def socios_sin_sesion(self, cuantos: int, **kw: Any) -> list[int]:
        """Solo sus cuentas: para muchas personas, sin calcular su contraseña una a una."""
        ids = [
            fila.id
            for fila in consultar(
                self.base,
                "INSERT INTO cuentas (correo, hash_password, nombre, apellidos, "
                "condiciones_version, condiciones_aceptadas_en, correo_verificado_en) "
                "SELECT 's' || n || '@example.test', 'sin-acceso', 'Persona' || n, 'Ficticia', "
                "'x', now(), now() FROM generate_series(1, :n) n RETURNING id",
                n=cuantos,
            )
        ]
        for i in ids:
            conceder(self.base, i, **kw)
        return ids

    # Campañas ------------------------------------------------------------------------------

    def campana(self, **valores: Any) -> int:
        return campana(self.base, **valores)

    def articulo(self, campana_id: int, nombre: str = "Pulsera ficticia", **valores: Any) -> int:
        return articulo(self.base, campana_id, nombre, **valores)

    def cambiar(self, tabla: str, id_: int, **valores: Any) -> None:
        """Lo que haría otra persona, o el paso del tiempo."""
        campos = ", ".join(f"{c} = :{c}" for c in valores)
        consultar(self.base, f"UPDATE {tabla} SET {campos} WHERE id = :id", id=id_, **valores)

    def ficha(self, campana_id: int) -> dict[str, Any]:
        r = self.panel.get(f"{PANEL_CAMPANAS}/{campana_id}")
        assert r.status_code == 200, r.text
        return r.json()

    def cerrar(self, campana_id: int, version: int | None = None):
        v = version or self.ficha(campana_id)["version"]
        return self.en_panel("POST", f"{PANEL_CAMPANAS}/{campana_id}/cerrar", version=v)

    def en_panel(self, metodo: str, ruta: str, **datos: Any):
        return escribir(self.panel, metodo, ruta, json=datos)

    # Pedidos -------------------------------------------------------------------------------

    def peticion(self, articulo_id: int, /, **cambios: Any) -> dict[str, Any]:
        """Lo que envía la pantalla tras leer la ficha."""
        [(version, condiciones)] = consultar(
            self.base,
            "SELECT a.version, c.condiciones_version FROM articulos a "
            "JOIN campanas c ON c.id = a.campana_id WHERE a.id = :a",
            a=articulo_id,
        )
        return {
            "articulo_id": articulo_id,
            "variante": None,
            "version": version,
            "condiciones_version": condiciones,
            "acepta_condiciones": True,
            **cambios,
        }

    def pedir(self, quien: str | TestClient, articulo_id: int, /, **cambios: Any):
        c = self.clientes[quien] if isinstance(quien, str) else quien
        return escribir_cuenta(c, "POST", PEDIDOS, json=self.peticion(articulo_id, **cambios))

    def pedido(self, quien: str, articulo_id: int, **cambios: Any) -> int:
        """Un pedido nuevo, ya comprobado: su número."""
        r = self.pedir(quien, articulo_id, **cambios)
        assert r.status_code == 201, r.text
        return r.json()["pedido"]["id"]

    def comprado(self, quien: str, articulo_id: int, **cambios: Any) -> int:
        """Una compra pagada y confirmada por el aviso de Stripe."""
        n = self.pedido(quien, articulo_id, **cambios)
        assert self.pagar(n).status_code == 200
        assert self.fila(n)["estado_economico"] == "confirmado"
        return n

    def mis_pedidos(self, quien: str, **params: Any) -> list[dict[str, Any]]:
        r = self.clientes[quien].get(PEDIDOS, params=params)
        assert r.status_code == 200, r.text
        return r.json()["pedidos"]

    def anular(self, quien: str, pedido_id: int):
        return escribir_cuenta(self.clientes[quien], "POST", f"{PEDIDOS}/{pedido_id}/anular")

    def gestionar(self, pedido_id: int, accion: str, **datos: Any):
        """`anular` o `admitir` en el panel, con la versión que hay."""
        datos = datos if "version" in datos else {**datos, "version": self.version(pedido_id)}
        return self.en_panel("POST", f"{PANEL_PEDIDOS}/{pedido_id}/{accion}", **datos)

    def paso(self, pedido_id: int, estado: str, **datos: Any):
        datos = datos if "version" in datos else {**datos, "version": self.version(pedido_id)}
        return self.en_panel("PATCH", f"{PANEL_PEDIDOS}/{pedido_id}", estado=estado, **datos)

    # Stripe --------------------------------------------------------------------------------

    def sesion(self, pedido_id: int) -> str:
        [(cs,)] = consultar(
            self.base,
            "SELECT p.stripe_checkout_id FROM pagos p JOIN pedidos q ON q.pago_id = p.id "
            "WHERE q.id = :q",
            q=pedido_id,
        )
        return cs

    def pagar(self, pedido_id: int, **campos: Any):
        """La persona paga y llega el aviso."""
        return self.avisar(self.completar(pedido_id, **campos))

    def completar(self, pedido_id: int, **campos: Any):
        """La persona paga; el aviso todavía no ha llegado."""
        cs = self.sesion(pedido_id)
        sesion = self.pasarela.completar(cs, **campos)
        self.pasarela.cobrar_unico(cs)
        return sesion

    def avisar(self, sesion, tipo: str = COMPLETADA):
        return enviar_aviso(self.stripe, aviso_sesion(tipo, sesion))

    def caducar(self, pedido_id: int):
        return self.avisar(self.pasarela.caducar(self.sesion(pedido_id)), CADUCADA)

    def devolver(self, pedido_id: int, centimos: int):
        """Una devolución hecha en Stripe (negativa: una que ha fallado después), con su aviso."""
        intento = self.pasarela.sesiones[self.sesion(pedido_id)].payment_intent
        self.pasarela.reembolsar(intento, centimos)
        return self.avisar_cobro(intento)

    def avisar_cobro(self, intento: str, tipo: str = "charge.refunded"):
        return enviar_aviso(
            self.stripe, aviso_objeto(tipo, f"obj_{intento}", payment_intent=intento)
        )

    # Lo que queda guardado -----------------------------------------------------------------

    def fila(self, pedido_id: int) -> dict[str, Any]:
        [f] = consultar(self.base, "SELECT * FROM pedidos WHERE id = :i", i=pedido_id)
        return dict(f._mapping)

    def version(self, pedido_id: int) -> int:
        return self.fila(pedido_id)["version"]

    def pago(self, pedido_id: int) -> dict[str, Any]:
        [f] = consultar(
            self.base,
            "SELECT p.* FROM pagos p JOIN pedidos q ON q.pago_id = p.id WHERE q.id = :i",
            i=pedido_id,
        )
        return dict(f._mapping)

    def estados(self) -> list[tuple[str, str | None]]:
        return [
            tuple(f)
            for f in consultar(
                self.base, "SELECT estado_economico, estado_logistico FROM pedidos ORDER BY id"
            )
        ]

    def incidencias(self, abiertas: bool = True) -> list[dict[str, Any]]:
        filtro = "WHERE estado = 'abierta'" if abiertas else ""
        filas = consultar(
            self.base, f"SELECT tipo, detalle, pago_id FROM incidencias_pago {filtro} ORDER BY id"
        )
        return [dict(f._mapping) for f in filas]

    def acciones(self, *prefijos: str) -> list[tuple[str, str, dict[str, Any]]]:
        """Acción, quién y datos, de la más antigua a la más reciente."""
        filas = consultar(self.base, "SELECT accion, actor_tipo, datos FROM auditoria ORDER BY id")
        return [tuple(f) for f in filas if f.accion.startswith(prefijos)]

    def contar(self, tabla: str) -> int:
        return consultar(self.base, f"SELECT count(*) FROM {tabla}")[0][0]
