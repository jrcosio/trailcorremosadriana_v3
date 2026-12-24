"""Ámbito corredor del Área Peñasagra: `/api/area/*` (contracts/area-cuenta.openapi.yaml).

Con el área apagada, todas las rutas responden 404 (dependencia `area_activa`, FR-047).
"""

import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.exc import TimeoutError as SinConexionLibre
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import SIN_SESION, ajustes, comprobar_csrf, ip_cliente, requiere_origen
from app.api.deps_area import (
    COOKIE_CSRF_CUENTA,
    VENTANA_CORTA,
    VENTANA_HORA,
    area_activa,
    borrar_cookies,
    clave_limite,
    contar_uso,
    cuenta_actual,
    exigir_modulo,
    frenar_si_bloqueado,
    poner_cookie_csrf,
    poner_cookies,
    requiere_cuenta,
    requiere_escritura_cuenta,
    requiere_escritura_verificada,
)
from app.core.config import Settings
from app.core.db import get_db
from app.core.seguridad import huella, huellas_iguales
from app.models import Cuenta
from app.pagos import obtener_pasarela
from app.pagos.pasarela import Pasarela
from app.schemas.area_cuenta import (
    AccesoEntrada,
    AceptarInvitacionEntrada,
    BajaEntrada,
    CambioCorreoEntrada,
    CambioPasswordEntrada,
    CorreoEntrada,
    PerfilEntrada,
    ReenvioEntrada,
    RegistroEntrada,
    RestablecerEntrada,
    TokenEntrada,
    cuenta_resumen,
    cuenta_yo,
)
from app.schemas.area_membresia import membresia_corredor
from app.schemas.area_renovacion import renovacion_corredor
from app.services import (
    auditoria,
    cuentas,
    designaciones,
    limites,
    membresia,
    mis_datos,
    modulos,
    pagos,
    pasaporte,
    pedidos,
    renovacion,
    sesiones_cuenta,
    vinculos,
)
from app.services.sesiones_cuenta import SesionCuentaValida

registro = logging.getLogger(__name__)

router = APIRouter(prefix="/api/area", tags=["area"], dependencies=[Depends(area_activa)])

# Límites sin variable propia (R23).
VERIFICAR_MAX = 30
ENVIOS_IP_MAX = 20
DESCARGAS_DATOS_MAX = 5  # por hora y cuenta (025, FR-029)
# Segundos entre intentos de encolar un enlace ya prometido, si la base no responde.
ESPERAS_ENLACE = (1, 5, 15)


def _invalido(db: Session, error: cuentas.DatoInvalido) -> HTTPException:
    db.rollback()
    return HTTPException(status_code=400, detail=str(error))


@router.post("/cuentas", status_code=201, dependencies=[Depends(requiere_origen)])
def crear_cuenta(datos: RegistroEntrada, request: Request, db: Session = Depends(get_db)) -> dict:
    """US1 (R4): la misma respuesta exista o no el correo; el límite cuenta todos los intentos.

    También cuenta como un envío a esa dirección: sin ello, desde muchas conexiones se podría llenar
    el buzón de otra persona (025, revisión de seguridad).
    """
    exigir_modulo(db, "registro")  # 025, FR-023
    s = ajustes(request)
    clave = clave_limite("registro", ip_cliente(request))
    frenar_si_bloqueado(db, clave, s.area_registro_max, VENTANA_HORA)
    limites.registrar_fallo(db, clave)
    db.commit()
    try:
        validados = cuentas.validar_registro(cuentas.Registro(**datos.model_dump()))
    except cuentas.DatoInvalido as error:
        raise _invalido(db, error) from None
    _frenar_envios(db, request, validados.correo, por_ip=False)
    db.commit()
    try:
        cuentas.registrar(db, s, validados)
        db.commit()
    except IntegrityError:
        # La limpieza ha borrado, entre leerla y escribirle, la cuenta sin confirmar que tenía este
        # correo (025, R11): ahora está libre y es un alta como cualquier otra.
        db.rollback()
        cuentas.registrar(db, s, validados)
        db.commit()
    return {"ok": True, "mensaje": cuentas.MENSAJE_REGISTRO}


