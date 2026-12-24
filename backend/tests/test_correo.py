"""Feature 013 · Cola de correo (FR-040–FR-043, research R13–R15) contra PostgreSQL real."""

import io
import signal
import smtplib
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app import cli
from app.correo import plantillas
from app.correo.transporte import (
    ErrorPermanente,
    ErrorTemporal,
    TransporteMemoria,
    TransporteNinguno,
    TransporteSmtp,
)
from app.models import Correo
from app.services import correo
from tests.conftest import consultar

AREA = "http://localhost:8080/area-penasagra"
DATOS = {
    "verificar_correo": {
        "nombre": "Ana",
        "enlace": f"{AREA}/verificacion?token=abc",
        "caduca": "2026-12-22T17:30:00+00:00",
        "area": AREA,
    },
    "ya_tienes_cuenta": {
        "nombre": "Ana",
        "acceso": f"{AREA}/acceso",
        "recuperar": f"{AREA}/recuperar",
        "area": AREA,
    },
    "restablecer": {
        "nombre": "Ana",
        "enlace": f"{AREA}/recuperar?token=abc",
        "caduca": "2026-12-20T18:30:00+00:00",
        "area": AREA,
    },
    "cambiar_correo": {
        "nombre": "Ana",
        "enlace": f"{AREA}/verificacion?token=abc",
        "caduca": "2026-12-21T17:30:00+00:00",
        "area": AREA,
    },
    "aviso_cambio_correo": {
        "nombre": "Ana",
        "correo_nuevo": "n***@example.test",
        "fecha": "2026-12-20T17:30:00+00:00",
        "recuperar": f"{AREA}/recuperar",
        "area": AREA,
    },
    "password_cambiada": {
        "nombre": "Ana",
        "fecha": "2026-12-20T17:30:00+00:00",
        "recuperar": f"{AREA}/recuperar",
        "area": AREA,
    },
    "prueba": {"fecha": "2026-12-20T17:30:00+00:00", "area": AREA},
}
# Feature 015 · US2 (research R19): confirmaciones de la cuota, de alta y de renovación.
CUOTA = {
    "nombre": "Ana",
    "numero": "0042",
    "modalidad": "Colaborador",
    # 23:30 UTC del 31 de diciembre ya es 1 de enero en hora peninsular.
    "hasta": "2027-12-31T23:30:00.000Z",
    "importe_centimos": 3500,
    "carnet": AREA,
    "pagos": f"{AREA}/pagos",
    "area": AREA,
}
DATOS["cuota_alta"] = CUOTA
DATOS["cuota_renovacion"] = CUOTA


@pytest.fixture
def fabrica(base_migrada: str) -> Iterator[sessionmaker[Session]]:
    engine = create_engine(base_migrada)
    yield sessionmaker(bind=engine, expire_on_commit=False)
    engine.dispose()


def _encolar(fabrica, *destinatarios: str, plantilla: str = "verificar_correo") -> None:
    with fabrica() as db:
        for d in destinatarios:
            correo.encolar(db, d, plantilla, DATOS[plantilla])
        db.commit()


def _filas(fabrica) -> list[Correo]:
    with fabrica() as db:
        return list(db.scalars(select(Correo).order_by(Correo.id)).all())


def _proceso(url: str):
    return consultar(
        url, "SELECT ultimo_intento_en, ultimo_exito_en, ultimo_error, detalle FROM procesos"
    )


def test_rollback_no_deja_correos(fabrica):
    with fabrica() as db:
        correo.encolar(db, "a@example.test", "prueba", DATOS["prueba"])
        db.rollback()
    assert _filas(fabrica) == []


def test_plantilla_desconocida_no_se_encola(fabrica):
    with fabrica() as db, pytest.raises(ValueError):
        correo.encolar(db, "a@example.test", "inventada", {})


def test_envia_una_vez_vacia_datos_y_registra_proceso(fabrica, base_migrada):
    _encolar(fabrica, "a@example.test")
    t = TransporteMemoria()
    r = correo.procesar_lote(fabrica, t)
    assert (r.enviados, r.reprogramados, r.fallidos) == (1, 0, 0)
    [m] = t.enviados
    assert m.destinatario == "a@example.test"
    assert "token=abc" in m.texto and "token=abc" in m.html
    [fila] = _filas(fabrica)
    assert fila.estado == "enviado" and fila.enviado_en is not None
    assert fila.datos == {} and fila.intentos == 1 and fila.reclamado_hasta is None
    [(intento, exito, error, detalle)] = _proceso(base_migrada)
    assert intento and exito and error is None
    assert detalle["enviados"] == 1 and detalle["ultimo_envio_en"]

    # Lo enviado no se reenvía.
    assert correo.procesar_lote(fabrica, t).total == 0
    assert len(t.enviados) == 1


