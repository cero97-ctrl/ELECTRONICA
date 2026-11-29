# 2026-11-29 — publicacion_s02_pages_reintento

## Tema
Fallo transitorio de `gh api POST .../pages` durante `/confirmar s02` desde
Telegram, diagnóstico del estado parcial y reintento acotado de la capa 3.

## Contexto
- El trabajo de presentación secuencial ya estaba commiteado (`a6ad09e`) y el
  sitio seguía oculto (`private: true`, `has_pages: false`) hasta nueva orden.
- El usuario salió de OpenCode y ejecutó desde Telegram `/publicar s02` y
  `/confirmar s02 <token>`. El confirmar devolvió
  `❌ Falló la publicación: unexpected end of JSON input`.
- `unexpected end of JSON input` es el mensaje de `encoding/json` de Go: `gh`
  recibió un cuerpo vacío de la API REST. No es la barrera anti-fuga ni un 401.
- Estado encontrado tras el fallo: repo **público** (`private: false`) pero sin
  sitio de Pages (`has_pages: false`, `GET .../pages` → 404). Es estado parcial:
  visibilidad y push ya habían ocurrido; solo faltaba habilitar Pages.

## Decisiones (usuario)
1. El usuario ya había dado la orden de publicar con `/confirmar s02 <token>`:
   el reintento completó ESA orden, no publicó contenido nuevo ni requirió un
   token distinto. No se interpretó texto libre.
2. No se tocó el contenido: solo se repitió el comando canónico de publicación
   con los mismos `--web-dir`, `--repo`, `--push`, `--visibilidad public`.
3. Se fija la causa raíz en código (retry acotado en la capa 3), no en el chat:
   máximo 3 intentos y solo para la respuesta JSON vacía; 401/422/red se
   propagan en el primer intento. Sin créditos OpenRouter.

## Actividades
- Verificado el árbol remoto antes de reintentar: `.nojekyll`, `index.html` y
  los cuatro `*_alumno.html`; cero `_docente.html`, cero archivos de respuestas.
- Reintento de `flujo_publicar_cuestionario.py --web-dir
  cursos/CYBERSEGURIDAD/evaluaciones/web/SEMANA_02 --repo
  cero97-ctrl/cuestionarios-ciberseguridad-s02 --push --visibilidad public
  --json --no-alert` → `code: 0`, `publicado: true`, `pages_visible: true`;
  mismos sha256 (`b7111dfd…`, `134dec43…`, `558f4c92…`, `c339da7e…`).
- Verificación en vivo: `index.html` y las cuatro URLs de roles responden 200;
  cero `const CLAVE`, `**Answer:**`, `Modo docente` ni `_docente` en el payload.
- `execution/publicar_github.py`: nuevo `es_respuesta_vacia_gh()` y
  `habilitar_pages(..., ejecutar_fn=None, intentos=3)` con reintento acotado;
  el 409 «ya habilitado» sigue siendo éxito y cualquier otro error no se
  reintenta.
- `execution/test_publicar_cuestionario.py`: 3 pruebas nuevas (detección del
  error de Go, mismo comando en los 3 intentos, 401/409 sin reintento y agote
  del budget) → **68/68** aserciones OK, sin red.
- `directives/publicar_cuestionario.yaml` y
  `directives/telegram_publicar_cuestionario.yaml`: documentado el caso
  `pages_json_vacio`, el estado parcial y la distinción con el 401 GraphQL de
  arranque en frío (que NO se reintenta). YAML parsean y `py_compile` OK.
- `execution/test_telegram_publicar.py` → 25/25 sin cambios.

## Pendientes
- Hacer commit/push de `execution/publicar_github.py`,
  `execution/test_publicar_cuestionario.py`, las dos directivas y esta bitácora.
- Avisar al usuario de que el sitio ya está publicado y responde 200; si quiere
  cerrarlo, `/ocultar s02` sigue siendo el interruptor de un paso.
- No tocar `cursos/LABORATORIO_I_FISICA/practicas/web/` ni
  `publicar_lab1_practicas_web.sh` (trabajo ajeno, untracked).
- Al cerrar: `python3 execution/bitacoras.py check`.
