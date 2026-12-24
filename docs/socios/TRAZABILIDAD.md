# Trazabilidad: de cada caso de aceptación a su prueba

Qué prueba demuestra cada caso de la [especificación técnica §12](Area_Penasagra_Especificacion_Tecnica_React_FastAPI.md)
y del [roadmap §4.3](ROADMAP.md) (feature 025, FR-007). `frontend/tests/documentos-area.test.ts` comprueba que no falta
ningún caso y que cada prueba citada existe: si se renombra o se borra una, falla.

- `test_archivo.py::nombre` es una prueba de `backend/tests/` (se omite el `test_` del nombre). Para ejecutar una:
  `docker compose -f compose.yaml -f compose.dev.yaml --profile test run --rm api-test pytest tests/test_carnet.py -k instante_exacto`.
- `verificar-*.mjs` es una comprobación en el navegador, de `frontend/scripts/`. Se lanza como dice
  [desarrollo.md](../desarrollo.md).

## Cuenta, cuota y carnet

| Caso | Qué se espera | Pruebas |
|---|---|---|
| Usuario registrado sin pago | Sin ventajas ni carnet; su historial deportivo, sí | `test_permisos.py::solo_pasa_quien_debe`, `test_carnet.py::carnet_403_sin_membresia`, `test_pasaporte_acceso.py::que_puede_hacer_cada_cuenta` |
| Primer pago manual confirmado | Pago, anualidad, número de socio, carnet y correo | `test_pagos_webhook.py::el_aviso_de_cobro_marca_el_pago_y_concede_la_anualidad`, `test_pagos_consulta.py::el_resultado_de_un_alta_dice_que_es_un_alta`, `verificar-recorrido-membresia.mjs` |
| Vencimiento exacto | Carnet, QR y ventajas dejan de valer en ese instante, sin esperar a ningún proceso | `test_carnet.py::vence_en_el_instante_exacto_sin_ningun_proceso`, `test_verificador.py::el_vencimiento_es_exacto`, `test_ventajas_retirada.py::la_cuota_vence_con_la_sesion_abierta` |
| QR revocado, inválido o caducado | Ni validación activa ni datos; todos responden igual | `test_verificador.py::los_casos_no_activos_son_indistinguibles`, `test_verificador.py::token_mal_formado_404_con_cabeceras`, `test_admin_socios.py::regenerar_invalida_el_qr_anterior` |
| Fin de mes y años bisiestos | El año de cuota acaba el día que corresponde | `test_membresia_fechas.py::sumar_meses_ajusta_al_ultimo_dia_del_mes`, `test_avisos_recordatorios.py::fin_el_ultimo_dia_de_febrero`, `test_renovacion_facturas.py::un_periodo_de_un_ano_bisiesto_o_no_vale` |
| Sesiones simultáneas de administrador y socio | Cerrar una conserva la otra; la del corredor nunca abre el panel | `test_area_aislamiento.py::las_dos_sesiones_conviven_y_cerrar_una_conserva_la_otra`, `test_area_aislamiento.py::la_cookie_del_corredor_no_abre_el_panel` |
| Recuperación y enlaces | Un enlace vencido o usado no vale; cambiar la contraseña cierra las sesiones | `test_area_tokens.py::un_enlace_caducado_no_cambia_nada`, `test_area_tokens.py::restablecer_cambia_la_contrasena_y_cierra_todas_las_sesiones`, `test_area_tokens.py::con_dos_peticiones_solo_vale_el_ultimo_enlace` |

## Pagos y renovación

