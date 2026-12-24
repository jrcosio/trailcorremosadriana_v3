"""Órdenes de operador: cuentas del panel, importaciones, archivos, cola de correo y pagos.

Uso: python -m app.cli <subcomando> …   (ver specs/002-administrador/contracts/cli-operador.md)
La contraseña se pide de forma oculta (dos veces) o se lee de stdin con --password-stdin;
nunca se acepta como argumento ni se imprime.
"""

import argparse
import getpass
import signal
import sys
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, TextIO

from sqlalchemy import Engine, func, select
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.db import crear_engine
from app.core.seguridad import CredencialInvalida
from app.correo.transporte import Transporte, crear_transporte
from app.models import Auditoria, Correo, Cuenta
from app.pagos import pasarela_de
from app.pagos.pasarela import PasarelaNoDisponible
from app.services import (
    administradores,
    archivos,
    archivos_privados,
    avisos,
    clasificaciones,
    comprobacion_stripe,
    conciliacion,
    correo,
    cuentas,
    estado_area,
    importacion,
    limpieza,
    lotes,
    mis_datos,
    pagos,
    restauracion,
    situacion,
)
from app.services.administradores import AdminNoEncontrado, AdminYaExiste
from app.services.csv_clasificaciones import (
    CsvNoValido,
    adivinar_mapeo,
    decodificar,
    leer_csv,
    mapear,
)
from app.services.cuentas import DatoInvalido
from app.storage import Almacenamiento, crear_almacenamiento

OK, ERROR, INVALIDO = 0, 1, 2

# Lo que `tras-restaurar` ya repite solo, y lo que no cambia nada: no hace falta repasarlo.
REPETIDAS = {
    "cuenta.suspendida",
    "socio.suspendido",
    "organizador.revocado",
    "carnet.regenerado",
    "socios.exportados",
    "pagos.exportados",
    "campana.exportada",
}

# Qué limpia cada orden y cómo lo llama. Los públicos y los privados no se mezclan (020, FR-046).
LIMPIEZAS = {
    "limpiar-archivos": (archivos, "sin referencias"),
    "limpiar-privados": (archivos_privados, "privados sin usar"),
}


def _horas(valor: str) -> int:
    horas = int(valor)
    if horas < 1:
        raise argparse.ArgumentTypeError("la antigüedad mínima es 1 hora")
    return horas


def _horas_revision(valor: str) -> float:
    horas = float(valor)
    if not 0 <= horas <= 720:
        raise argparse.ArgumentTypeError("la antigüedad va de 0 a 720 horas")
    return horas


