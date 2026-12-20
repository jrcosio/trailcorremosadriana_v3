/**
 * Textos visibles del Área Peñasagra (feature 013, FR-049). Salen de la especificación funcional
 * (docs/socios/Area_Penasagra.md §1 y §2) y de BASE_COMUN §2. Sin precios, cuotas, empresas,
 * ventajas concretas ni textos legales inventados (FR-028, FR-005).
 */
export const TEXTOS = {
  area: 'Área Peñasagra',
  miArea: 'Mi área',
  presentacion:
    'El Área Peñasagra permitirá recuperar tus resultados del Trail, hacerte socio y participar en la asociación durante todo el año.',
  presentacionCuenta: 'Crea tu cuenta gratuita con tu nombre, tus apellidos, tu correo y una contraseña. Después confirma tu correo con el enlace que te enviaremos.',
  acceder: 'Acceder',
  crearCuenta: 'Crear cuenta',
  cerrarSesion: 'Cerrar sesión',
  revisaCorreo: 'Revisa tu correo',
  revisaCorreoTexto: 'Si los datos son correctos, te hemos enviado un enlace para confirmar la dirección. Puede tardar unos minutos; revisa también la carpeta de correo no deseado.',
  confirmaCorreo: 'Confirma tu correo',
  confirmaCorreoTexto: 'Te hemos enviado un enlace para confirmar tu dirección. Hasta que lo abras, solo puedes ver este inicio, cambiar el correo o darte de baja.',
  reenviar: 'Reenviar el enlace',
  usarOtroCorreo: 'Usar otro correo',
  hazteSocio: 'Hazte socio',
  hazteSocioTexto: 'Como socio podrás presentar tu carnet, consultar las ventajas, solicitar artículos exclusivos y participar en las actividades y publicaciones de la asociación.',
  hazteSocioPendiente: 'La contratación de la cuota todavía no está disponible. Te avisaremos aquí cuando la asociación la abra.',
  condicionesPendientes: 'Las condiciones del área están pendientes de aprobación por la asociación.',
  aceptoCondiciones: 'Acepto las condiciones del Área Peñasagra.',
  tusDatos: 'Tus datos',
  ayudaPassword: 'Al menos 10 caracteres. Puedes usar una frase que recuerdes.',
  creandoCuenta: 'Creando la cuenta…',
  yaTienesCuenta: '¿Ya tienes cuenta?',
  noTeLlega: '¿No te llega? Pide otro enlace',
  comprobandoEnlace: 'Comprobando el enlace…',
  correoConfirmado: 'Correo confirmado',
  correoConfirmadoTexto: 'Gracias. Tu cuenta ya está confirmada y puedes usar todo el área.',
  correoCambiado: 'Correo cambiado',
  correoCambiadoTexto: 'Tu cuenta usa ya la dirección nueva y queda confirmada.',
  yaConfirmado: 'Tu correo ya estaba confirmado',
  yaConfirmadoTexto: 'No hace falta hacer nada más.',
  enlaceNoSirve: 'Este enlace no sirve',
  teHemosEnviado: 'Te hemos enviado un enlace',
  teHemosEnviadoTexto: 'Abre el enlace que te hemos enviado para confirmar tu correo. Si no te llega en unos minutos, revisa la carpeta de correo no deseado o pide otro.',
  pideOtroEnlace: 'Pide otro enlace',
  pideOtroEnlaceTexto: 'Escribe el correo con el que creaste la cuenta.',
  enviandoEnlace: 'Enviando…',
  irAMiArea: 'Ir a mi área',
  disponibleProximamente: 'Disponible próximamente',
  sesionCaducada: 'Tu sesión ha caducado.',
  sesionCaducadaTexto: 'Por seguridad, vuelve a entrar. Te traeremos de vuelta a esta página.',
  volverAEntrar: 'Volver a entrar',
  reintentar: 'Reintentar',
  cargando: 'Cargando…',
  noDisponible: 'Esta sección no está disponible.',
} as const;

export type Destino = { titulo: string; descripcion: string; href?: string };

/** Los cinco destinos estables, en este orden (BASE_COMUN §4, FR-028). */
export const DESTINOS: readonly Destino[] = [
  { titulo: 'Mi perfil y carnet', descripcion: 'Tus datos, tus tallas y tus preferencias.', href: '/area-penasagra/perfil' },
  { titulo: 'Artículos exclusivos', descripcion: 'Artículos de la asociación para sus socios.' },
  { titulo: 'Pasaporte', descripcion: 'Tu historial en el Trail Peñasagra y tus diplomas.' },
  { titulo: 'Quedadas', descripcion: 'Entrenamientos y actividades de la asociación.' },
  { titulo: 'Asociación', descripcion: 'Impacto, boletín y documentación de la asociación.' },
];