| Caso | Qué se espera | Pruebas |
|---|---|---|
| Primer pago automático confirmado | Factura y suscripción vinculadas; una sola anualidad | `test_renovacion_facturas.py::solo_la_factura_pagada_concede`, `test_renovacion_facturas.py::en_cualquier_orden_hay_un_solo_resultado` |
| Checkout cancelado, pendiente o rechazado | No da acceso y queda con su estado | `test_pagos_consulta.py::pendiente_abierto_en_stripe_sigue_pendiente`, `test_pagos_consulta.py::caducado_en_stripe_la_consulta_lo_marca_caducado`, `test_pagos_checkout.py::stripe_rechaza_el_pago_queda_fallido_y_se_puede_iniciar_otro` |
| Retorno de éxito falsificado | No activa nada | `test_pagos_consulta.py::ningun_parametro_del_retorno_cambia_nada`, `test_pagos_consulta.py::un_pago_no_cobrado_no_se_activa_aunque_la_sesion_este_completa` |
| Webhook sin firma válida | Rechazado, sin ningún efecto | `test_pagos_webhook.py::un_aviso_sin_firma_valida_da_400_sin_ningun_efecto` |
| Duplicados y eventos desordenados | Ni pagos, ni anualidades, ni avisos repetidos; el estado no retrocede | `test_pagos_webhook.py::diez_avisos_iguales_a_la_vez_aplican_el_cobro_una_vez`, `test_pagos_webhook.py::avisos_distintos_del_mismo_pago_y_la_caducidad_despues`, `test_renovacion_facturas.py::diez_repeticiones_de_cada_aviso_no_duplican_nada`, `test_avisos_confirmaciones.py::un_aviso_repetido_de_stripe_no_repite_la_confirmacion` |
| Importe o propietario no coincidente | Sin activar; queda una incidencia | `test_pagos_discrepancias.py::cada_discrepancia_registra_el_cobro_sin_conceder_nada`, `test_renovacion_facturas.py::una_factura_que_no_cuadra_registra_el_dinero_sin_conceder` |
| Renovación manual anticipada | Conserva los días ya pagados | `test_pagos_consulta.py::un_socio_vigente_renueva_desde_el_fin_exacto_de_su_anualidad`, `test_admin_socios.py::una_renovacion_con_una_vigente_empieza_al_terminar_y_conserva_el_numero` |
| Renovación automática pagada | Otro año, con el periodo de la factura | `test_renovacion_facturas.py::la_segunda_anualidad_es_contigua_y_tiene_su_propio_pago`, `test_renovacion_facturas.py::un_cobro_conseguido_dias_despues_empieza_en_el_periodo_facturado` |
| Cobro automático fallido | Avisa y no alarga la cuota | `test_renovacion_cobro_fallido.py::un_cobro_fallido_avisa_una_sola_vez`, `test_renovacion_cobro_fallido.py::tras_el_impago_la_fecha_es_la_de_lo_pagado` |
| Cancelación de renovación | Sin más cargos; acceso hasta que venza | `test_renovacion_desactivar.py::desactivar_conserva_lo_pagado_y_avisa`, `test_avisos_proximo_cargo.py::desactivada_por_la_persona` |
| Cambio de modo | Nunca dos cobros por el mismo periodo | `test_renovacion_cambio_modo.py::empieza_en_el_fin_exacto_sin_cobrar_hoy`, `test_renovacion_cambio_modo.py::con_la_automatica_activa_no_se_paga_a_mano_ni_se_cambia_de_modalidad`, `test_renovacion_cambio_modo.py::activar_a_la_vez_desde_dos_pestanas` |
| Reembolso o disputa | Pago al día, la acción aprobada y su auditoría | `test_reembolsos.py::un_reembolso_total_revoca_y_desactiva`, `test_reembolsos.py::un_reembolso_parcial_solo_abre_una_incidencia`, `test_reembolsos.py::una_disputa_ganada_devuelve_el_estado_anterior` |
| Acceso a otro pago o al panel por un socio | Denegado | `test_pagos_consulta.py::un_pago_ajeno_o_inexistente_da_el_mismo_404`, `test_admin_pagos.py::una_cookie_de_corredor_no_abre_el_panel_de_pagos`, `test_permisos.py::lo_ajeno_responde_como_lo_que_no_existe` |
| Credenciales ausentes | Sin configurar, y lo dice: ni cobros ni altas ficticias | `test_pagos_checkout.py::sin_pagos_disponibles`, `test_pagos_checkout.py::mi_membresia_sin_pagos_configurados`, `test_pagos_configuracion.py::produccion_con_pagos_activos_exige_credenciales_con_formato` |
| Caída de Stripe | Lo empezado se puede continuar; lo que no llegó se recupera | `test_pagos_checkout.py::stripe_caido_deja_el_pago_recuperable_y_el_reintento_lo_reutiliza`, `test_pagos_consulta.py::con_stripe_caido_devuelve_el_estado_guardado`, `test_renovacion_facturas.py::si_stripe_no_responde_el_aviso_se_repite`, `test_conciliacion.py::recupera_lo_que_no_llego_y_lo_cuenta` |
| Extremo a extremo con Stripe en modo de pruebas | Cuota, renovación y artículo en la página real de Stripe, sin ningún cargo de verdad | `verificar-area-pagos.mjs`, `verificar-area-renovacion.mjs`, `verificar-area-articulos.mjs`, `verificar-recorrido-membresia.mjs` |

## Avisos y procesos