@router.get("/sesion")
def estado_sesion(
    request: Request,
    response: Response,
    sesion: SesionCuentaValida | None = Depends(cuenta_actual),
    db: Session = Depends(get_db),
) -> dict:
    """Estado de la sesión de corredor; reemite la cookie CSRF si falta o no corresponde (R1)."""
    s = ajustes(request)
    # Feature 025 (R5): los destinos, cada pantalla y el enlace de las clasificaciones.
    comun = {
        "condiciones_pendientes": not s.condiciones_version,
        "modulos": modulos.estados(db),
    }
    if sesion is None:
        return {"autenticada": False, **comun}
    actual = request.cookies.get(COOKIE_CSRF_CUENTA) or ""
    if not actual or not huellas_iguales(huella(actual), sesion.csrf_hash):
        csrf = sesiones_cuenta.renovar_csrf(db, sesion.sesion_id)
        restante = max(1, int((sesion.expira_en - datetime.now(UTC)).total_seconds()))
        poner_cookie_csrf(response, csrf, restante, s)
    return {
        "autenticada": True,
        "cuenta": {"nombre": sesion.nombre, "verificada": sesion.verificada},
        **comun,
    }


@router.post("/correo/verificar", dependencies=[Depends(requiere_origen)])
def verificar_correo(datos: TokenEntrada, request: Request, db: Session = Depends(get_db)) -> dict:
    """US2 (R5): consume el enlace; un enlace usado, caducado o no válido no cambia nada."""
    clave = clave_limite("verificar", ip_cliente(request))
    frenar_si_bloqueado(db, clave, VERIFICAR_MAX, VENTANA_CORTA)
    try:
        resultado = cuentas.verificar_correo(db, datos.token)
    except cuentas.EnlaceNoValido as error:
        db.rollback()
        limites.registrar_fallo(db, clave)
        db.commit()
        raise HTTPException(status_code=400, detail=str(error)) from None
    except cuentas.CorreoOcupado as error:
        # FR-022: el enlace queda gastado y el correo de la cuenta no cambia.
        db.commit()
        raise HTTPException(status_code=409, detail=str(error)) from None
    db.commit()
    return {"resultado": resultado}


@router.post("/correo/reenviar", dependencies=[Depends(requiere_origen)])
def reenviar_verificacion(
    datos: ReenvioEntrada,
    request: Request,
    tareas: BackgroundTasks,
    sesion: SesionCuentaValida | None = Depends(cuenta_actual),
    db: Session = Depends(get_db),
) -> dict:
    """US2 (R6): con sesión, la cuenta de la sesión (y CSRF); sin ella, el correo del cuerpo.

    La respuesta es siempre la misma. Los límites cuentan cada petición, por correo y por IP.
    """
    s = ajustes(request)
    if sesion is not None:
        comprobar_csrf(request, sesion)
        propia = db.get(Cuenta, sesion.cuenta_id)
        correo_n = propia.correo if propia else ""
    else:
        try:
            correo_n = cuentas.validar_correo(datos.correo or "")
        except cuentas.DatoInvalido as error:
            raise _invalido(db, error) from None
    _frenar_envios(db, request, correo_n)
    db.commit()
    tareas.add_task(_enviar_enlace, _fabrica(request), s, correo_n, cuentas.reenviar_verificacion)
    return {"ok": True, "mensaje": cuentas.MENSAJE_REENVIO}


def _fabrica(request: Request) -> sessionmaker[Session]:
    return sessionmaker(bind=request.app.state.engine, expire_on_commit=False)


