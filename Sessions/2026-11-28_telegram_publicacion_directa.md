# 2026-11-28 — telegram_publicacion_directa

## Tema
Cambio del puente Telegram→OpenCode a modo directo: el gateway ejecuta él mismo el publicador de cuestionarios, sin depender de una sesión abierta.

## Contexto
- La sesión anterior (`2026-11-28_publicar_cuestionarios_telegram.md`) cerró la prueba end-to-end con el sitio vuelto a ocultar (repo `private`, Pages `false`, HTTP 404).
- El usuario preguntó si tenía que estar dentro de OpenCode para ejecutar `/publicar s02` y `/confirmar s02 <token>` desde Telegram. Se respondió que el bot validaba y reenviaba, pero la ejecución ocurría en la sesión; sin sesión viva la orden no corría.
- El usuario eligió explícitamente: «ok, cambiemos al modo directo. Ya estas en modo Build.»

## Decisiones (usuario)
1. Publicar desde Telegram sin depender de OpenCode: el servicio systemd ejecuta el publicador por su cuenta.
2. Se conservan el comando fijo y la doble confirmación; `/confirmar` aislado sigue sin publicar.
3. No se toca el sitio: sigue oculto. El cambio es sólo del despacho de órdenes.
4. No se tocan los archivos ajenos del usuario sin versionar (`cursos/LABORATORIO_I_FISICA/practicas/web/`, `publicar_lab1_practicas_web.sh`).

## Actividades
- **Capa 3** `execution/telegram_publicar.py`: nueva función `despachar()` como punto único (parser + ejecución), usada por el gateway y por el CLI; `main()` delegado en ella. `ejecutar_orden()` queda intacto. `reenviar_a_sesion()`/`mensaje_puente()` se conservan marcados como LEGADO/opcionales, pero ya no los llama nadie en el flujo activo.
- **Capa 2** `flujo_telegram.py`: el bloque de publicación ya no lee `OPENCODE_SESSION_ID` ni llama al puente; llama a `despachar()` y envía `resumen_telegram()` con `parse_mode=None`. Se añadió log de trazabilidad por `update_id`. El bucle de long polling queda bloqueado durante la ejecución (timeout 900 s), deliberado para evitar dos push simultáneos.
- **Capa 1** `directives/telegram_publicar_cuestionario.yaml` → v3.0.0 (modo directo, `execution_mode`, historial v2, idempotencia por offset, caso límite de publicador lento); `directives/telegram_gateway.yaml` → v1.1.0 con `publicar_cuestionario.modo: directo` y `timeout_seconds: 900`.
- **Pruebas** `execution/test_telegram_publicar.py` 20/20 sin red: nuevos `test_despachar_valida_y_ejecuta_en_un_punto`, `test_gateway_ejecuta_directamente_y_no_usa_el_puente`, `test_gateway_no_exige_session_id`, `test_resumen_de_publicacion_no_filtra_clave_ni_rutas`; las pruebas del puente se conservan como compatibilidad. Regresión fijada: el fallo v2 «Falta OPENCODE_SESSION_ID» ya no puede ocurrir.
- Verificación real (dry-run, sin publicar): `despachar(8671067338, "/publicar s02", ...)` → `code: 0`, `publicado: false`, 4 `*_alumno.html` con los nombres esperados; `resumen_telegram()` incluye token y ninguna clave/ruta privada. `python3 -m py_compile` OK; `test_publicar_cuestionario.py` 55/55; ambos YAML parsean.
- **Servicio**: no hay sudo interactivo, así que se revivió el proceso con `kill <PID>` y `Restart=always` (PID 851 → 9718, `active (running)` desde 15:37:31). Comprobación real por el camino del gateway: `process_message(..., "/publicar s02")` → `update verificacion-directa -> preparar code=0` y mensaje enviado a Telegram con los 4 archivos y el token. Sin publicación, sin cambio de visibilidad.
- Estado del sitio tras el cambio: intacto, privado, HTTP 404; no se envió ningún `/confirmar`.

## Pendientes
- El usuario debe probar desde su celular: `/ping` y `/publicar s02`; debe recibir el dry-run en Telegram (ya no en OpenCode). Para publicar de verdad: `/confirmar s02 <token>` recibido, y luego ocultar con `--visibilidad private` si lo pide.
- Confirmar en el log del servicio (`journalctl -u telegram_gateway.service`) la línea `update <id> -> ...` cuando llegue un comando real desde Telegram.
- Commit y push con `git add` explícito (NO `update_repo.sh`: hace `git add -A` y arrastraría los archivos ajenos untracked).
- Mantener el sitio oculto hasta nueva orden explícita.
