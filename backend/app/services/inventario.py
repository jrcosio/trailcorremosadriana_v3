"""Qué se guarda de cada persona, por qué, cuánto tiempo y qué pasa con la baja (feature 025, R7).

Hay una entrada por tabla: una prueba falla si falta alguna (FR-033). Para la asociación lo explica
`docs/socios/DATOS_PERSONALES.md`. Los plazos los usa la limpieza diaria (`limpieza.py`, decisiones
P47 y P48): cambiar uno es cambiarlo aquí y en ese documento.
"""

from dataclasses import dataclass
from datetime import timedelta

# Sesiones, enlaces de un solo uso y cuentas que nunca confirmaron su correo.
RASTRO = timedelta(days=30)
# Dirección de los correos y avisos de Stripe, en meses naturales.
REGISTRO_MESES = 13

SIEMPRE = "Mientras exista la cuenta."
ECONOMICO = "Sin plazo automático: es el registro económico de la asociación."
CONTENIDO = "Hasta que la administración lo borre."
NADA = "No cambia: no dice de quién es."


@dataclass(frozen=True)
class Datos:
    """Una tabla con datos de personas."""

    guarda: str
    para: str
    plazo: str
    baja: str
    # Sección del archivo de datos propios en la que sale (R8)…
    archivo: str | None = None
    # …o por qué no sale.
    fuera: str | None = None