def _enviar_enlace(
    fabrica: sessionmaker[Session],
    s: Settings,
    correo_n: str,
    encolar: Callable[[Session, Settings, Cuenta | None], object],
) -> None:
    """Busca la cuenta y encola su enlace después de responder (025, revisión de seguridad).

    Hacerlo antes tardaba más si la cuenta existe, y eso también lo dice. Si la limpieza acaba de
    borrarla no se envía nada (025, research R11). Como ya se ha dicho que el correo va de camino,
    un corte de la base se espera; si no vuelve, queda en el registro sin decir de quién era.
    """
    for espera in (*ESPERAS_ENLACE, None):
        try:
            with fabrica() as db:
                encolar(db, s, cuentas.buscar_por_correo(db, correo_n))
                db.commit()
            return
        except IntegrityError:
            return
        except (OperationalError, SinConexionLibre) as error:
            if espera is None:
                registro.error(
                    "Un enlace pedido no se ha podido encolar (%s)", type(error).__name__
                )
                return
        time.sleep(espera)


def _frenar_envios(db: Session, request: Request, correo_n: str, *, por_ip: bool = True) -> None:
    """Límites de envío (R23): por dirección y por IP; cada petición cuenta en los dos.

    El registro ya tiene su propio límite por IP: solo cuenta en el de la dirección."""
    s = ajustes(request)
    claves = [(clave_limite("envios", correo_n), s.area_envios_max)]
    if por_ip:
        claves.append((clave_limite("envios-ip", ip_cliente(request)), ENVIOS_IP_MAX))
    for clave, maximo in claves:
        frenar_si_bloqueado(db, clave, maximo, VENTANA_HORA)
    for clave, _ in claves:
        limites.registrar_fallo(db, clave)


@router.post("/password/solicitar", dependencies=[Depends(requiere_origen)])
def solicitar_restablecimiento(
    datos: CorreoEntrada,
    request: Request,
    tareas: BackgroundTasks,
    db: Session = Depends(get_db),
) -> dict:
    """US4 (R8): la misma respuesta exista o no la cuenta; solo una activa recibe el enlace."""
    try:
        correo_n = cuentas.validar_correo(datos.correo)
    except cuentas.DatoInvalido as error:
        raise _invalido(db, error) from None
    _frenar_envios(db, request, correo_n)
    db.commit()
    tareas.add_task(
        _enviar_enlace,
        _fabrica(request),
        ajustes(request),
        correo_n,
        cuentas.solicitar_restablecimiento,
    )
    return {"ok": True, "mensaje": cuentas.MENSAJE_RECUPERAR}


@router.post("/password/restablecer", dependencies=[Depends(requiere_origen)])
def restablecer_password(
    datos: RestablecerEntrada, request: Request, db: Session = Depends(get_db)
) -> dict:
    """US4 (R8): contraseña nueva con el enlace; revoca todas las sesiones de la cuenta.

    Los enlaces no válidos cuentan en el límite de verificación por IP, como en
    `/correo/verificar`; una contraseña fuera de P20 no consume el enlace.
    """
    clave = clave_limite("verificar", ip_cliente(request))
    frenar_si_bloqueado(db, clave, VERIFICAR_MAX, VENTANA_CORTA)
    try:
        cuentas.restablecer_password(db, ajustes(request), datos.token, datos.password)
    except cuentas.EnlaceNoValido as error:
        db.rollback()
        limites.registrar_fallo(db, clave)
        db.commit()
        raise HTTPException(status_code=400, detail=str(error)) from None
    except cuentas.DatoInvalido as error:
        raise _invalido(db, error) from None
    db.commit()
    return {"ok": True}