def test_skip_locked_dos_conexiones_no_toman_la_misma_fila(fabrica):
    _encolar(fabrica, "bloqueado@example.test", "libre@example.test")
    primera = _filas(fabrica)[0].id
    with fabrica() as otra:
        # Otra conexión tiene la primera fila bloqueada (como otro worker a mitad de reclamo).
        otra.execute(select(Correo).where(Correo.id == primera).with_for_update())
        t = TransporteMemoria()
        r = correo.procesar_lote(fabrica, t)
        assert r.enviados == 1
        assert [m.destinatario for m in t.enviados] == ["libre@example.test"]
        otra.rollback()
    t2 = TransporteMemoria()
    correo.procesar_lote(fabrica, t2)
    assert [m.destinatario for m in t2.enviados] == ["bloqueado@example.test"]


def test_reclama_de_nuevo_al_vencer_el_plazo(fabrica, base_migrada):
    _encolar(fabrica, "caido@example.test", "vigente@example.test")
    consultar(
        base_migrada,
        "UPDATE correos SET estado = 'enviando', intentos = 1, reclamado_hasta = "
        "CASE WHEN destinatario = 'caido@example.test' THEN now() - interval '1 minute' "
        "ELSE now() + interval '4 minutes' END",
    )
    t = TransporteMemoria()
    correo.procesar_lote(fabrica, t)
    assert [m.destinatario for m in t.enviados] == ["caido@example.test"]
    caido, vigente = _filas(fabrica)
    assert caido.estado == "enviado" and caido.intentos == 2
    assert vigente.estado == "enviando"


def test_reintenta_con_espera_creciente_y_falla_al_sexto(fabrica, base_migrada):
    _encolar(fabrica, "a@example.test")
    t = TransporteMemoria(fallos=[ErrorTemporal("SMTPServerDisconnected")] * 6)
    futuro = datetime.now(UTC) + timedelta(days=1)
    for intento, espera in enumerate(correo.ESPERAS, start=1):
        antes = datetime.now(UTC)
        r = correo.procesar_lote(fabrica, t, ahora=futuro)
        assert r.reprogramados == 1
        [fila] = _filas(fabrica)
        assert fila.estado == "pendiente" and fila.intentos == intento
        assert antes + espera - timedelta(seconds=5) <= fila.disponible_en
        assert fila.disponible_en <= datetime.now(UTC) + espera
        assert fila.datos != {}  # aún se puede reenviar
    r = correo.procesar_lote(fabrica, t, ahora=futuro)
    assert r.fallidos == 1
    [fila] = _filas(fabrica)
    assert fila.estado == "fallido" and fila.intentos == correo.MAX_INTENTOS
    assert fila.datos == {} and "SMTPServerDisconnected" in fila.ultimo_error
    [(_, exito, error, detalle)] = _proceso(base_migrada)
    assert exito is None and "SMTPServerDisconnected" in error
    assert detalle["fallidos"] == 1


def test_error_permanente_falla_sin_reintentar(fabrica):
    _encolar(fabrica, "rechazado@example.test")
    t = TransporteMemoria(fallos=[ErrorPermanente("SMTPRecipientsRefused (código 550)")])
    assert correo.procesar_lote(fabrica, t).fallidos == 1
    [fila] = _filas(fabrica)
    assert fila.estado == "fallido" and fila.intentos == 1 and fila.datos == {}
    assert "rechazado@example.test" not in fila.ultimo_error


def test_transporte_ninguno_deja_la_cola_pendiente(fabrica, base_migrada):
    _encolar(fabrica, "a@example.test")
    assert correo.procesar_lote(fabrica, TransporteNinguno()).total == 0
    [fila] = _filas(fabrica)
    assert fila.estado == "pendiente" and fila.intentos == 0
    [(_, _, error, _)] = _proceso(base_migrada)
    assert error == correo.TRANSPORTE_DESACTIVADO


def test_clave_unica_no_duplica(fabrica):
    for _ in range(2):
        with fabrica() as db:
            correo.encolar(db, "a@example.test", "prueba", DATOS["prueba"], clave_unica="x:1")
            db.commit()
    assert len(_filas(fabrica)) == 1