def _segundos(valor: str) -> float:
    segundos = float(valor)
    if not 1 <= segundos <= 3600:
        raise argparse.ArgumentTypeError("el intervalo va de 1 a 3600 segundos")
    return segundos


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m app.cli", description="Administración de cuentas del panel"
    )
    sub = p.add_subparsers(dest="orden", required=True)
    for nombre, ayuda in (
        ("crear-admin", "Crea una cuenta de administración (no modifica una existente)"),
        ("restablecer-password", "Cambia la contraseña y revoca las sesiones abiertas"),
    ):
        s = sub.add_parser(nombre, help=ayuda)
        s.add_argument("usuario")
        s.add_argument(
            "--password-stdin", action="store_true", help="Lee la contraseña de la entrada estándar"
        )
    for nombre, ayuda in (
        ("desactivar", "Desactiva la cuenta y revoca sus sesiones"),
        ("activar", "Reactiva la cuenta"),
        ("revocar-sesiones", "Revoca todas las sesiones abiertas de la cuenta"),
    ):
        sub.add_parser(nombre, help=ayuda).add_argument("usuario")
    sub.add_parser("listar-admins", help="Lista las cuentas (sin datos sensibles)")
    clas = sub.add_parser(
        "importar-clasificacion", help="Importa un CSV (por stdin) como clasificación"
    )
    clas.add_argument(
        "--carrera", required=True, help="Identificador de la prueba (p. ej. trail-27k)"
    )
    clas.add_argument("--edicion", required=True, help="Año de la edición (p. ej. 2026)")
    clas.add_argument("--titulo", required=True)
    clas.add_argument("--archivo", default="clasificacion.csv", help="Nombre del archivo de origen")
    clas.add_argument("--publicar", action="store_true")
    clas.add_argument(
        "--sustituir", action="store_true", help="Sustituye una clasificación existente"
    )
    for orden, ayuda in (
        (
            "limpiar-archivos",
            "Lista los archivos subidos sin referencias (y los borra con --borrar)",
        ),
        (
            "limpiar-privados",
            "Lista los tracks subidos que no se llegaron a guardar (y los borra con --borrar)",
        ),
    ):
        lim = sub.add_parser(orden, help=ayuda)
        lim.add_argument(
            "--horas",
            type=_horas,
            default=24,
            help="Antigüedad mínima en horas (por defecto 24; mínimo 1)",
        )
        lim.add_argument(
            "--borrar",
            action="store_true",
            help="Elimina los archivos listados (pide confirmación)",
        )
    imp = sub.add_parser(
        "importar-inicial", help="Importa los datos aprobados en las partes vacías"
    )
    imp.add_argument(
        "--reemplazar",
        action="store_true",
        help="Borra y vuelve a importar (pide confirmación escrita)",
    )
    # Área Peñasagra (feature 013, research R13): el servicio `worker` ejecuta la orden continua.
    pc = sub.add_parser("procesar-correos", help="Envía los correos pendientes de la cola")
    pc.add_argument(
        "--continuo",
        action="store_true",
        help="Sigue atendiendo la cola hasta recibir SIGTERM o SIGINT",
    )
    pc.add_argument(
        "--intervalo",
        type=_segundos,
        default=5.0,
        help="Segundos entre vueltas con la cola vacía (por defecto 5)",
    )
    # US10 (FR-044): comprueba el transporte de punta a punta, por la misma cola que el resto.
    cp = sub.add_parser("correo-prueba", help="Encola un correo de prueba para un destinatario")
    cp.add_argument("destinatario", help="Dirección que recibirá el correo de prueba")
    cp.add_argument(
        "--ya",
        action="store_true",
        help="Procesa la cola al momento, sin esperar al servicio worker",
    )
    # Feature 015 · US6 (FR-036, research R12): en la 015 la lanza el operador a mano; la 017 la
    # incluirá en la tarea programada.
    rp = sub.add_parser(
        "revisar-pagos",
        help="Revisa en Stripe los pagos pendientes antiguos y completa los recibos que falten",
    )
    rp.add_argument(
        "--horas",
        type=_horas_revision,
        default=24,
        help="Antigüedad mínima de los pagos pendientes, en horas (por defecto 24)",
    )
    cp = sub.add_parser(
        "conciliar-pagos",
        help="Aplica lo que falte de Stripe: pagos, renovaciones, cancelaciones y reembolsos",
    )
    cp.add_argument(
        "--horas",
        type=_horas_revision,
        default=24,
        help="Antigüedad mínima de lo que está sin terminar, en horas (por defecto 24)",
    )
    # Feature 017 (research R12): la lanza cada hora la tarea del servidor.
    sub.add_parser("procesar-avisos", help="Pone en la cola los avisos de la cuota que tocan ahora")
    lpd = sub.add_parser(
        "limpiar-datos",
        help="Borra los datos que han cumplido su plazo (la lanza cada día la tarea del servidor)",
    )
    lpd.add_argument("--simular", action="store_true", help="Dice cuánto borraría, sin borrar nada")
    exp = sub.add_parser(
        "exportar-datos",
        help="Escribe en la salida lo que se guarda de una persona, para atender su petición",
    )
    de_quien = exp.add_mutually_exclusive_group(required=True)
    de_quien.add_argument("--cuenta", type=int, metavar="N", help="El número interno de la cuenta")
    de_quien.add_argument("--correo", metavar="X", help="El correo de la cuenta")
    tr = sub.add_parser(
        "tras-restaurar",
        help="Prepara una copia recién restaurada antes de usarla (la lanza restore.sh)",
    )
    tr.add_argument(
        "--sustituida",
        metavar="BASE",
        help="La base que la copia va a sustituir, en el mismo servidor: se repiten las bajas, los "
        "permisos retirados y los accesos cortados después de la copia",
    )
    sub.add_parser(
        "estado-area",
        help="Dice cómo está el Área Peñasagra y qué necesita atención, sin datos personales",
    )
    sub.add_parser(
        "comprobar-stripe",
        help="Comprueba las claves, los avisos y los precios de Stripe; no cobra ni cambia nada",
    )
    return p


