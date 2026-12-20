/**
 * Validación de los formularios del área (feature 013, data-model.md «Validación», P20).
 * Las mismas reglas que aplica el servidor, para avisar antes de enviar. El servidor decide.
 */
export const PASSWORD_MIN = 10;
export const PASSWORD_MAX = 128;
export const TALLAS = ['XS', 'S', 'M', 'L', 'XL', 'XXL'] as const;
export type Talla = (typeof TALLAS)[number];

const PATRON_CORREO = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const PATRON_TELEFONO = /^[0-9+()\-\s.]{6,25}$/;

export const revisa = (etiqueta: string) => `Revisa el campo «${etiqueta}».`;

export function normalizarCorreo(valor: string): string {
  return valor.trim().toLowerCase();
}

export function validarCorreo(valor: string): string | null {
  const correo = normalizarCorreo(valor);
  return correo.length >= 3 && correo.length <= 254 && PATRON_CORREO.test(correo) ? null : revisa('correo');
}

export function validarTexto(valor: string, maximo: number, etiqueta: string): string | null {
  const texto = valor.trim();
  return texto.length >= 1 && texto.length <= maximo ? null : revisa(etiqueta);
}

export function validarPassword(password: string, correo: string): string | null {
  if (password.length < PASSWORD_MIN) return `La contraseña debe tener al menos ${PASSWORD_MIN} caracteres.`;
  if (password.length > PASSWORD_MAX) return `La contraseña no puede superar ${PASSWORD_MAX} caracteres.`;
  if (correo && password.trim().toLowerCase() === normalizarCorreo(correo)) return 'La contraseña no puede ser igual al correo.';
  return null;
}

export function validarConfirmacion(password: string, confirmacion: string): string | null {
  return password === confirmacion ? null : 'Las contraseñas no coinciden.';
}

export function validarTelefono(valor: string): string | null {
  const telefono = valor.trim();
  if (!telefono) return null;
  const cifras = telefono.replace(/\D/g, '').length;
  return PATRON_TELEFONO.test(telefono) && cifras >= 6 ? null : revisa('teléfono');
}

export function esTalla(valor: string): valor is Talla {
  return (TALLAS as readonly string[]).includes(valor);
}

/** Errores por campo: solo los que fallan. */
export function erroresDe(reglas: Record<string, string | null>): Record<string, string> {
  return Object.fromEntries(Object.entries(reglas).filter((e): e is [string, string] => e[1] !== null));
}

export const DEBES_ACEPTAR = 'Debes aceptar las condiciones del área.';

export type DatosRegistro = { nombre: string; apellidos: string; correo: string; password: string; acepta: boolean };
export type CampoRegistro = keyof DatosRegistro;
export const CAMPOS_REGISTRO: readonly CampoRegistro[] = ['nombre', 'apellidos', 'correo', 'password', 'acepta'];

/** Las mismas reglas que el servidor para el alta (US1, data-model «Validación», P20). */
export function validarRegistro(d: DatosRegistro): Partial<Record<CampoRegistro, string>> {
  return erroresDe({
    nombre: validarTexto(d.nombre, 80, 'nombre'),
    apellidos: validarTexto(d.apellidos, 120, 'apellidos'),
    correo: validarCorreo(d.correo),
    password: validarPassword(d.password, d.correo),
    acepta: d.acepta ? null : DEBES_ACEPTAR,
  });
}

/**
 * Campo al que se refiere un error del servidor («Revisa el campo «correo».», «La contraseña…»).
 * Así el mensaje se muestra junto a su campo; si no encaja con ninguno, va arriba del formulario.
 */
export function campoDelMensaje<C extends string>(mensaje: string, claves: Record<C, RegExp>): C | null {
  for (const [campo, patron] of Object.entries(claves) as [C, RegExp][]) if (patron.test(mensaje)) return campo;
  return null;
}

/** Primer campo con error, en el orden del formulario, para llevarle el foco. */
export function primerCampoConError<C extends string>(orden: readonly C[], errores: Partial<Record<C, string>>): C | null {
  return orden.find((c) => errores[c]) ?? null;
}
