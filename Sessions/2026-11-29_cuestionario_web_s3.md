# 2026-11-29 — cuestionario_web_s3

## Tema
Generación local de la web de los cuatro cuestionarios de Ciberseguridad SEMANA_03.

## Contexto
- El usuario revisó el paquete S03 y colocó los cuatro Markdown canónicos en
  `cursos/CYBERSEGURIDAD/evaluaciones/web/SEMANA_03/fuentes/` (rojo, azul,
  púrpura, legal) para generar la página web.
- Las fuentes llegaron con `**Respuesta:**`, `**Pista:**` y `**Explicación:**`
  en español, sin front matter, sin `entrega_url` y sin marcadores de
  justificación. Hoy no existen Workers `s3`.
- SEMANA_02 ya está publicada y NO se tocó; se guardó huella de sus 22
  artefactos en `.tmp/web_s3_baseline.json` antes de empezar.

## Decisiones (usuario)
1. **Solo HTML local**: dividir las fuentes, añadir la justificación canónica
   v3 y generar los 8 HTML + índice sin entrega remota ni publicación. Eligió
   esta opción explícitamente frente a desplegar Workers `s3`.
2. No publicar ni hacer commit/push; todo queda sin marcar para su revisión.
3. Se mantiene el patrón S2 de variante `alumno` sin clave y `docente` con
   clave, sin `presentacion: secuencial` al no haber URL de entrega.
4. **Cambio posterior del usuario (2026-11-29, tarde)**: pidió «una pregunta y
   un botón Siguiente igual que S2». Ante la alerta de que el modo secuencial
   exige `entrega_url:` (el validador lo rechaza sin ella y el botón quedaría
   muerto), eligió explícitamente **desplegar los Workers `s3`**. Queda
   autorizado el despliegue y la escritura de `entrega_url` en las fuentes;
   sigue sin autorizarse publicar HTML ni hacer commit/push.

## Actividades
- Chequeo inicial `execution/estado_sesion.py check`: `veredicto_global: ok`,
  sin vistas huérfanas. Bitácora creada con `execution/bitacoras.py nueva`.
- Respaldo de los cuatro canónicos en `.tmp/web_s3_originales/`; las cuatro
  copias siguen byte-idénticas a la huella inicial.
- División determinista con `execution/dividir_cuestionario.py` (dry-run y
  ejecución): 4 fuentes limpias + 4 hermanos `_respuestas.md`, 10 preguntas
  cada una. Claves: rojo/azul/legal `A×10`; púrpura
  `B B B C A B B A A B`. Se conservó el original en el respaldo.
- Front matter añadido a las 4 fuentes: `titulo` del tema de la semana 03 del
  `curso.yaml` ("Marco legal, ético y normativo"), `aviso`, `grupo`, `semana`
  y `grupos: 4`.
- **Hallazgo y arreglo determinista**: el divisor emite `## Question N` en la
  fuente limpia, pero `execution/agregar_justificaciones_web.py` solo aceptaba
  `## Pregunta N` (mientras `md_a_html.py` y `separar_respuestas_md.py` ya
  aceptaban ambas). Se amplió su regex a las dos formas y se normaliza la
  salida a `## Pregunta N`; se añadieron 4 aserciones al test. Sin cambio de
  comportamiento para S2. `test_agregar_justificaciones_web.py`: 18/18.
- `flujo_agregar_justificaciones_web.py` con `--fuente` explícitas: frase v3
  canónica («...conceptos señalados en el repositorio del curso.») en las 10
  preguntas de las 4 fuentes y sus 4 solucionarios, con
  `justificacion_items: [1..10]` y `grupos: 4`.
- `flujo_evaluacion_web.py` restringido a `SEMANA_03`: `--check` 4/4 y
  generación 4/4 → 8 HTML + `index.html`. Sin `entrega_url`: `clasica`.
- Verificaciones: `flujo_publicar_cuestionario.py --dry-run` sobre S3 → 4
  `*_alumno.html`, `publicado: false`; ningún `const CLAVE`, `**Answer:**` ni
  `Modo docente` en alumno; las 4 docentes sí llevan clave; el índice local
  enlaza las 4 variantes alumno (el índice del payload de publicación lleva
  solo alumno, igual que en S2, donde el índice local también tiene docente).
- Regresiones: `test_dividir_cuestionario.py` 69/69, `test_md_a_html.py`
  317/317, `test_publicar_cuestionario.py` 68/68, `estado_sesion.py check`
  `ok`. Regeneración en el mismo sitio: 9/9 HTML byte-idénticos. Los 22
  artefactos de S2 siguen con su hash original.

## Fase 2 — modo secuencial con Workers S3 (misma sesión)
- **Alerta determinista cumplida**: no se saltó la validación de
  `execution/md_a_html.py` (`presentacion: secuencial` requiere `entrega_url:`
  HTTPS); se preguntó al usuario y eligió desplegar los Workers.