def _revisar_pagos(engine: Engine, horas: float, decir: Callable[[str], None]) -> int:
    """Resumen sin datos personales; código distinto de 0 si Stripe falló en algún pago."""
    ajustes = get_settings()
    try:
        pasarela = pasarela_de(ajustes)
    except PasarelaNoDisponible:
        decir(pagos.PAGOS_NO_CONFIGURADOS)
        return ERROR
    fabrica = sessionmaker(bind=engine, expire_on_commit=False)
    r = pagos.revisar_pendientes(fabrica, pasarela, ajustes, horas)
    decir(
        f"Pagos revisados: {r.revisados}. Confirmados: {r.confirmados}. "
        f"Caducados: {r.caducados}. Fallidos: {r.fallidos}. Sin cambios: {r.sin_cambios}. "
        f"Recibos completados: {r.recibos}. Errores de Stripe: {r.errores}."
    )
    return ERROR if r.errores else OK


def _conciliar_pagos(engine: Engine, horas: float, decir: Callable[[str], None]) -> int:
    """Feature 016 (FR-049, FR-050): sin datos personales; código distinto de 0 si algo falló."""
    ajustes = get_settings()
    try:
        pasarela = pasarela_de(ajustes)
    except PasarelaNoDisponible:
        decir(pagos.PAGOS_NO_CONFIGURADOS)
        return ERROR
    fabrica = sessionmaker(bind=engine, expire_on_commit=False)
    with lotes.turno(engine, lotes.CONCILIACION) as libre:
        if not libre:
            decir(lotes.OCUPADO)
            return OK
        r = conciliacion.conciliar(fabrica, pasarela, ajustes, horas)
    decir(
        f"Pagos revisados: {r.revisados}. Confirmados: {r.confirmados}. "
        f"Caducados: {r.caducados}. Fallidos: {r.fallidos}. Recibos completados: {r.recibos}."
    )
    decir(
        f"Renovaciones revisadas: {r.renovaciones}. Activaciones sin terminar: {r.activaciones}. "
        f"Cancelaciones completadas: {r.cancelaciones}."
    )
    decir(
        f"Cobros con reembolsos o disputas revisados: {r.cobros}. "
        f"Con cambios: {r.cobros_cambiados}. Errores: {r.errores}."
    )
    return ERROR if r.errores else OK


def _procesar_avisos(
    engine: Engine, decir: Callable[[str], None], ahora: datetime | None = None
) -> int:
    """Feature 017 (FR-017, FR-021): sin nombres ni direcciones en la salida (FR-042)."""
    ajustes = get_settings()
    if not ajustes.area_encendida:
        decir("El área está apagada: no hay nada que hacer.")
        return OK
    ahora = ahora or datetime.now(UTC)
    fabrica = sessionmaker(bind=engine, expire_on_commit=False)
    try:
        with lotes.turno(engine, lotes.AVISOS) as libre:
            if not libre:
                decir(lotes.OCUPADO)
                return OK
            r = avisos.procesar(fabrica, ajustes, ahora)
            detalle = {
                "revisados": r.revisados,
                "creados": r.creados,
                "omitidos": r.omitidos,
                "errores": r.errores,
            }
            error = lotes.sin_completar(r.errores)
            with fabrica() as db:
                lotes.registrar(
                    db,
                    lotes.AVISOS,
                    ahora,
                    detalle,
                    f"{error} ({r.ultimo_error})" if error else None,
                )
    except OperationalError:
        decir("La base de datos no está disponible.")
        return ERROR
    decir(
        f"Avisos: {r.revisados} revisados, {r.creados} creados, {r.omitidos} omitidos, "
        f"{r.errores} con error."
    )
    return ERROR if r.errores else OK