def test_cancelar_de_cuenta_quita_direccion_y_datos(fabrica, base_migrada):
    from tests.conftest import crear_cuenta

    cuenta_id = crear_cuenta(base_migrada)
    with fabrica() as db:
        correo.encolar(db, "ana@example.test", "prueba", DATOS["prueba"], cuenta_id=cuenta_id)
        correo.encolar(db, "ana@example.test", "prueba", DATOS["prueba"], cuenta_id=cuenta_id)
        db.commit()
    correo.procesar_lote(fabrica, TransporteMemoria(), limite=1)
    with fabrica() as db:
        assert correo.cancelar_de_cuenta(db, cuenta_id, "baja@baja.invalid") == 1
        db.commit()
    enviado, cancelado = _filas(fabrica)
    assert enviado.estado == "enviado" and cancelado.estado == "cancelado"
    assert {enviado.destinatario, cancelado.destinatario} == {"baja@baja.invalid"}
    assert cancelado.datos == {}


def test_plantillas_texto_html_escape_y_hora_peninsular():
    for nombre, datos in DATOS.items():
        m = plantillas.renderizar(nombre, "a@example.test", datos)
        assert m.asunto and m.texto and m.html.startswith("<!DOCTYPE html>")
        assert "Trail Peñasagra" in m.texto and AREA in m.texto
        if "nombre" in datos:
            assert "Hola, Ana:" in m.texto
    # 17:30 UTC del 20 de diciembre son las 18:30 en hora peninsular (invierno).
    m = plantillas.renderizar("password_cambiada", "a@example.test", DATOS["password_cambiada"])
    assert "20/12/2026 a las 18:30" in m.texto
    hostil = {**DATOS["verificar_correo"], "nombre": "<b>Ana</b>", "enlace": f"{AREA}?a=1&b=2"}
    m = plantillas.renderizar("verificar_correo", "a@example.test", hostil)
    assert "&lt;b&gt;Ana&lt;/b&gt;" in m.html and "<b>Ana</b>" not in m.html
    assert "a=1&amp;b=2" in m.html
    with pytest.raises(KeyError):
        plantillas.renderizar("verificar_correo", "a@example.test", {"nombre": "Ana"})


@pytest.mark.parametrize(
    ("plantilla", "asunto", "frase"),
    [
        (
            "cuota_alta",
            "Ya eres socio de la Asociación Peñasagra",
            "ya eres socio de la Asociación Peñasagra",
        ),
        ("cuota_renovacion", "Hemos renovado tu cuota", "hemos renovado tu membresía"),
    ],
)
def test_confirmaciones_de_la_cuota(plantilla, asunto, frase):
    m = plantillas.renderizar(plantilla, "a@example.test", CUOTA)
    assert m.asunto == asunto and frase in m.texto
    for dato in (
        "Número de socio: 0042",
        "Modalidad: Colaborador",
        "Vigente hasta: 01/01/2028 (hora peninsular)",
        "Importe pagado: 35,00 €",
        f"Ver mi carnet: {AREA}",
        f"Ver mis pagos: {AREA}/pagos",
    ):
        assert dato in m.texto
    assert f'href="{AREA}/pagos"' in m.html
    # Sin referencias de Stripe ni de la tarjeta, ni textos de reembolso (P27).
    for ausente in ("Stripe", "stripe", "tarjeta", "cs_", "pi_", "reembolso", "factura"):
        assert ausente not in m.texto and ausente not in m.html


@pytest.mark.parametrize(
    ("centimos", "texto"),
    [
        (0, "0,00 €"),
        (5, "0,05 €"),
        (2000, "20,00 €"),
        (123456, "1234,56 €"),
        (1234500, "12.345,00 €"),
        (100_000_000, "1.000.000,00 €"),
    ],
)
def test_importe_en_euros_como_en_el_area(centimos, texto):
    assert plantillas.importe_en_euros(centimos) == texto


def test_orden_procesar_correos_sin_direcciones_en_la_salida(fabrica, base_migrada):
    _encolar(fabrica, "a@example.test", "b@example.test")
    salida = io.StringIO()
    t = TransporteMemoria()
    codigo = cli.main(["procesar-correos"], database_url=base_migrada, salida=salida, transporte=t)
    assert codigo == cli.OK
    assert "2 enviados" in salida.getvalue()
    assert "@" not in salida.getvalue() and "token" not in salida.getvalue()
    assert len(t.enviados) == 2


# ── US10 · Operación del worker (FR-043, FR-044, FR-051) ────────────────────────────────────


RECHAZO_550 = "SMTPRecipientsRefused (código 550)"