@router.post("/sesion", dependencies=[Depends(requiere_origen)])
def entrar(
    datos: AccesoEntrada, request: Request, response: Response, db: Session = Depends(get_db)
) -> dict:
    """US3 (R7): un único 401 genérico, 403 para la cuenta suspendida y sesión de 30 días.

    A diferencia del panel, un acceso correcto no reinicia el contador de la IP: cualquiera puede
    crear una cuenta, y reiniciarlo permitiría alternar intentos con accesos a la propia.
    """
    s = ajustes(request)
    clave = clave_limite("acceso", ip_cliente(request))
    frenar_si_bloqueado(db, clave, s.area_acceso_max_intentos, VENTANA_CORTA)
    try:
        cuenta = cuentas.autenticar(db, datos.correo, datos.password)
    except cuentas.CuentaSuspendida as error:
        db.rollback()
        auditoria.registrar(
            db, "cuenta", error.cuenta_id, "cuenta.acceso_suspendida", "cuenta", error.cuenta_id
        )
        db.commit()
        raise HTTPException(status_code=403, detail=str(error)) from None
    if cuenta is None:
        limites.registrar_fallo(db, clave)
        db.commit()
        raise HTTPException(status_code=401, detail=cuentas.CREDENCIALES_INCORRECTAS)
    limites.limpiar_caducados(db, VENTANA_HORA)
    sesiones_cuenta.limpiar_antiguas(db)
    token, csrf, _ = sesiones_cuenta.crear(db, cuenta.id, s.area_sesion_dias)
    resumen = cuenta_resumen(cuenta)
    db.commit()
    poner_cookies(response, token, csrf, s.area_sesion_dias * 86400, s)
    return {"ok": True, "cuenta": resumen}


@router.post("/invitacion/aceptar", dependencies=[Depends(requiere_origen)])
def aceptar_invitacion(
    datos: AceptarInvitacionEntrada,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict:
    """Feature 014 · US10 (P22, R12): contraseña y condiciones con el enlace de invitación.

    Los enlaces no válidos cuentan en el límite de verificación por IP, como en
    `/password/restablecer`; una contraseña fuera de P20 o sin aceptar las condiciones no consume
    el enlace. Al activar la cuenta abre la sesión y responde como `POST /sesion` (FR-043).
    """
    s = ajustes(request)
    clave = clave_limite("verificar", ip_cliente(request))
    frenar_si_bloqueado(db, clave, VERIFICAR_MAX, VENTANA_CORTA)
    try:
        cuenta = cuentas.aceptar_invitacion(
            db, s, datos.token, datos.password, datos.acepta_condiciones
        )
    except cuentas.EnlaceNoValido as error:
        db.rollback()
        limites.registrar_fallo(db, clave)
        db.commit()
        raise HTTPException(status_code=400, detail=str(error)) from None
    except cuentas.DatoInvalido as error:
        raise _invalido(db, error) from None
    sesiones_cuenta.limpiar_antiguas(db)
    token, csrf, _ = sesiones_cuenta.crear(db, cuenta.id, s.area_sesion_dias)
    resumen = cuenta_resumen(cuenta)
    db.commit()
    poner_cookies(response, token, csrf, s.area_sesion_dias * 86400, s)
    return {"ok": True, "cuenta": resumen}


@router.post("/sesion/cerrar", dependencies=[Depends(requiere_origen)])
def cerrar_sesion(
    request: Request,
    response: Response,
    sesion: SesionCuentaValida | None = Depends(cuenta_actual),
    db: Session = Depends(get_db),
) -> dict:
    """Revoca solo la sesión de corredor; la del panel no se toca (FR-013)."""
    if sesion is not None:
        comprobar_csrf(request, sesion)
        sesiones_cuenta.revocar(db, sesion.sesion_id)
        db.commit()
    borrar_cookies(response, ajustes(request))
    return {"ok": True}


@router.get("/yo")
def yo(
    sesion: SesionCuentaValida = Depends(requiere_cuenta), db: Session = Depends(get_db)
) -> dict:
    """Mi cuenta: el contrato que amplían las features siguientes (R24)."""
    cuenta = db.get(Cuenta, sesion.cuenta_id)
    if cuenta is None:
        raise HTTPException(status_code=401, detail=SIN_SESION)
    return _yo(db, cuenta)


@router.get("/yo/datos", response_class=Response)
def mis_datos_propios(
    request: Request,
    sesion: SesionCuentaValida = Depends(requiere_cuenta),
    db: Session = Depends(get_db),
) -> Response:
    """Feature 025 · US7 (FR-028, FR-029): lo que se guarda de quien lo pide, en un archivo."""
    contar_uso(db, "datos", sesion.cuenta_id, DESCARGAS_DATOS_MAX)
    datos = mis_datos.reunir(db, sesion.cuenta_id, ajustes(request), membresia.ahora_utc())
    mis_datos.anotar(db, sesion.cuenta_id, "perfil")
    db.commit()
    return Response(
        content=mis_datos.en_texto(datos),
        media_type="application/json",
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": f'attachment; filename="{mis_datos.NOMBRE_ARCHIVO}"',
        },
    )