def _limpiar_datos(
    engine: Engine,
    simular: bool,
    decir: Callable[[str], None],
    almacenamiento: Almacenamiento | None = None,
    ahora: datetime | None = None,
) -> int:
    """Feature 025 (FR-034 a FR-036): cuánto ha borrado de cada cosa, sin datos de nadie."""
    ajustes = get_settings()
    ahora = ahora or datetime.now(UTC)
    fabrica = sessionmaker(bind=engine, expire_on_commit=False)
    try:
        with lotes.turno(engine, lotes.LIMPIEZA) as libre:
            if not libre:
                decir(lotes.OCUPADO)
                return OK
            r = limpieza.limpiar(
                fabrica, ajustes, almacenamiento or crear_almacenamiento(ajustes), ahora, simular
            )
            sin_hacer = ", ".join(limpieza.TITULOS[n] for n in r.fallos)
            if not simular:
                error = f"Sin terminar: {sin_hacer}" if r.fallos else None
                with fabrica() as db:
                    lotes.registrar(db, lotes.LIMPIEZA, ahora, r.borrado, error)
    except OperationalError:
        decir("La base de datos no está disponible.")
        return ERROR
    decir(f"{'Se borrarían' if simular else 'Borrado'}: {limpieza.en_una_linea(r)}.")
    if r.fallos:
        decir(f"Sin terminar: {sin_hacer}. Se volverá a intentar en la próxima limpieza.")
    return ERROR if r.fallos else OK


def _exportar_datos(
    engine: Engine, cuenta_id: int | None, direccion: str | None, salida: TextIO, errores: TextIO
) -> int:
    """Feature 025 (FR-030): lo mismo que la persona descarga desde su perfil, si no puede entrar.

    El archivo sale por la salida estándar y lo demás por la de errores: con `>` queda limpio.
    """
    with Session(engine) as db:
        if direccion is not None:
            cuenta = cuentas.buscar_por_correo(db, cuentas.normalizar_correo(direccion))
        else:
            cuenta = db.get(Cuenta, cuenta_id)
        if cuenta is None:
            print(cuentas.CUENTA_NO_EXISTE, file=errores)
            return ERROR
        datos = mis_datos.reunir(db, cuenta.id, get_settings(), datetime.now(UTC))
        mis_datos.anotar(db, cuenta.id, "operador")
        db.commit()
        numero = cuenta.id
    salida.write(mis_datos.en_texto(datos))
    print(
        f"Datos de la cuenta {numero}. Entrégaselos solo a esa persona y borra el archivo después.",
        file=errores,
    )
    return OK


def _estado_area(
    engine: Engine, decir: Callable[[str], None], ahora: datetime | None = None
) -> int:
    """Feature 025 (FR-041, R16): lo que miraría en el panel quien opera el servidor."""
    ajustes = get_settings()
    if not ajustes.area_encendida:
        decir("El Área Peñasagra está apagada (AREA_ACTIVA=no): no hay nada que comprobar.")
        return OK
    with Session(engine) as db:
        return _decir_estado(estado_area.mirar(db, ajustes, ahora or datetime.now(UTC)), decir)


def _comprobar_stripe(engine: Engine, decir: Callable[[str], None]) -> int:
    """Feature 025 (FR-045, R16): si Stripe está listo para cobrar. Solo lee."""
    ajustes = get_settings()
    if not ajustes.pagos_configurados:
        decir("Los pagos no están configurados: faltan STRIPE_SECRET_KEY o STRIPE_WEBHOOK_SECRET.")
        return OK
    with Session(engine) as db:
        return _decir_estado(comprobacion_stripe.mirar(db, ajustes, pasarela_de(ajustes)), decir)


def _decir_estado(e: estado_area.Estado, decir: Callable[[str], None]) -> int:
    for linea in e.lineas:
        decir(linea)
    if not e.atencion:
        decir("Nada necesita atención.")
        return OK
    decir("Necesita atención:")
    for linea in e.atencion:
        decir(f"- {linea}")
    return ERROR


def _lo_que_se_sustituye(engine: Engine, base: str) -> situacion.Situacion:
    with engine.connect() as copia:
        ultima = copia.scalar(select(func.max(Auditoria.id))) or 0
    otra = crear_engine(engine.url.set(database=base).render_as_string(hide_password=False))
    try:
        with otra.connect() as conexion:
            return situacion.leer(conexion, ultima)
    finally:
        otra.dispose()