CON_DATOS: dict[str, Datos] = {
    # ── La cuenta ────────────────────────────────────────────────────────────────────────────
    "cuentas": Datos(
        "Correo, nombre, apellidos, teléfono, tallas, preferencias, condiciones aceptadas y la "
        "huella de la contraseña.",
        "Entrar en el área y saber quién es cada persona.",
        "Mientras exista la cuenta. Sin confirmar el correo ni usarla, 30 días.",
        "Queda la fila sin nombre, correo, teléfono, tallas ni motivos.",
        archivo="cuenta",
    ),
    "sesiones_cuenta": Datos(
        "Cuándo se entró y hasta cuándo vale cada sesión.",
        "No pedir la contraseña en cada página.",
        "30 días desde que caduca o se cierra.",
        "Se cierran todas; se borran en 30 días.",
        archivo="sesiones",
    ),
    "tokens_cuenta": Datos(
        "La huella de los enlaces de un solo uso y, si se cambia de correo, la dirección nueva.",
        "Confirmar el correo, recuperar la contraseña y aceptar una invitación.",
        "30 días desde que caduca o se usa.",
        "Se borran.",
        fuera="Son claves de acceso de un solo uso. La dirección nueva sin confirmar sí sale.",
    ),
    "limites_login": Datos(
        "Una huella del origen de la conexión, de la dirección escrita o de la cuenta, y cuántos "
        "intentos lleva.",
        "Frenar a quien prueba contraseñas o pide correos sin parar.",
        "Una hora, o lo que dure el bloqueo del panel; se borran cada día.",
        "Se borran solos en ese plazo.",
        fuera="Es un contador técnico que se borra solo.",
    ),
    # ── Membresía y dinero ───────────────────────────────────────────────────────────────────
    "socios": Datos(
        "Número de socio, plan, si se renueva y, si se suspendió, por qué.",
        "Llevar el registro de socios.",
        ECONOMICO,
        "Quedan el número y el plan, sin motivos.",
        archivo="membresia",
    ),
    "carnets": Datos(
        "Cuándo se emitió y se anuló cada carnet, y la huella de su código.",
        "Enseñar el carnet y comprobarlo.",
        SIEMPRE,
        "Se anula el que esté en vigor.",
        archivo="membresia",
    ),
    "anualidades": Datos(
        "Fechas, importe, medio de pago y, en las altas manuales, su motivo.",
        "Saber quién está al corriente y justificar los cobros.",
        ECONOMICO,
        "Se conservan sin nombre ni motivos.",
        archivo="membresia",
    ),
    "pagos": Datos(
        "Importe, fecha, estado, recibo e identificadores de Stripe. Nunca la tarjeta.",
        "Cobrar, devolver y justificar.",
        ECONOMICO,
        "Se conservan sin nombre.",
        archivo="pagos",
    ),
    "suscripciones": Datos(
        "Plan, importe, situación y fechas de la renovación automática.",
        "Renovar la cuota a quien lo ha pedido.",
        ECONOMICO,
        "Se desactivan y se conservan sin nombre.",
        archivo="renovaciones",
    ),
    "aceptaciones_renovacion": Datos(
        "Qué importe y qué condiciones se aceptaron, y cuándo.",
        "Demostrar que la persona aceptó la renovación automática.",
        ECONOMICO,
        "Se conservan sin nombre.",
        archivo="aceptaciones",
    ),
    "incidencias_pago": Datos(
        "Qué no cuadra en un pago y cómo se resolvió.",
        "Revisar los cobros que no cuadran.",
        ECONOMICO,
        "Se conservan sin nombre ni nota.",
        fuera="Es trabajo interno de la administración; el pago al que se refiere sí sale.",
    ),
    "eventos_stripe": Datos(
        "Qué aviso llegó de Stripe, cuándo y de qué pago. No se guarda su contenido.",
        "No aplicar dos veces el mismo aviso.",
        "13 meses, o hasta que se resuelva la incidencia que lo usa.",
        NADA,
        fuera="Son identificadores técnicos; el pago al que se refieren sí sale.",
    ),
    "pedidos": Datos(
        "Qué artículo y qué talla se pidió, a qué precio y cuándo se recogió.",
        "Fabricar y entregar los artículos.",
        ECONOMICO,
        "Los pagados se conservan sin nombre; los regalos sin entregar se anulan.",
        archivo="pedidos",
    ),
    # ── Correos ──────────────────────────────────────────────────────────────────────────────
    "correos": Datos(
        "A qué dirección se escribió, con qué plantilla, cuándo y si salió. El texto se borra al "
        "enviarlo.",
        "Enviar los correos y saber si llegaron a salir.",
        "La dirección, 13 meses. El registro sin ella, sin plazo.",
        "Se cancelan los que esperan y todos pierden la dirección.",
        archivo="correos",
    ),
    "avisos": Datos(
        "Qué aviso de la cuota tocaba, cuándo y si se envió.",
        "Avisar una sola vez de cada cosa.",
        SIEMPRE,
        "Se omiten los que esperan; el resto se conserva sin nombre.",
        archivo="avisos",
    ),
    # ── Pasaporte ────────────────────────────────────────────────────────────────────────────
    "solicitudes_vinculo": Datos(
        "Qué dorsal se reclama, el comentario privado y la respuesta.",
        "Comprobar de quién es cada resultado.",
        SIEMPRE,
        "Se borran.",
        archivo="pasaporte",
    ),
    "aclaraciones_vinculo": Datos(
        "Lo que pregunta la administración y lo que se responde.",
        "Resolver una solicitud con dudas.",
        SIEMPRE,
        "Se borran con su solicitud.",
        archivo="pasaporte",
    ),
    "vinculos_resultado": Datos(
        "Qué resultados publicados son de la persona.",
        "Mostrar su historial y su diploma.",
        SIEMPRE,
        "Se borran. La clasificación publicada no cambia.",
        archivo="pasaporte",
    ),
    # ── Entrenamientos ───────────────────────────────────────────────────────────────────────
    "quedadas": Datos(
        "Quién la organiza y lo que escribió: punto de encuentro, recorrido y recomendaciones.",
        "Quedar para entrenar.",
        SIEMPRE,
        "Queda a cargo de la organización, sin su nombre. Lo que escribió para el grupo sigue.",
        archivo="quedadas",
    ),
    "inscripciones_quedada": Datos(
        "A qué quedadas se apuntó y si canceló.",
        "Saber cuántas plazas quedan y quién va.",
        SIEMPRE,
        "Libera las plazas de las próximas; las pasadas quedan sin nombre.",
        archivo="quedadas",
    ),
    "designaciones_organizador": Datos(
        "Desde cuándo y hasta cuándo puede organizar, y por qué terminó.",
        "Saber quién puede crear quedadas y rutas.",
        SIEMPRE,
        "Termina, y queda sin nombre ni motivo.",
        archivo="designaciones",
    ),
    "rutas": Datos(
        "Quién la creó y lo que escribió de ella.",
        "Compartir recorridos con el grupo.",
        CONTENIDO,
        "Sigue en la biblioteca como «Organización».",
        archivo="rutas",
    ),
    "archivos_privados": Datos(
        "Los tracks que sube cada persona, con su nombre de archivo, y las fotos y los documentos "
        "de la asociación.",
        "Descargarlos desde su quedada, su ruta o su publicación.",
        "Lo que dure aquello en lo que se usan. Los que nadie llega a usar, un día.",
        "Los que no se usan se borran; los demás siguen en su quedada o su ruta, sin el nombre "
        "que les puso.",
        archivo="archivos",
    ),
    # ── Registro de quién hizo qué ───────────────────────────────────────────────────────────
    "auditoria": Datos(
        "Qué hizo cada persona y cuándo, con su número interno, y el motivo que se escribió si la "
        "acción lo pide.",
        "Poder explicar cualquier cambio.",
        "Sin plazo automático.",
        "Se conserva sin los motivos que se escribieron de esa persona. El de la baja, si quiso "
        "escribirlo, sí queda: el formulario avisa de ello.",
        archivo="actividad",
    ),
    # ── Administración y web pública ─────────────────────────────────────────────────────────
    "administradores": Datos(
        "Usuario y huella de la contraseña de quien entra en el panel.",
        "Entrar en el panel.",
        "Hasta que el operador lo desactive o lo borre.",
        "No tiene relación con las cuentas del área.",
        fuera="No es de las personas del área.",
    ),
    "sesiones": Datos(
        "Cuándo se entró en el panel y hasta cuándo vale cada sesión.",
        "No pedir la contraseña en cada página.",
        "30 días desde que caduca o se cierra.",
        "No tiene relación con las cuentas del área.",
        fuera="No es de las personas del área.",
    ),
    "fichas_colaborador": Datos(
        "Correo, teléfono y dirección de cada empresa colaboradora.",
        "Que los socios puedan usar sus ventajas.",
        CONTENIDO,
        "No tiene relación con las cuentas del área.",
        fuera="Son datos de empresas.",
    ),
    "resultados": Datos(
        "Nombre, dorsal, club, categoría y tiempo de quienes corrieron.",
        "Publicar las clasificaciones.",
        CONTENIDO,
        "No cambia: son resultados deportivos publicados.",
        fuera="Son públicos; los que la persona ha confirmado como suyos salen en su Pasaporte.",
    ),
    "importaciones_csv": Datos(
        "Una clasificación subida y todavía sin guardar.",
        "Revisarla antes de publicarla.",
        "Media hora sin guardarla; se borran cada día.",
        "No tiene relación con las cuentas del área.",
        fuera="Es un borrador de la administración.",
    ),
    "configuracion": Datos(
        "Correo, teléfono e Instagram de la asociación.",
        "Mostrar el contacto en la web.",
        CONTENIDO,
        "No tiene relación con las cuentas del área.",
        fuera="Es el contacto de la asociación.",
    ),
}

