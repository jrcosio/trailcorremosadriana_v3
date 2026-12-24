"""Una persona con actividad en todos los módulos, para «mis datos» y la baja (feature 025, US7).

Lo que se escribe de ella lleva su marca, y lo que escribe para el grupo, otra: buscarlas en un
archivo o en la base dice qué queda.
Las personas, los lugares y los textos son inventados. Casi todo se hace por la API o el servicio.
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from app.models import Pago
from app.services import designaciones, membresia, pagos, vinculos
from tests.automatica import Caso
from tests.biblioteca import crear as crear_ruta
from tests.conftest import (
    conceder,
    consultar,
    crear_cuenta,
    escribir_cuenta,
    importar_datos,
    plan_automatico,
)
from tests.corredores import abrir, admin_de, clasificar, en_sesion, pedir, prueba, version_de
from tests.corredores import vincular as vincular_dorsal
from tests.encargos import Puesto
from tests.salidas import PANEL, QUEDADAS, con_plaza, cuerpo, designar, mover, quedada, subir_track

OTRA_CLASE = "trail-27k-2025"
CONTRASENA = "clave-corredor-segura"


class Persona:
    def __init__(
        self, p: Puesto, disco: Path, marca: str, nombre: str, apellidos: str, telefono: str
    ) -> None:
        self.p, self.disco, self.marca = p, disco, marca
        self.nombre, self.apellidos, self.telefono = nombre, apellidos, telefono
        self.correo = f"{marca}@example.test"
        self.id = crear_cuenta(p.base, self.correo, nombre=nombre, apellidos=apellidos)
        p.cuentas[marca] = self.id
        self.quedadas: dict[str, int] = {}
        self.pedidos: dict[str, int] = {}

    def texto(self, que: str) -> str:
        return f"{que} {self.marca}"

    def para_todos(self, que: str) -> str:
        """Títulos de quedadas, rutas y artículos: siguen después de la baja."""
        return f"{que} {self.marca[::-1]}"

    @property
    def suyos(self) -> list[str]:
        """Lo que dice quién es y lo que escribió sobre sí misma (FR-031)."""
        return [
            self.nombre,
            self.apellidos,
            self.correo,
            f"nuevo-{self.marca}@example.test",
            self.telefono,
            self.texto("Comentario privado de"),
            self.texto("Respuesta de"),
            self.texto("Responsable"),
            *(f"{que}-{self.marca}.gpx" for que in ("vuelta", "ruta", "suelto")),
        ]

    @property
    def anotados(self) -> list[str]:
        """Lo que la administración escribió de ella: en su ficha, en un pedido o en una plaza."""
        return [
            self.texto(que)
            for que in (
                "Alta manual de",
                "Anulada a",
                "Ya no organiza",
                "Nota del pago de",
                "Pedido anulado a",
                "Plaza liberada a",
            )
        ]

    @property
    def internos(self) -> list[str]:
        return [*self.anotados, self.texto("Nota interna de")]

    # Su actividad --------------------------------------------------------------------------

    def hacer_de_todo(self, dorsal: str, otro_dorsal: str) -> None:
        self.entrar()
        self.cuotas()
        self.perfil()
        self.pasaporte(dorsal, otro_dorsal)
        self.entrenamientos()
        self.articulos()
        self.envio()

    def entrar(self) -> None:
        self.c = self.p.cliente(self.marca, media_dir=str(self.disco))
        self.p.clientes[self.marca] = self.c

    def _api(self, metodo: str, ruta: str, esperado: int = 200, **datos: Any) -> dict[str, Any]:
        r = escribir_cuenta(self.c, metodo, ruta, json=datos)
        assert r.status_code == esperado, r.text
        return r.json()

    def cuotas(self) -> None:
        """Dos antiguas a mano, una de ellas anulada, y la de ahora con renovación automática."""
        base, admin, ahora = self.p.base, admin_de(self.p.base), datetime.now(UTC)
        for dias in (800, 400):
            alta = conceder(
                base,
                self.id,
                origen="manual",
                ahora=ahora - timedelta(days=dias),
                motivo=self.texto("Alta manual de"),
            )
        en_sesion(
            base,
            lambda db: membresia.revocar_anualidad(
                db, alta["anualidad_id"], self.texto("Anulada a"), admin
            ),
        )
        caso = Caso.__new__(Caso)
        caso.base, caso.pasarela, caso.cuenta = base, self.p.pasarela, self.id
        caso.persona, caso.stripe = self.c, self.p.stripe
        self.suscripcion = caso.activar()

        def con_incidencia(db):
            pago = db.query(Pago).filter_by(cuenta_id=self.id).one()
            pagos.incidencia(db, "importe", pago, None, 2000, 1999)
            db.flush()
            inc = db.execute(
                pagos.select(pagos.IncidenciaPago).where(pagos.IncidenciaPago.pago_id == pago.id)
            ).scalar_one()
            nota = self.texto("Nota del pago de")
            pagos.resolver_incidencia(db, inc.id, nota, inc.version, admin)

        en_sesion(base, con_incidencia)

    def perfil(self) -> None:
        version = self.c.get("/api/area/yo").json()["perfil"]["version"]
        self._api(
            "PATCH",
            "/api/area/yo/perfil",
            nombre=self.nombre,
            apellidos=self.apellidos,
            telefono=self.telefono,
            talla_camiseta="M",
            talla_sudadera="L",
            acepta_comunicaciones=True,
            visible_en_listados=True,
            version=version,
        )
        self._api(
            "POST",
            "/api/area/yo/correo",
            correo_nuevo=f"nuevo-{self.marca}@example.test",
            password=CONTRASENA,
        )

    def pasaporte(self, dorsal: str, otro_dorsal: str) -> None:
        """Una solicitud con su aclaración y un resultado confirmado de otro año."""
        base, admin = self.p.base, admin_de(self.p.base)
        s = pedir(base, self.id, dorsal, comentario=self.texto("Comentario privado de"))
        en_sesion(
            base,
            lambda db: vinculos.pedir_aclaracion(
                db,
                s,
                version_de(base, s),
                admin,
                self.texto("Pregunta a"),
                self.texto("Nota interna de"),
            ),
        )
        self._api(
            "POST",
            f"/api/area/yo/vinculos/{s}/respuesta",
            respuesta=self.texto("Respuesta de"),
            version=version_de(base, s),
        )
        vincular_dorsal(base, self.id, otro_dorsal, OTRA_CLASE)

    def _track(self, que: str, para: str | None = None) -> int:
        r = subir_track(self.c, nombre=f"{que}-{self.marca}.gpx", para=para)
        assert r.status_code == 201, r.text
        return r.json()["id"]

    def entrenamientos(self) -> None:
        """Fue organizadora, dejó de serlo y ha vuelto: dos quedadas, una ruta y un track suelto."""
        base, admin = self.p.base, admin_de(self.p.base)
        antes = designar(base, self.id)
        en_sesion(
            base,
            lambda db: designaciones.revocar(db, antes, admin, self.texto("Ya no organiza")) and 0,
        )
        designar(base, self.id)
        for cuando in ("pasada", "proxima"):
            datos = cuerpo(
                titulo=self.para_todos(f"Salida {cuando}"), responsable=self.texto("Responsable")
            )
            if cuando == "proxima":
                datos["gpx_id"] = self._track("vuelta")
            self.quedadas[cuando] = self._api("POST", QUEDADAS, 201, **datos)["id"]
        mover(base, self.quedadas["pasada"])
        r = crear_ruta(self.c, titulo=self.para_todos("Ruta"), gpx_id=self._track("ruta", "ruta"))
        assert r.status_code == 201, r.text
        self.suelto = self._track("suelto")

    def articulos(self) -> None:
        campana = self.p.campana()
        de_pago = self.p.articulo(campana, self.para_todos("Sudadera"), precio=1500)
        regalo = self.p.articulo(campana, self.para_todos("Pulsera"))
        self.pedidos = {
            "pagado": self.p.comprado(self.marca, de_pago),
            "regalo": self.p.pedido(self.marca, regalo),
        }
        anulado = self.p.pedido(self.marca, self.p.articulo(campana, "Gorra ficticia"))
        r = self.p.gestionar(anulado, "anular", motivo=self.texto("Pedido anulado a"))
        assert r.status_code == 200, r.text

    def envio(self) -> None:
        consultar(
            self.p.base,
            "WITH e AS (INSERT INTO envios (asunto) VALUES (:a) RETURNING id) "
            "INSERT INTO correos (cuenta_id, destinatario, plantilla, envio_id, estado, enviado_en)"
            " SELECT :c, '', 'envio', id, 'enviado', now() FROM e",
            a=self.para_todos("Novedades"),
            c=self.id,
        )


def dos_personas(p: Puesto, disco: Path) -> tuple[Persona, Persona]:
    """Zoraida y Berta han hecho lo mismo, y cada una va a las quedadas de la otra."""
    importar_datos(p.base)
    plan_automatico(p.base, p.pasarela)
    abrir(p.base)
    clasificar(p.base)
    prueba(p.base, 2025)
    clasificar(p.base, anio=2025)
    z = Persona(p, disco, "zoraida", "Zoraida", "Quintanilla Bermejo", "+34 612 345 678")
    b = Persona(p, disco, "berta", "Berta", "Lizarraga Otxoa", "+34 698 765 432")
    z.hacer_de_todo("101", "102")
    b.hacer_de_todo("102", "101")
    for quien, de in ((z, b), (b, z)):
        for q in de.quedadas.values():
            con_plaza(p.base, q, quien.id)
    ajena = quedada(p.base, titulo="Salida de la asociación", responsable="La asociación")
    con_plaza(p.base, ajena, z.id)
    otra = quedada(p.base, titulo="Salida sin plaza", responsable="La asociación")
    for quien in (z, b):
        plaza = con_plaza(p.base, otra, quien.id)
        r = p.en_panel(
            "POST",
            f"{PANEL}/{otra}/participantes/{plaza}/liberar",
            motivo=quien.texto("Plaza liberada a"),
        )
        assert r.status_code == 200, r.text
    return z, b


def filas_con(url: str, texto: str) -> list[tuple[str, str]]:
    """Tabla y fila entera de cada sitio de la base en el que aparece ese texto."""
    tablas = [
        f[0]
        for f in consultar(
            url,
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' "
            "AND table_type = 'BASE TABLE' ORDER BY 1",
        )
    ]
    return [
        (t, fila)
        for t in tablas
        for (fila,) in consultar(
            url,
            f"SELECT fila::text FROM {t} fila WHERE fila::text ILIKE :x",  # noqa: S608
            x=f"%{texto}%",
        )
    ]


def donde(url: str, texto: str) -> list[str]:
    return sorted({tabla for tabla, _ in filas_con(url, texto)})