def _tras_restaurar(
    engine: Engine,
    sustituida: str | None,
    decir: Callable[[str], None],
    ahora: datetime | None = None,
) -> int:
    """Feature 025 (FR-040, R14): deja la copia lista para usarla y dice cuánto ha cambiado."""
    ajustes = get_settings()
    antes = situacion.Situacion()
    if sustituida:
        try:
            antes = _lo_que_se_sustituye(engine, sustituida)
        except SQLAlchemyError as error:
            decir(
                f"No se ha podido leer la base que se sustituye ({type(error).__name__}): no se "
                "sabría quién se dio de baja ni a quién se le cortó el acceso después de la copia."
            )
            decir("Si está dañada, repite la orden con --sin-repetir-bajas y repásalo a mano.")
            return ERROR
    try:
        pasarela = pasarela_de(ajustes)
    except PasarelaNoDisponible:
        pasarela = None
    fabrica = sessionmaker(bind=engine, expire_on_commit=False)
    try:
        r = restauracion.preparar(fabrica, ajustes, pasarela, antes, ahora or datetime.now(UTC))
    except OperationalError:
        decir("La base de datos no está disponible.")
        return ERROR
    decir(
        f"Correos cancelados: {r.correos}. Envíos detenidos: {r.detenidos}. "
        f"Envíos devueltos a borrador: {r.devueltos}."
    )
    decir(
        f"Bajas repetidas: {r.bajas}. Permisos retirados otra vez: {r.permisos}. "
        f"Accesos cortados otra vez: {r.accesos}. Contraseñas al día: {r.claves}. "
        f"Sesiones cerradas: {r.sesiones}."
    )
    if r.errores_stripe:
        decir(
            f"ATENCIÓN: Stripe ha fallado en {r.errores_stripe} de las consultas. Ejecuta "
            "conciliar-pagos cuando responda: puede repetirse algún correo de confirmación."
        )
    if r.errores_avisos:
        decir(f"ATENCIÓN: {r.errores_avisos} avisos sin revisar: alguno podría repetirse.")
    if r.sin_repetir:
        cuales = ", ".join(f"{n} ({error})" for n, error in r.sin_repetir.items())
        decir(f"No se ha podido repetir la baja o el acceso cortado de las cuentas {cuales}.")
        decir("La copia no se puede usar así: volverían los datos o el acceso de quien ya no está.")
        return ERROR
    pendientes = [h for h in antes.hechas if h[0] not in REPETIDAS]
    if pendientes:
        decir("La administración hizo esto después de la copia y ya no consta. Repásalo:")
        for accion in dict.fromkeys(a for a, _ in pendientes):
            numeros = dict.fromkeys(n for a, n in pendientes if a == accion)
            decir(f"  {accion}: {', '.join(numeros)}")
    return OK


def _procesar_correos(
    engine: Engine,
    continuo: bool,
    intervalo: float,
    decir: Callable[[str], None],
    transporte: Transporte | None = None,
    parar: threading.Event | None = None,
) -> int:
    """Atiende la cola. Nunca escribe direcciones ni enlaces en la salida (FR-051)."""
    transporte = transporte or crear_transporte(get_settings())
    fabrica = sessionmaker(bind=engine, expire_on_commit=False)
    parar = parar or threading.Event()
    previos: dict[int, Any] = {}
    if continuo and threading.current_thread() is threading.main_thread():
        # Cierre ordenado: termina el lote en curso y sale (`docker compose stop`). Al salir se
        # devuelven los manejadores que había, para no dejar el proceso sin Ctrl+C.
        for senal in (signal.SIGTERM, signal.SIGINT):
            previos[senal] = signal.signal(senal, lambda *_: parar.set())
    try:
        return _atender(fabrica, transporte, continuo, intervalo, decir, parar)
    finally:
        for senal, manejador in previos.items():
            signal.signal(senal, manejador)


def _atender(
    fabrica: sessionmaker[Session],
    transporte: Transporte,
    continuo: bool,
    intervalo: float,
    decir: Callable[[str], None],
    parar: threading.Event,
) -> int:
    if not transporte.activo:
        decir(correo.TRANSPORTE_DESACTIVADO)
    elif continuo:
        decir("Atendiendo la cola de correo.")
    total = correo.ResultadoLote()
    sin_base = False
    while not parar.is_set():
        try:
            lote = correo.procesar_lote(fabrica, transporte, parar=parar.is_set)
            sin_base = False
        except OperationalError:
            if not continuo:
                decir("La base de datos no está disponible.")
                return ERROR
            if not sin_base:
                decir("La base de datos no está disponible; se reintentará.")
            sin_base = True
            lote = correo.ResultadoLote()
        for campo in ("enviados", "reprogramados", "fallidos", "omitidos", "aplazados"):
            setattr(total, campo, getattr(total, campo) + getattr(lote, campo))
        if continuo and lote.total:
            decir(f"Lote: {_recuento(lote)}.")
        if lote.quedan:
            continue  # quedan más correos disponibles: sin esperar
        if not continuo:
            break
        parar.wait(intervalo)
    if not continuo:
        decir(f"Correos: {_recuento(total)}.")
    else:
        decir("Servicio de correo detenido.")
    return OK