- `Proyectos/cuestionarios-worker/wrangler.jsonc`: 4 entornos nuevos `s3`,
  `s3_azul`, `s3_purpura`, `s3_legal`, nombres `cuestionarios-worker-s3*`,
  `CUESTIONARIO_ID` con sufijo `_s3`, `GRUPOS=4`, `ORIGENES` iguales a S2,
  mismo repo de resultados (la ruta los separa por `cuestionario`). Verificado
  con `execution/test_desplegar_worker.py` 13/13 y `--check` del desplegador.
- Autenticación Cloudflare: OAuth vigente en `~/.config/.wrangler/config/`
  (expiración 2026-11-29T16:45Z), `whoami` correcto desde el directorio del
  Worker. No hay `CLOUDFLARE_API_TOKEN` en `.env`; no hizo falta.
- Desplegados los 4 con `flujo_desplegar_worker_cuestionarios.py --nomina
  cursos/CYBERSEGURIDAD/evaluaciones/alumnos_cyberseguridad.csv
  --actualizar-fuente`: rc=0, `/salud` true, 11 cédulas, secretos `CLAVE_JSON`,
  `GITHUB_TOKEN`, `CEDULAS`, `ITEMS_JUSTIFICACION` y `MIN_JUSTIFICACION`
  presentes; sin `VENTANA_*` (ventana abierta, igual que S2). Log completo en
  `.tmp/web_s3_despliegue.{log,json}`. URLs:
  `https://cuestionarios-worker-s3[-azul|-purpura|-legal].cero-agents.workers.dev`.
  Huellas de clave: rojo/azul/legal iguales; púrpura distinta (clave `B...`).
- `presentacion: secuencial` añadido a las 4 fuentes; regenerados 8 HTML +
  índice con `flujo_evaluacion_web.py` (4/4). Cada alumno tiene 10
  `<section class="pregunta">` con 9 `hidden`, `id="siguiente"` y
  `const ENTREGA_URL`; markup idéntico al de S2. Los 4 docentes conservan
  `const CLAVE`; los 4 alumnos no la tienen.
- Regeneración byte-idéntica 9/9 y `--dry-run` del publicador: `code: 0`,
  `publicado: false`, exactamente 4 `*_alumno.html` en el payload. S2 sigue
  intacto.

## Fase 3 — habilitar `s03` en el bot de Telegram (sin publicar)
- El usuario pidió continuar hacia `/publicar s03`. **Bloqueo detectado antes de
  actuar**: `execution/telegram_publicar.py` y la directiva tenían un
  vocabulario cerrado con sólo `s02`; `/publicar s03` habría sido rechazado con
  código 2. Preguntado el usuario, eligió **habilitar s03 en el bot**.
- `execution/telegram_publicar.py`: nueva entrada `s03` → web_dir SEMANA_03,
  repo `cero97-ctrl/cuestionarios-ciberseguridad-s03`, etiqueta propia. Los
  mensajes de uso y el regex del puente legado derivan ahora de un solo
  vocabulario (`CURSOS_ADMITIDOS` / `_CURSOS_REGEX`), para que añadir un curso
  no requiera tocar tres sitios. El curso ya formaba parte del HMAC
  `chat|curso|nonce`, así que un token de s02 no confirma s03.
- `directives/telegram_publicar_cuestionario.yaml` v3.3.0: comandos genéricos
  `/publicar|/confirmar|/ocultar <curso>` con `cursos: [s02, s03]`, nueva entrada
  en `allowed_courses` y casos límite generalizados. `flujo_telegram.py`: texto
  de `/help` actualizado.
- `execution/test_telegram_publicar.py`: 5 pruebas nuevas (preparar s03, token
  s03 ≠ s02 y rechazo cruzado, ocultar s03 sin push, puente legado s03,
  coherencia directiva↔código). Total 30/30; `test_publicar_cuestionario.py`
  68/68; `py_compile` OK.
- End-to-end real con la config de `telegram_gateway.yaml`: `despachar(...
  "/publicar s03")` → `code: 0`, `publicado: false`, exactamente los 4
  `*_alumno.html`. El token de esa prueba se generó con un secreto falso: el
  válido sólo lo emite el bot con el secreto real de `.env`.
- El servicio `telegram_gateway.service` estaba corriendo desde las 06:41 con
  el módulo viejo en memoria. Reiniciado sin sudo (corre como `cero`,
  `Restart=always`): nuevo PID 80088 a las 12:03:38, posterior a los cambios.
  Ya acepta `s03`.