def _yo(db: Session, cuenta: Cuenta) -> dict:
    """`cuenta_yo` con la membresía calculada ahora (feature 014, US2), el pago abierto (015) y la
    renovación, si hay algo que mostrar (016). Feature 019 (R17): las solicitudes del Pasaporte que
    esperan una respuesta que puede dar. Feature 020 (FR-003): si puede organizar quedadas. Feature
    025 (FR-024): si tiene algún pedido."""
    e = membresia.estado(db, cuenta.id)
    r = renovacion.estado_renovacion(db, cuenta, e)
    acceso = pasaporte.acceso(db, cuenta.id, membresia.ahora_utc(), e)
    puede = acceso.solicitar and cuenta.verificada
    return cuenta_yo(
        cuenta,
        membresia_corredor(e, membresia.pago_de_cuota_abierto(db, cuenta.id)),
        renovacion_corredor(r) if r.estado != "ninguna" else None,
        {
            "abierto": acceso.abierto,
            "por_responder": vinculos.por_responder(db, cuenta.id) if puede else 0,
        },
        designaciones.vigente(db, cuenta.id),
        pedidos.tiene(db, cuenta.id),
    )


@router.patch("/yo/perfil")
def actualizar_perfil(
    datos: PerfilEntrada,
    sesion: SesionCuentaValida = Depends(requiere_escritura_verificada),
    db: Session = Depends(get_db),
) -> dict:
    """US5 (R9): cuenta verificada, Origin y CSRF; 409 si otra pestaña guardó antes."""
    try:
        cuenta = cuentas.actualizar_perfil(
            db, sesion.cuenta_id, cuentas.Perfil(**datos.model_dump())
        )
    except cuentas.DatoInvalido as error:
        raise _invalido(db, error) from None
    if cuenta is None:
        db.rollback()
        raise HTTPException(status_code=401, detail=SIN_SESION)
    db.commit()
    db.refresh(cuenta)
    return _yo(db, cuenta)


def _cuenta_de(db: Session, sesion: SesionCuentaValida) -> Cuenta:
    cuenta = db.scalar(select(Cuenta).where(Cuenta.id == sesion.cuenta_id).with_for_update())
    if cuenta is None:
        db.rollback()
        raise HTTPException(status_code=401, detail=SIN_SESION)
    return cuenta


def _fallo_password(db: Session, clave: str, error: cuentas.DatoInvalido) -> HTTPException:
    """Deshace la acción y, si la contraseña era incorrecta, lo cuenta en el límite (R23)."""
    db.rollback()
    if isinstance(error, cuentas.PasswordIncorrecta):
        limites.registrar_fallo(db, clave)
        db.commit()
    return HTTPException(status_code=400, detail=str(error))