# Tablas sin datos de personas: qué tienen. De lo que se escriba en un texto libre responde quien lo
# publica.
SIN_DATOS: dict[str, str] = {
    "ajustes_area": "Los ajustes del área y el estado de cada módulo.",
    "albumes": "Los álbumes de la galería pública.",
    "archivos": "Las imágenes y los documentos de la web pública.",
    "articulos": "El catálogo de cada campaña.",
    "campanas": "Las campañas de artículos.",
    "carreras": "Las pruebas de la web.",
    "carreras_edicion": "Las pruebas de cada edición.",
    "clasificaciones": "Qué clasificaciones hay y si están publicadas.",
    "contadores": "El último número de socio usado.",
    "ediciones": "Las ediciones de la carrera.",
    "entidades": "Patrocinadores y colaboradores de la web.",
    "envios": "El asunto y el texto de los envíos masivos, y a qué grupo van.",
    "fotografias": "Las fotografías de la galería pública.",
    "noticias": "Las noticias de la web.",
    "partidas_ejercicio": "Las partidas de los resúmenes económicos.",
    "planes_socio": "Los planes de la cuota.",
    "procesos": "Cuándo funcionó por última vez cada proceso.",
    "publicaciones": "Los boletines, documentos y resúmenes de la asociación.",
    "ventajas": "Las ventajas de las empresas colaboradoras.",
}