## Fase 4 — prueba end-to-end desde Telegram (usuario)
- El usuario reportó «prueba exitosa con S03 desde Telegram». Verificado contra
  el estado remoto, no sólo por su mensaje:
  - `.tmp/session_log_publicar-cuestionario-20261129-120740.jsonl`:
    `push: true`, `status: ok` (publicación).
  - `.tmp/session_log_publicar-cuestionario-20261129-120907.jsonl`:
    `push: false`, `status: ok` (cambio de visibilidad sin subir contenido).
  - Estado actual de `cero97-ctrl/cuestionarios-ciberseguridad-s03`:
    `private: true`, `has_pages: false`, contenido ya subido. Es el estado
    «oculto» documentado: las 4 URLs responden 404 y el índice todavía responde
    200 por caché del CDN (`max-age=600`, `expires 16:18Z`), el mismo retardo
    ya visto en S2. S2 quedó igual (`private`, 404).
- Barrera anti-fuga verificada **en el repo remoto**: el árbol contiene sólo
  `.nojekyll`, `index.html` y los 4 `*_alumno.html`; ningún docente, clave,
  fuente ni nombre/cédula. Los 4 HTML remotos no tienen `const CLAVE`,
  `**Answer:**` ni `Modo docente`, y sí tienen `id="siguiente"` y
  `const ENTREGA_URL`. Los 4 hashes remotos son byte-idénticos a los locales.

## Fase 5 — S03 queda oculto; S02 intacto para mañana
- Decisión del usuario: **dejar S03 oculto**. No se hace nada para volverlo
  público. Estado actual: repo privado, Pages apagado, 404 en las 4 URLs.
- Verificación de que todo lo hecho con S03 NO afectó a S02:
  - `cero97-ctrl/cuestionarios-ciberseguridad-s02`: `private: true`,
    `has_pages: false`, `updated_at 2026-11-29T12:19:31Z` (08:19 local), anterior
    a los cambios de esta sesión (12:00+). Árbol remoto intacto: `.nojekyll`,
    `index.html` y los 4 `*_alumno.html`.
  - Los 4 HTML remotos de S02 son byte-idénticos a los locales; ningún fichero
    de `SEMANA_02` se modificó hoy después de las 12:00 y `git status` no muestra
    cambios de S02.
  - Los 4 Workers `s2*` responden `/salud` con `ok: true`, ventana abierta y
    11 inscritas. No se tocó `wrangler.jsonc` más que para AÑADIR los entornos
    `s3*`; los bloques `s02*` quedaron byte-idénticos.
  - Tras el reinicio del gateway, `despachar("/publicar s02")` sigue dando
    `code: 0`, `publicado: false` y los 4 archivos; el token de `s03` no sirve
    para `s02` (prueba `test_token_de_s03_no_confirma_s02`).
- Operación prevista para mañana (S02): el repo sigue oculto a propósito, igual
  que S03. Para aplicar el cuestionario hay que hacerlo visible con
  `/publicar s02` → `/confirmar s02 <token>` desde el celular, y al terminar
  `/ocultar s02`. El cambio de visibilidad tarda unos minutos en propagarse
  por el CDN de GitHub Pages (retardo ya documentado).

## Fase 6 — commit + push (autorizado por el usuario)
- El usuario autorizó «commit+push si consideras necesario». Se consideró
  necesario para no perder el trabajo: había 19 ficheros modificados y 14 nuevos.
- **No se usó `update_repo.sh`**: hace `git add -A` y habría arrastrado los dos
  untracked ajenos a esta sesión (`cursos/LABORATORIO_I_FISICA/practicas/web/`
  y `publicar_lab1_practicas_web.sh`), que el usuario pidió no tocar. Se hizo
  staging selectivo con rutas explícitas.
- Comprobación previa al push: `git fetch` + `git rev-list --left-right --count
  origin/master...HEAD` → `0 0`, sin divergencia, así que no hizo falta rebase
  ni `--force`.
- Antes de marcar se verificó que el repo es público y que no se filtraba
  contenido de control: los HTML, los solucionarios y el banco privado están
  gitignored (`cursos/*/evaluaciones/web/**`, `banco_preguntas.yaml`) y el
  `curso.yaml` añadido no contiene `enunciado`/`respuesta`. `PAQUETE_SEMANA_03`
  sigue el mismo patrón que el de S02.
- Commit `279b0ac` (33 ficheros, +1768/-46) pusheado a `origin/master`
  (`389a51f..279b0ac`). Tras el push quedan sin marcar SOLO los dos untracked
  de Laboratorio I.

## Pendientes
- Mañana: publicar S02 con doble confirmación y ocultarlo al terminar. S03 se
  queda oculto salvo orden nueva.
- Publicación futura: solo `*_alumno.html`, con `/publicar <curso>` →
  `/confirmar <curso> <token>`; `/ocultar` es de un paso. Sin autorización no
  publicar.
- Estado final: commit `279b0ac` ya en el remoto. Los dos untracked de
  Laboratorio I siguen intactos y sin marcar, a la espera de decisión del
  usuario.