def _orden(base: str, *argv: str, transporte=None) -> tuple[int, str]:
    salida = io.StringIO()
    codigo = cli.main(list(argv), database_url=base, salida=salida, transporte=transporte)
    return codigo, salida.getvalue()


def test_orden_correo_prueba_encola_y_con_ya_la_envia(fabrica, base_migrada):
    t = TransporteMemoria()
    codigo, texto = _orden(base_migrada, "correo-prueba", " Prueba@Example.test ", transporte=t)
    assert codigo == cli.OK and "el servicio worker lo enviará" in texto
    [fila] = _filas(fabrica)
    assert (fila.plantilla, fila.destinatario, fila.estado) == (
        "prueba",
        "prueba@example.test",
        "pendiente",
    )
    assert t.enviados == []  # sin --ya, lo envía el worker

    codigo, texto = _orden(
        base_migrada, "correo-prueba", "prueba@example.test", "--ya", transporte=t
    )
    assert codigo == cli.OK and texto.strip().endswith("Correo de prueba enviado.")
    # El lote saca también el que esperaba en la cola: los dos, una sola vez cada uno.
    assert [m.destinatario for m in t.enviados] == ["prueba@example.test"] * 2
    assert t.enviados[0].asunto == "Correo de prueba del Trail Peñasagra"
    assert "/area-penasagra" in t.enviados[0].texto
    assert all(f.estado == "enviado" and f.datos == {} for f in _filas(fabrica))
    assert "@" not in texto


def test_orden_correo_prueba_rechaza_una_direccion_no_valida(fabrica, base_migrada):
    codigo, texto = _orden(base_migrada, "correo-prueba", "no-es-un-correo")
    assert codigo == cli.INVALIDO and texto.strip() == "Revisa el campo «destinatario»."
    assert _filas(fabrica) == []


@pytest.mark.parametrize(
    ("transporte", "esperado"),
    [
        (
            lambda: TransporteMemoria(fallos=[ErrorPermanente(RECHAZO_550)]),
            "No se ha podido enviar: Error permanente: SMTPRecipientsRefused (código 550).",
        ),
        (
            lambda: TransporteMemoria(fallos=[ErrorTemporal("SMTPServerDisconnected")]),
            "No se ha podido enviar; se reintentará: Error temporal: SMTPServerDisconnected.",
        ),
        (
            TransporteNinguno,
            "Sigue en la cola: el transporte de correo está desactivado.",
        ),
    ],
    ids=["permanente", "temporal", "sin-transporte"],
)
def test_orden_correo_prueba_dice_por_que_no_salio(fabrica, base_migrada, transporte, esperado):
    codigo, texto = _orden(
        base_migrada, "correo-prueba", "prueba@example.test", "--ya", transporte=transporte()
    )
    assert codigo == cli.ERROR and texto.strip().endswith(esperado)
    assert "@" not in texto


class _SenalAlEnviar(TransporteMemoria):
    """Recibe SIGTERM (`docker compose stop worker`) mientras envía el primer correo."""

    def enviar(self, mensaje):
        if not self.enviados:
            signal.raise_signal(signal.SIGTERM)
        super().enviar(mensaje)


def test_el_bucle_continuo_termina_tras_la_senal_sin_dejar_filas_enviando(fabrica, base_migrada):
    _encolar(fabrica, "a@example.test", "b@example.test", "c@example.test")
    previo = signal.getsignal(signal.SIGTERM)
    t = _SenalAlEnviar()
    codigo, texto = _orden(
        base_migrada, "procesar-correos", "--continuo", "--intervalo", "30", transporte=t
    )
    assert codigo == cli.OK and texto.strip().endswith("Servicio de correo detenido.")
    # Termina el lote en curso: los tres salen una vez y ninguno se queda en «enviando».
    assert len(t.enviados) == 3
    assert [f.estado for f in _filas(fabrica)] == ["enviado"] * 3
    # Devuelve el manejador que había antes (Ctrl+C sigue funcionando en el proceso).
    assert signal.getsignal(signal.SIGTERM) is previo


def test_la_senal_llega_al_lote_en_curso(base_migrada, monkeypatch):
    """Feature 024: a mitad de un envío masivo no espera a terminar los veinte."""
    vistos = []

    def lote(_fabrica, _transporte, parar):
        vistos.append(parar())
        signal.raise_signal(signal.SIGTERM)
        vistos.append(parar())
        return correo.ResultadoLote()

    monkeypatch.setattr(correo, "procesar_lote", lote)
    codigo, _ = _orden(
        base_migrada, "procesar-correos", "--continuo", transporte=TransporteMemoria()
    )
    assert codigo == cli.OK and vistos == [False, True]


