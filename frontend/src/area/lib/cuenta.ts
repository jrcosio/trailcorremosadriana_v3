/**
 * `GET /api/area/yo` (contracts/area-cuenta.openapi.yaml, `CuentaYo`). Lo usan el inicio y el
 * perfil; las features siguientes amplían `membresia` y `puede`.
 */
export type PerfilCuenta = {
  nombre: string;
  apellidos: string;
  telefono: string;
  talla_camiseta: string | null;
  talla_sudadera: string | null;
  acepta_comunicaciones: boolean;
  acepta_comunicaciones_en: string | null;
  visible_en_listados: boolean;
  visible_en_listados_en: string | null;
  version: number;
};

export type CuentaYo = {
  id: number;
  nombre: string;
  apellidos: string;
  correo: string;
  verificada: boolean;
  perfil: PerfilCuenta;
  puede: { editar_perfil: boolean; cambiar_password: boolean };
};