| Caso | Qué se espera | Pruebas |
|---|---|---|
| Recordatorios | En los días configurados y una sola vez | `test_avisos_recordatorios.py::tres_recordatorios_cada_uno_en_su_dia`, `test_avisos_recordatorios.py::veinte_ejecuciones_seguidas_no_repiten` |
| Renovación antes de aviso encolado | El aviso de caducidad ya no sale | `test_avisos_comprobacion.py::renovada_con_un_pago_en_linea`, `test_avisos_comprobacion.py::renovada_por_la_asociacion`, `test_avisos_caducada.py::renovo_antes_de_que_saliera` |
| Reintentos tras un fallo del `worker` | El correo sale una vez, aunque el envío se corte a medias | `test_correo.py::reclama_de_nuevo_al_vencer_el_plazo`, `test_correo.py::reintenta_con_espera_creciente_y_falla_al_sexto`, `test_avisos_recuperacion.py::reinicio_con_un_aviso_a_medio_enviar`, `verificar-area-worker.mjs` |
| Recuperación tras una caída del proceso periódico | Al volver, cada persona recibe como mucho un correo | `test_avisos_recuperacion.py::tarea_parada_entre_dos_avisos`, `test_avisos_recuperacion.py::todo_parado_y_vuelve_en_cualquier_orden`, `test_avisos_recuperacion.py::nadie_recibe_mas_de_un_correo_al_volver` |
| Panel del administrador con totales reales | Cada total coincide con su listado; exportar exige sesión y queda en la auditoría | `test_admin_socios.py::cada_indicador_coincide_con_un_recuento_directo_y_con_su_listado`, `test_admin_pagos.py::cada_indicador_de_cuotas_reproduce_su_total_en_el_listado`, `test_avisos_resumen.py::cada_numero_enlaza_a_un_listado_con_el_mismo_total`, `test_admin_pagos.py::la_exportacion_es_un_csv_seguro_y_auditado` |

## Ventajas, Pasaporte, comunidad, artículos y asociación

| Caso | Qué se espera | Pruebas |
|---|---|---|
| Oferta publicada | La ven los socios a los que corresponde, sin desplegar nada | `test_ventajas_visibilidad.py::el_socio_ve_solo_lo_que_cumple_las_cuatro_condiciones`, `verificar-area-ventajas.mjs` |
| Oferta desactivada o caducada, o empresa inactiva | Desaparece | `test_ventajas_retirada.py::despublicar_y_volver_a_publicar`, `test_ventajas_retirada.py::caduca_al_acabar_su_ultimo_dia`, `test_ventajas_retirada.py::deshabilitar_la_empresa_y_volver_a_habilitarla` |
| Histórico, sustitución y retirada de CSV | Queda el expediente, el resultado deja de contar y no hay diploma hasta confirmarlo otra vez | `test_pasaporte_correccion.py::sustituir_desde_el_panel`, `test_pasaporte_correccion.py::borrar_la_clasificacion`, `test_pasaporte_correccion.py::un_dorsal_reutilizado_nunca_se_revincula_solo`, `test_pasaporte_diploma.py::no_hay_diploma_y_dice_por_que` |
| Dos solicitudes para la última plaza | Una sola confirmada; cancelar recupera la plaza | `test_quedadas_concurrencia.py::la_ultima_plaza_es_de_una_sola_persona`, `test_quedadas_plazas.py::la_ultima_plaza_y_la_siguiente_persona` |
| Pedido duplicado o confirmación tardía | El regalo se confirma sin Stripe; repetir devuelve el mismo pedido; la compra exige talla y cobro; el fichero lo cuenta todo una vez; ningún pedido alarga la cuota | `test_articulos_pedidos.py::un_regalo_queda_confirmado_sin_pagos_ni_pasarela`, `test_articulos_unicidad.py::repetir_devuelve_el_mismo_pedido`, `test_articulos_pedidos.py::la_variante_tiene_que_ser_una_de_las_suyas`, `test_articulos_compras.py::pendiente_hasta_que_el_servidor_verifica_el_cobro`, `test_articulos_cierre.py::el_fichero_coincide_con_lo_confirmado`, `test_articulos_compras.py::comprar_no_cambia_la_cuota` |
| Archivo privado y audiencia | Un enlace copiado o `/media` no lo descargan; retirarlo corta el acceso al momento | `test_archivos_privados.py::media_no_conoce_los_privados`, `test_archivos_privados.py::el_permiso_se_mira_en_cada_descarga`, `test_asociacion_privacidad.py::se_mira_en_cada_peticion`, `test_permisos.py::quitar_el_permiso_corta_la_descarga` |

## Todo el proyecto

| Caso | Qué se espera | Pruebas |
|---|---|---|
| Concurrencia | Dos operaciones a la vez dejan un solo resultado | `test_membresia_concurrencia.py::altas_simultaneas_de_cuentas_distintas_dan_numeros_consecutivos`, `test_pagos_checkout.py::dos_peticiones_a_la_vez_crean_un_solo_pago`, `test_renovacion_facturas.py::diez_avisos_a_la_vez_no_duplican_nada`, `test_pasaporte_concurrencia.py::la_misma_fila_para_dos_cuentas`, `test_quedadas_concurrencia.py::cancelar_a_la_vez_que_se_apuntan_y_se_van`, `test_articulos_unicidad.py::veinte_peticiones_a_la_vez` |
| Regresión de URLs y contenidos | La cabecera ofrece los dos accesos, la inscripción y el dorsal conservan su destino, lo público no lleva nada del área y una dirección que no existe da 404. No hay `sitemap` | `verificar-rutas.mjs`, `verificar-logo.mjs`, `verificar-inscripciones.mjs`, `test_area_aislamiento.py::el_contenido_publico_y_del_panel_no_llevan_datos_del_area`, `test_verificador.py::el_contenido_publico_no_lleva_nada_del_area` |