def _recuento(lote: correo.ResultadoLote) -> str:
    texto = (
        f"{lote.enviados} enviados, {lote.reprogramados} reprogramados, {lote.fallidos} fallidos"
    )
    # Feature 017: avisos que ya no procedían o que esperan al horario de envío.
    if lote.omitidos or lote.aplazados:
        texto += f", {lote.omitidos} omitidos, {lote.aplazados} aplazados"
    return texto


def _correo_prueba(
    engine: Engine,
    destinatario: str,
    ya: bool,
    decir: Callable[[str], None],
    transporte: Transporte | None = None,
) -> int:
    """Encola la plantilla `prueba` (FR-044). Con `--ya` procesa la cola y dice cómo acabó.

    La salida no repite la dirección ni ningún enlace, como `procesar-correos` (FR-051).
    """
    try:
        direccion = cuentas.validar_correo(destinatario, "destinatario")
    except DatoInvalido as e:
        decir(str(e))
        return INVALIDO
    datos = {
        "fecha": datetime.now(UTC).isoformat(timespec="seconds"),
        "area": cuentas.enlace(get_settings(), ""),
    }
    with Session(engine) as db:
        correo_id = correo.encolar(db, direccion, "prueba", datos)
        db.commit()
    if not ya:
        decir("Correo de prueba en la cola: el servicio worker lo enviará en unos segundos.")
        return OK
    codigo = _procesar_correos(engine, False, 0.0, decir, transporte)
    if codigo != OK:
        return codigo
    with Session(engine) as db:
        fila = db.get(Correo, correo_id)
    if fila is None:  # pragma: no cover - nadie borra la cola entre las dos lecturas
        return ERROR
    if fila.estado == "enviado":
        decir("Correo de prueba enviado.")
        return OK
    if fila.estado == "enviando":
        decir("El servicio worker lo está enviando.")
        return OK
    if fila.estado == "fallido":
        decir(f"No se ha podido enviar: {fila.ultimo_error}.")
        return ERROR
    if fila.ultimo_error:
        decir(f"No se ha podido enviar; se reintentará: {fila.ultimo_error}.")
    else:
        decir("Sigue en la cola: el transporte de correo está desactivado.")
    return ERROR


class _NoCoinciden(Exception):
    pass


def _leer_password(desde_stdin: bool, entrada: TextIO) -> str:
    if desde_stdin:
        return entrada.readline().rstrip("\r\n")
    primera = getpass.getpass("Contraseña: ")
    segunda = getpass.getpass("Repite la contraseña: ")
    if primera != segunda:
        raise _NoCoinciden
    return primera