@router.post("/yo/correo")
def solicitar_cambio_correo(
    datos: CambioCorreoEntrada,
    request: Request,
    sesion: SesionCuentaValida = Depends(requiere_escritura_cuenta),
    db: Session = Depends(get_db),
) -> dict:
    """US6 (R10): con la contraseña; no exige verificación. Igual esté libre u ocupada."""
    s = ajustes(request)
    clave = clave_limite("password", sesion.cuenta_id)
    frenar_si_bloqueado(db, clave, s.area_acceso_max_intentos, VENTANA_CORTA)
    cuenta = _cuenta_de(db, sesion)
    try:
        correo_n = cuentas.validar_correo(datos.correo_nuevo, "correo nuevo")
        # También es un envío a una dirección cualquiera (R23): cuenta en sus límites, libre u
        # ocupada. Si la petición falla, el rollback de `_fallo_password` deshace este registro.
        _frenar_envios(db, request, correo_n)
        cuentas.solicitar_cambio_correo(db, s, cuenta, correo_n, datos.password)
    except cuentas.DatoInvalido as error:
        raise _fallo_password(db, clave, error) from None
    db.commit()
    return {"ok": True, "mensaje": cuentas.MENSAJE_CAMBIO_CORREO}


@router.post("/yo/password")
def cambiar_password(
    datos: CambioPasswordEntrada,
    request: Request,
    sesion: SesionCuentaValida = Depends(requiere_escritura_verificada),
    db: Session = Depends(get_db),
) -> dict:
    """US6 (R11): cuenta verificada; revoca las demás sesiones y conserva esta."""
    s = ajustes(request)
    clave = clave_limite("password", sesion.cuenta_id)
    frenar_si_bloqueado(db, clave, s.area_acceso_max_intentos, VENTANA_CORTA)
    cuenta = _cuenta_de(db, sesion)
    try:
        cuentas.cambiar_password(db, s, cuenta, sesion.sesion_id, datos.actual, datos.nueva)
    except cuentas.DatoInvalido as error:
        raise _fallo_password(db, clave, error) from None
    db.commit()
    return {"ok": True}


@router.post("/yo/baja")
def dar_de_baja(
    datos: BajaEntrada,
    request: Request,
    response: Response,
    sesion: SesionCuentaValida = Depends(requiere_escritura_cuenta),
    pasarela: Pasarela | None = Depends(obtener_pasarela),
    db: Session = Depends(get_db),
) -> dict:
    """US9 (R12, decisión P21): baja inmediata con la contraseña, también sin verificar.

    Revoca todas las sesiones, así que borra también las cookies de esta. Los fallos de
    contraseña cuentan en el mismo límite que el cambio de correo y de contraseña.

    Feature 016 (FR-037): antes se cancelan en Stripe los cargos futuros. Si no se puede
    confirmar, la baja no se hace: nadie debe seguir pagando por una cuenta que ya no tiene.
    """
    s = ajustes(request)
    clave = clave_limite("password", sesion.cuenta_id)
    frenar_si_bloqueado(db, clave, s.area_acceso_max_intentos, VENTANA_CORTA)
    cuenta = _cuenta_de(db, sesion)
    try:
        cuentas.comprobar_baja(cuenta, datos.password, datos.motivo)
        renovacion.cancelar_por_baja(db, cuenta.id, pasarela, s)
        cuentas.dar_de_baja(db, cuenta, datos.password, datos.motivo)
    except renovacion.RenovacionNoCambiada:
        db.rollback()
        raise HTTPException(status_code=503, detail=renovacion.BAJA_CON_CARGOS) from None
    except cuentas.DatoInvalido as error:
        raise _fallo_password(db, clave, error) from None
    db.commit()
    # Feature 015 · US6 (FR-037, research R11): después del commit, intenta anular el pago de
    # cuota abierto. Ningún fallo deshace ni impide la baja: se registra y la respuesta es la misma.
    try:
        pagos.anular_por_baja(db, sesion.cuenta_id, pasarela, s)
    except Exception:
        db.rollback()
        registro.exception("No se pudo anular el pago abierto tras la baja de una cuenta")
    borrar_cookies(response, s)
    return {"ok": True}