def _ajustes_smtp() -> SimpleNamespace:
    return SimpleNamespace(
        smtp_host="smtp.example.test",
        smtp_port=587,
        smtp_usuario="trail",
        smtp_password="clave-smtp-secreta",
        smtp_seguridad="starttls",
        correo_remitente="Trail Peñasagra <no-responder@example.test>",
    )


class _SmtpQueRechaza:
    """Servidor SMTP simulado: el rechazo repite la dirección, como hacen los servidores reales."""

    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self, **kwargs):
        pass

    def login(self, usuario, password):
        pass

    def send_message(self, msg):
        texto = f"5.1.1 <{msg['To']}>: Recipient address rejected".encode()
        raise smtplib.SMTPRecipientsRefused({msg["To"]: (550, texto)})


class _SmtpSinPermiso(_SmtpQueRechaza):
    """Rechaza la contraseña mientras `corregida` sea falso y repite el usuario en su respuesta."""

    corregida = False
    enviados: list[str] = []

    def login(self, usuario, password):
        if not type(self).corregida:
            raise smtplib.SMTPAuthenticationError(535, f"5.7.8 bad login: {usuario}".encode())

    def send_message(self, msg):
        type(self).enviados.append(msg["To"])


def test_una_contrasena_rechazada_no_pierde_el_correo(fabrica, base_migrada, monkeypatch):
    """Decisión P33: se reintenta con las esperas de siempre y sale al corregirla."""
    monkeypatch.setattr(smtplib, "SMTP", _SmtpSinPermiso)
    monkeypatch.setattr(_SmtpSinPermiso, "corregida", False)
    monkeypatch.setattr(_SmtpSinPermiso, "enviados", [])
    transporte = TransporteSmtp(_ajustes_smtp())
    _encolar(fabrica, "ana@example.test")
    antes = datetime.now(UTC)
    assert correo.procesar_lote(fabrica, transporte).reprogramados == 1
    [fila] = _filas(fabrica)
    assert (fila.estado, fila.intentos) == ("pendiente", 1) and fila.datos != {}
    assert fila.disponible_en >= antes + correo.ESPERAS[0]
    assert fila.ultimo_error == "Error temporal: SMTPAuthenticationError (código 535)"
    [(_, exito, error, _)] = _proceso(base_migrada)  # el panel lo muestra desde el primer intento
    assert exito is None and error == fila.ultimo_error

    _SmtpSinPermiso.corregida = True
    assert correo.procesar_lote(fabrica, transporte, ahora=fila.disponible_en).enviados == 1
    [fila] = _filas(fabrica)
    assert fila.estado == "enviado" and _SmtpSinPermiso.enviados == ["ana@example.test"]


def test_rechazo_permanente_queda_fallido_sin_secretos_y_en_el_resumen(
    fabrica, base_migrada, cliente_admin, monkeypatch
):
    monkeypatch.setattr(smtplib, "SMTP", _SmtpQueRechaza)
    ajustes = _ajustes_smtp()
    _encolar(fabrica, "rechazado@example.test")
    assert correo.procesar_lote(fabrica, TransporteSmtp(ajustes)).fallidos == 1
    [fila] = _filas(fabrica)
    assert (fila.estado, fila.intentos, fila.datos) == ("fallido", 1, {})
    assert fila.ultimo_error == "Error permanente: SMTPRecipientsRefused (código 550)"

    r = cliente_admin.get("/api/admin/area/resumen")
    assert r.status_code == 200
    resumen = r.json()
    assert resumen["correos"]["fallidos"] == 1
    assert resumen["worker"]["ultimo_error"] == fila.ultimo_error
    assert resumen["worker"]["ultimo_exito_en"] is None
    for secreto in ("rechazado@example.test", "clave-smtp-secreta", "token="):
        assert secreto not in r.text


def test_un_fallo_inesperado_guarda_solo_su_tipo(fabrica, base_migrada):
    _encolar(fabrica, "a@example.test")
    t = TransporteMemoria(fallos=[RuntimeError("fallo con a@example.test y ?token=abc")])
    assert correo.procesar_lote(fabrica, t).reprogramados == 1
    [fila] = _filas(fabrica)
    assert fila.estado == "pendiente" and fila.ultimo_error == "Error temporal: RuntimeError"
    [(_, _, error, _)] = _proceso(base_migrada)
    assert error == "Error temporal: RuntimeError"
