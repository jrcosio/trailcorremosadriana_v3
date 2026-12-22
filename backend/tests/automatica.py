"""Ayudante de las pruebas de la renovación automática (feature 016, research R23).

`Caso` reúne la base, el doble de Stripe y dos clientes: el de la persona, con su sesión, y el que
usa Stripe para enviar los avisos. Sus métodos recorren la contratación como lo haría una persona.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from tests.conftest import (
    aviso_objeto,
    aviso_sesion,
    cliente_pagos,
    consultar,
    crear_cuenta,
    entrar_cuenta,
    enviar_aviso,
    escribir_cuenta,
    plan_automatico,
)
from tests.pasarela_simulada import CLAVE_PRUEBAS, SECRETO_AVISOS_PRUEBAS, PasarelaSimulada

CHECKOUT = "/api/area/yo/checkout"
MEMBRESIA = "/api/area/yo/membresia"
RENOVACION = "/api/area/yo/renovacion"
PORTAL = "/api/area/yo/portal"
AUTOMATICA = {"plan": "base", "renovacion": "automatica", "acepta_renovacion": True}
MANUAL = {"plan": "base", "renovacion": "manual"}


def ajustes(**cambios) -> Settings:
    valores = {
        "area_activa": "si",
        "pagos_activos": "si",
        "stripe_secret_key": CLAVE_PRUEBAS,
        "stripe_webhook_secret": SECRETO_AVISOS_PRUEBAS,
    }
    return Settings(**{**valores, **cambios})


class Caso:
    def __init__(self, base: str, ip: str = "203.0.113.90") -> None:
        self.base = base
        self.pasarela = PasarelaSimulada()
        plan_automatico(base, self.pasarela, "base", 2000)
        plan_automatico(base, self.pasarela, "colaborador", 3500)
        self.cuenta = crear_cuenta(base)
        self.persona = cliente_pagos(base, self.pasarela, ip=ip)
        self.stripe = cliente_pagos(base, self.pasarela, ip="203.0.113.91")
        assert entrar_cuenta(self.persona).status_code == 200

    def cerrar(self) -> None:
        self.persona.close()
        self.stripe.close()

    # La persona ----------------------------------------------------------------------------

    def post(self, ruta: str, **datos):
        return escribir_cuenta(self.persona, "POST", ruta, json=datos)

    def contratar(self, **cambios):
        return self.post(CHECKOUT, **{**AUTOMATICA, **cambios})

    def membresia(self, actualizar: bool = False) -> dict[str, Any]:
        r = self.persona.get(MEMBRESIA, params={"actualizar": "1"} if actualizar else None)
        assert r.status_code == 200, r.text
        return r.json()

    def bloque(self, actualizar: bool = False) -> dict[str, Any]:
        return self.membresia(actualizar)["renovacion"]

    def cambiar(self, modo: str, version: int | None = None, **datos):
        if modo == "automatica":
            datos.setdefault("acepta_renovacion", True)
        if version is None:
            version = self.bloque()["version"]
        return self.post(RENOVACION, modo=modo, version=version, **datos)

    # Stripe --------------------------------------------------------------------------------

    def ultima_sesion(self) -> str:
        return list(self.pasarela.sesiones)[-1]

    def avisar(self, cuerpo: bytes, esperado: int = 200):
        r = enviar_aviso(self.stripe, cuerpo)
        assert r.status_code == esperado, r.text
        return r

    def avisar_objeto(self, tipo: str, objeto_id: str, esperado: int = 200, **campos):
        return self.avisar(aviso_objeto(tipo, objeto_id, **campos), esperado)

    def avisar_sesion(self, sesion, tipo: str = "checkout.session.completed", esperado=200):
        return self.avisar(aviso_sesion(tipo, sesion), esperado)

    def avisar_cobro(self, payment_intent: str, tipo: str = "charge.refunded", esperado=200):
        return self.avisar_objeto(tipo, "ch_test", esperado, payment_intent=payment_intent)

    def activar(self, *, ahora: datetime | None = None, avisar: bool = True, **cambios) -> str:
        """Contrata, termina en Stripe y entrega los avisos. Devuelve la suscripción."""
        r = self.contratar(**cambios)
        assert r.status_code == 201, r.text
        sesion = self.pasarela.completar_suscripcion(self.ultima_sesion(), ahora=ahora)
        if avisar:
            self.avisar_sesion(sesion)
            self.avisar_objeto("customer.subscription.created", sesion.suscripcion)
            if sesion.factura:
                self.avisar_objeto("invoice.paid", sesion.factura)
        assert sesion.suscripcion is not None
        return sesion.suscripcion

    def renovar(self, suscripcion: str, *, pagada: bool = True, avisar: bool = True, **campos):
        factura = self.pasarela.renovar(suscripcion, pagada=pagada, **campos)
        if avisar:
            tipo = "invoice.paid" if pagada else "invoice.payment_failed"
            self.avisar_objeto("customer.subscription.updated", suscripcion)
            self.avisar_objeto(tipo, factura.id)
        return factura

    # La base -------------------------------------------------------------------------------

    def filas(self, sql: str, **p) -> list[dict[str, Any]]:
        return [dict(f._mapping) for f in consultar(self.base, sql, **p)]

    def suscripciones(self) -> list[dict[str, Any]]:
        return self.filas("SELECT * FROM suscripciones ORDER BY id")

    def suscripcion(self) -> dict[str, Any]:
        [s] = self.suscripciones()
        return s

    def pagos(self) -> list[dict[str, Any]]:
        return self.filas("SELECT * FROM pagos ORDER BY id")

    def anualidades(self) -> list[dict[str, Any]]:
        return self.filas("SELECT * FROM anualidades ORDER BY inicio, id")

    def incidencias(self) -> list[dict[str, Any]]:
        return self.filas("SELECT * FROM incidencias_pago ORDER BY id")

    def correos(self) -> list[str]:
        return [f["plantilla"] for f in self.filas("SELECT plantilla FROM correos ORDER BY id")]

    def auditoria(self, accion: str) -> list[dict[str, Any]]:
        return self.filas("SELECT * FROM auditoria WHERE accion = :a ORDER BY id", a=accion)

    def socio(self) -> dict[str, Any]:
        [s] = self.filas("SELECT * FROM socios")
        return s

    def recuento(self) -> dict[str, int]:
        """Lo que nunca debe duplicarse, con avisos repetidos o conciliando otra vez."""
        tablas = ("suscripciones", "pagos", "socios", "anualidades", "correos", "incidencias_pago")
        return {t: self.filas(f"SELECT count(*) AS n FROM {t}")[0]["n"] for t in tablas}

    def en_base(self, hacer) -> Any:
        """Ejecuta `hacer(db)` con una sesión propia y confirma."""
        engine = create_engine(self.base)
        try:
            with Session(engine, expire_on_commit=False) as db:
                resultado = hacer(db)
                db.commit()
                return resultado
        finally:
            engine.dispose()

    def fabrica(self) -> sessionmaker[Session]:
        return sessionmaker(bind=create_engine(self.base), expire_on_commit=False)