def main(
    argv: list[str] | None = None,
    database_url: str | None = None,
    entrada: TextIO | None = None,
    salida: TextIO | None = None,
    almacenamiento: Almacenamiento | None = None,
    transporte: Transporte | None = None,
    errores: TextIO | None = None,
) -> int:
    args = _parser().parse_args(argv)
    entrada = entrada or sys.stdin
    salida = salida or sys.stdout
    errores = errores or sys.stderr

    def decir(texto: str) -> None:
        print(texto, file=salida)

    engine = crear_engine(database_url or get_settings().database_url)
    try:
        if args.orden == "procesar-correos":
            return _procesar_correos(engine, args.continuo, args.intervalo, decir, transporte)
        if args.orden == "correo-prueba":
            return _correo_prueba(engine, args.destinatario, args.ya, decir, transporte)
        if args.orden == "revisar-pagos":
            return _revisar_pagos(engine, args.horas, decir)
        if args.orden == "conciliar-pagos":
            return _conciliar_pagos(engine, args.horas, decir)
        if args.orden == "procesar-avisos":
            return _procesar_avisos(engine, decir)
        if args.orden == "limpiar-datos":
            return _limpiar_datos(engine, args.simular, decir, almacenamiento)
        if args.orden == "exportar-datos":
            return _exportar_datos(engine, args.cuenta, args.correo, salida, errores)
        if args.orden == "tras-restaurar":
            return _tras_restaurar(engine, args.sustituida, decir)
        if args.orden == "estado-area":
            return _estado_area(engine, decir)
        if args.orden == "comprobar-stripe":
            return _comprobar_stripe(engine, decir)
        with Session(engine) as db:
            if args.orden == "crear-admin":
                password = _leer_password(args.password_stdin, entrada)
                admin = administradores.crear(db, args.usuario, password)
                decir(f"Administrador «{admin.usuario}» creado.")
            elif args.orden == "restablecer-password":
                password = _leer_password(args.password_stdin, entrada)
                n = administradores.restablecer_password(db, args.usuario, password)
                decir(f"Contraseña restablecida. {n} sesiones revocadas.")
            elif args.orden == "desactivar":
                n = administradores.desactivar(db, args.usuario)
                decir(f"Cuenta desactivada. {n} sesiones revocadas.")
            elif args.orden == "activar":
                administradores.activar(db, args.usuario)
                decir("Cuenta activada.")
            elif args.orden == "revocar-sesiones":
                n = administradores.revocar_sesiones(db, args.usuario)
                decir(f"{n} sesiones revocadas.")
            elif args.orden == "importar-inicial":
                if args.reemplazar:
                    decir(
                        "Esto borrará el evento y las pruebas. Escribe REEMPLAZAR para continuar:"
                    )
                    if entrada.readline().strip() != "REEMPLAZAR":
                        decir("Cancelado. No se ha modificado nada.")
                        return ERROR
                acciones = importacion.importar(db, reemplazar=args.reemplazar)
                decir(
                    "\n".join(acciones)
                    if acciones
                    else "Sin cambios: los datos ya estaban importados."
                )
            elif args.orden == "importar-clasificacion":
                datos = (
                    entrada.buffer.read() if hasattr(entrada, "buffer") else entrada.read().encode()
                )
                tabla = leer_csv(decodificar(datos))
                filas = mapear(tabla, adivinar_mapeo(tabla.cabeceras))
                accion, n = clasificaciones.importar_directo(
                    db,
                    args.carrera,
                    args.edicion,
                    args.titulo,
                    args.archivo,
                    filas,
                    args.publicar,
                    args.sustituir,
                )
                decir(f"Clasificación {accion}: {n} participantes.")
            elif args.orden in LIMPIEZAS:
                servicio, cuales = LIMPIEZAS[args.orden]
                lista = servicio.huerfanos(db, args.horas)
                if not lista:
                    decir(f"No hay archivos {cuales} con más de {args.horas} horas.")
                    return OK
                for a in lista:
                    decir(f"{a.clave}\t{a.tamano} bytes\t{a.creado_en:%Y-%m-%d %H:%M}")
                total = sum(a.tamano for a in lista)
                plural = "archivo" if len(lista) == 1 else "archivos"
                decir(f"{len(lista)} {plural} {cuales} ({total} bytes).")
                if args.borrar:
                    decir(f"Esto eliminará {len(lista)} {plural}. Escribe BORRAR para continuar:")
                    if entrada.readline().strip() != "BORRAR":
                        decir("Cancelado. No se ha borrado nada.")
                        return ERROR
                    almacen = almacenamiento or crear_almacenamiento(get_settings())
                    n = servicio.borrar_huerfanos(db, almacen, lista)
                    decir(f"{n} {'archivo eliminado' if n == 1 else 'archivos eliminados'}.")
            elif args.orden == "listar-admins":
                cuentas = administradores.listar(db)
                if not cuentas:
                    decir("No hay administradores.")
                for a in cuentas:
                    acceso = (
                        a.ultimo_acceso_en.isoformat(timespec="minutes")
                        if a.ultimo_acceso_en
                        else "nunca"
                    )
                    decir(
                        f"{a.usuario}\t{'activo' if a.activo else 'inactivo'}\t"
                        f"último acceso: {acceso}"
                    )
        return OK
    except (CsvNoValido, clasificaciones.ClasificacionRechazada) as e:
        decir(str(e))
        return INVALIDO
    except _NoCoinciden:
        decir("Las contraseñas no coinciden.")
        return INVALIDO
    except CredencialInvalida as e:
        decir(str(e))
        return INVALIDO
    except AdminYaExiste as e:
        decir(
            f"El administrador «{e}» ya existe. "
            "Usa `restablecer-password` para cambiar su contraseña."
        )
        return ERROR
    except AdminNoEncontrado as e:
        decir(f"No existe el administrador «{e}».")
        return ERROR
    finally:
        engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
