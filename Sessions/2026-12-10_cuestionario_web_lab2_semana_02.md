# 2026-12-10 — cuestionario_web_lab2_semana_02

## Tema
Elaborar el cuestionario web de la semana 02 de Laboratorio II de Física a partir
de `SEMANA_02/fuentes/PRACTICA_2_Cuestionario.md`, replicando el procedimiento de
CIBERSEGURIDAD SEMANA_03 (dividir en fuente+clave, justificaciones, Worker,
HTML secuencial y publicación en un repo de Pages por semana).

## Contexto
- El contenido ya existía en `SEMANA_02/` y se reutiliza; no se redacta un
  cuestionario nuevo (decisión del usuario 2026-12-09).
- La sesión anterior (`2026-12-09_reorganizar_web_lab2_semana_01.md`) dejó `web/`
  con layout por semana y anotó los pendientes de S02.
- Diagnóstico previo medido sobre la fuente: P3/P5/P8/P10 declaraban `**Respuesta:** A`
  con tres opciones marcadas ✓ en la explicación; P7 remitía a una figura
  inexistente; `agregar_justificaciones_web.py` fijaba `grupos: 4`.

## Decisiones (usuario)
1. P3/P5/P8/P10: **invertir el enunciado** a «¿cuál **no**…?» y poner la clave en
   D (la única ✗ en las cuatro) en vez de reescribir opciones y explicaciones.
2. Alcance **completo, como S03**: dividir + justificaciones + Worker + HTML +
   repo de Pages.
3. Presentación **secuencial** (una pregunta por pantalla).
4. Token del entorno nuevo: **derivarlo del `REPO_RESULTADOS`** del entorno
   (repo → entorno → genérico), sin duplicar el PAT en `.env`.
5. Publicar en un repo de Pages **nuevo** (`cero97-ctrl/cuestionarios-lab2-s02`),
   porque el publicador hace `push --force` y reutilizar `cuestionarios-lab2`
   borraría SEMANA_01.
6. Habilitar `/publicar lab2_s02` en el bot de Telegram (3 capas).
7. Añadir aviso de cabecera («cuestionario individual») y corregir dos erratas de
   P10 (`caida`→`caída`, `\text{M}\Omega`→`1\ \mathrm{M}\Omega`).
8. Ventana de prueba: **hoy 2026-12-10, 08:00–09:00 VET**, 1 h.

## Actividades

### F2 · Correcciones de código (la decisión vive en la capa 3, no en el chat)
- `execution/dividir_cuestionario.py`: nuevo `verificar_explicaciones()` dentro de
  `dividir()`. Regla: **si hay marcas ✓/✗, la clave debe ser el miembro único de uno
  de los dos conjuntos** (el de las ✓ para preguntas en positivo, el de las ✗ para
  preguntas negadas); si la clave es la única ✗ se exige además una negación
  explícita en el enunciado (`NEGACION`), porque el error espejo —positivo con sólo
  D ✗ y clave D— también hay que cazarlo. Con `_enunciado()` para leer sólo el texto
  anterior a las opciones.
  - Verificado contra los 18 cuestionarios reales: los 15 sanos dan 0 problemas y
    los 3 rotos de CIBERSEGURIDAD S02 (rojo P4/P6, azul P4/P7/P8, legal P4/P7/P10)
    caen con la pregunta exacta. Es el defecto que habría costado 4 preguntas aquí.
  - `execution/test_dividir_cuestionario.py`: 8 aserciones nuevas (varias ✓, clave
    distinta, ✓/✗ en la misma letra, sin marcas, única ✗ con y sin negación, dos ✗,
    clave sin marca). **77/77**.
- `execution/agregar_justificaciones_web.py` + `flujo_agregar_justificaciones_web.py`:
  `--grupos N` y `grupos_de()` (explícito → el que declare la fuente → 4 histórico).
  Antes `actualizar_front(cabecera, items, 4)` ofrecía «Grupo 4» a un curso de 3 y
  el Worker respondía `grupo fuera de 1..3`.
  - `test_agregar_justificaciones_web.py`: **26/26**.
  - `directives/agregar_justificaciones_web.yaml` actualizada (contrato, outputs y
    edge case «El curso no tiene cuatro grupos»).
- `execution/token_resultados.py` (`variable_para_repo`) +
  `flujo_desplegar_worker_cuestionarios.py::_token_resultados(env, repo)`:
  precedencia `GITHUB_TOKEN_RESULTADOS_<ENTORNO>` → `..._<SUFIJO_DEL_REPO>` →
  genérico. Es lo que hace correcto `--env lab2_s2` archivando en
  `...-resultados-lab2` sin declarar `GITHUB_TOKEN_RESULTADOS_LAB2_S2`.
  - `test_desplegar_worker.py`: **29/29**.
- `flujo_desplegar_worker_cuestionarios.py::_leer_nomina`: acepta el export real de
  la universidad `24535276 GARCIA GARCIA, LUIS` (cédula+espacio, sin coma). El
  formato anterior sólo entendía TSV/CSV y la nómina de este curso se rechazaba
  («no tiene cédulas legibles»). Tests de los 5 formatos + nómina vacía.
- `execution/telegram_publicar.py` + `directives/telegram_publicar_cuestionario.yaml`
  (v3.4.0): `lab2_s02` en `CURSOS`/`allowed_courses`. `test_telegram_publicar.py`
  **72/72** (incluye el cruce directiva↔código).

### F1 · Contenido
- Original respaldado en `SEMANA_02/archivo/PRACTICA_2_Cuestionario_origen.md`
  (md5 idéntico al de partida, `c540e2e0…`).
- P3/P5/P8/P10: enunciado invertido con `**no**` y clave D. Opciones y
  explicaciones intactas (la ✓/✗ describe la verdad de cada afirmación, no la letra
  de la respuesta).
- P7: la primera línea («Observa el siguiente circuito esquemático…») se sustituye
  por el esquema en prosa (dos ramas en paralelo, detector entre nodos intermedios),
  porque `md_a_html` no soporta imágenes y el publicador sólo transporta `.html`.
- P10: `caida`→`caída` y `\text{M}\Omega`→`1\ \mathrm{M}\Omega`.
- Cabecera: `aviso` («Cuestionario individual. No se permite copiar ni compartir el
  contenido durante la prueba.») y `semana: 2` añadidos a mano al front matter, que
  el divisor no emite; documentado aquí porque una nueva división los perdería.

### F3/F4 · División y justificaciones
- `dividir_cuestionario.py --curso LABORATORIO_II_FISICA --grupos 3 --titulo
  "Determinación de una resistencia eléctrica — Práctica 2"`: 10 preguntas, 36
  normalizaciones, clave **A A D A D A A D A D**, `cargar_clave` coincide.
- `flujo_agregar_justificaciones_web.py --grupos 3`: `justificacion_items: [1..10]`
  y `grupos: 3` **conservado** en fuente y en `_respuestas.md` (antes salía 4).

### F5 · Worker
- `Proyectos/cuestionarios-worker/wrangler.jsonc`: `env.lab2_s2`
  (`cuestionarios-worker-lab2-s2`, `practica_2_cuestionario`, `GRUPOS: "3"`, mismo
  `REPO_RESULTADOS` de lab2 porque la ruta prefija el cuestionario).
  El primer intento falló en verde con `CUESTIONARIO_ID:
  lab_ii_fisica_cuestionario_s2`: el flujo deriva el ID del **slug del nombre de la
  fuente** y se negó a desplegar. Corregido a `practica_2_cuestionario`.
- Desplegado con ventana `2026-12-10T08:00:00-04:00` → `09:00:00-04:00`, nómina de 3
  cédulas y `--sin-auto-ocultar` (la fuente vive en `evaluaciones/web/`, gitignored:
  no hay nada que ocultar en `electronica`).
- `entrega_url` escrito en la fuente:
  `https://cuestionarios-worker-lab2-s2.cero-agents.workers.dev`.
- `/salud` antes de las 08:00: `{"ok":true,"ventana":{"abierta":false,"motivo":"todavía
  no empieza"},"inscritas":3}`.

### F6/F7 · HTML y publicación
- `presentacion: secuencial` añadido **después** del despliegue (lo exige
  `entrega_url`). `flujo_evaluacion_web.py` → `practica_2_cuestionario_{alumno,docente}.html`
  + `index.html` en `SEMANA_02/`.
- Select de grupo con exactamente 3 opciones (el `--grupos` funcionando de punta a
  punta).
- Regeneración **byte-idéntica** (md5 de los tres archivos) y `--check` del conversor
  1/1 ok.
- Barrera: `const CLAVE`, `**Answer:**`, `**Respuesta:**`, `Modo docente`,
  `Explanation:`/`Explicación` → **ausentes** en el HTML de alumno y en el payload.
- Publicado en `cero97-ctrl/cuestionarios-lab2-s02` (repo nuevo, creado por el
  publicador): primero `--visibilidad private` (404), y a las 08:00 `--visibilidad
  public` para la prueba de hoy. HTTP 200 en índice y en el alumno.
- Sonda `verificar_ventana_examen.py`: `/salud` 200, `abierta: true`, `inscritas: 3`,
  cédula ficticia `V-00000000` rechazada con 403 «cédula no inscrita» → la nómina se
  aplica y el intento de nadie se consume.

### F8 · Verificación
- Tests: `dividir` 77 · `justificaciones` 26 · `desplegar_worker` 29 · `telegram` 72 ·
  `md_a_html` 320 · `publicar_cuestionario` 68 · `flujo_acta` 21 · `npm test` del
  Worker verde.

### F9 · Vocabulario y config en caliente (petición del usuario tras la explicación)
El usuario pidió la «versión configurable en caliente» como trabajo aparte (no
parche de esta sesión). Motivación medida: el gateway es un proceso de vida
larga, `import` ejecuta `execution/telegram_publicar.py` una sola vez y las
constantes `CURSOS`/`REPOS` quedaban congeladas en memoria (además del regex
compilado `_CURSOS_REGEX`), así que añadir `lab2_s02` exigió `kill -TERM` al
servicio. Peor: el docstring de `chat_id_operador` prometía que la lista blanca
se resolvía «en el momento del aviso» y era falso —`config` se carga una vez en
`flujo_telegram.py::main` antes del `while True`—.

Cambio de contrato: **la directiva es la fuente única del vocabulario**; el
código sólo la interpreta y valida su forma.
- `execution/telegram_publicar.py`: fuera `CURSOS`/`REPOS`/`CURSOS_ADMITIDOS`/
  `REPOS_ADMITIDOS`/`DESTINOS_ADMITIDOS`/`_CURSOS_REGEX`. Entra
  `cargar_vocabulario()` con caché por `(ruta, mtime_ns, tamaño)`: relee
  `directives/telegram_publicar_cuestionario.yaml` (`allowed_courses`) y
  `directives/visibilidad_repo_telegram.yaml` (`repositorios`) en cada orden;
  un `stat()` barato si no cambió. Validadores puros `validar_cursos`,
  `validar_repositorios` y `vocabulario_de` (clave `[a-z0-9_]+`, repo
  `owner/nombre`, `web_dir` relativo sin `..`, colisión clave↔repo imposible).
  **Fallo cerrado con red**: YAML ilegible a mitad de ejecución → se conserva la
  última versión buena, `error` explica el motivo y `preparar()` lo adjunta como
  `Orden.aviso`, que `resumen_telegram()` imprime con `⚠️` (el comando funciona
  pero el operador sabe que puede no ver una clave recién añadida). Sin ninguna
  versión buena → código 5. El puente legado `reenviar_a_sesion` compila su
  regex desde el vocabulario cargado (ya no hay regex congelado).
- `flujo_telegram.py`: `load_config()` con la misma caché por mtime y
  `config_error()`; el bucle relee la config **cada ciclo** (lista blanca, mapa
  MCP, `poll_timeout` y ventana de confirmación en caliente) y registra el error
  en el journal una sola vez por cambio. La primera lectura del arranque sigue
  siendo fatal (sin config no hay gateway). `chat_id_operador()` ya cumple su
  docstring. `/help` arma su texto del vocabulario vigente. `_ocultar_repo`
  resuelve el registro en el momento del aviso.
- `flujo_visibilidad_repo.py::comprobar_configuracion` (`--check`): ya no
  coteja YAML↔código (no hay copia que diverja); verifica que `repositorios`
  pase `validar_repositorios` —la misma validación que aplicará el gateway— y
  que `gh` esté en PATH.
- Directivas: `telegram_publicar_cuestionario.yaml` **v3.5.0** (comentario de
  fuente única + contrato de campos sobre `allowed_courses`),
  `visibilidad_repo_telegram.yaml` **v1.4.0** (entrada de history y comentario
  de fuente única sobre `repositorios`), `telegram_gateway.yaml` **v1.4.0**
  (nota EN CALIENTE sobre `allowed_chat_ids`).
- Tests: `test_telegram_publicar.py` **77/77** (los dos cruces YAML↔código
  sustituidos por «la directiva real produce el vocabulario» + 5 nuevos:
  relectura al cambiar, YAML roto conserva la última buena y avisa (también en
  el `resumen_telegram`), código 5 sin versión buena, validadores de forma, y
  `load_config` del gateway en caliente con sus tres estados).
  `test_flujo_visibilidad_repo.py` **33 aserciones** (el test de divergencia
  inyectando `T.REPOS` pasa a detectar una clave en mayúsculas que
  `validar_directiva` sola NO caza pero el parser sí). `test_ventana_visibilidad`
  64/299 sin cambios. Smoke con directivas reales: `cargar_vocabulario()` da
  `s02/s03/lab2_s02 + electronica` sin error, segunda lectura devuelve el mismo
  objeto (caché), `/publicar lab2_s02` parsea con aviso vacío y
  `flujo_visibilidad_repo.py --check` → `{"status":"ok","code":0}`.
- Servicio reiniciado para cargar el código nuevo: `kill -TERM 48868` → systemd
  relevó a PID **56515** a las 09:30:01 («Reanudando desde update_id
  617387238», 0 tracebacks en el journal). **A partir de ahora añadir una clave
  a las directivas NO requiere reinicio**: el siguiente comando la ve.

### F10 · Pruebas de Telegram en vivo (ciclo completo, con F9 ejercitado)
El usuario ejecutó el ciclo desde su celular; verificación del lado servidor:
- **09:45** `/ocultar lab2_s02` → journal `update 617387238 -> ocultar code=0`;
  GitHub `PRIVATE`; API Pages 404 (sitio deshabilitado); alumno 404.
  **Matiz de caché medido**: el índice siguió en 200 con `x-cache: HIT,
  age: 273, cache-control: max-age=600` — copia del CDN de Pages, no el sitio
  vivo. A los ~6 min caducó sola (`404, x-cache: MISS, age: 0`, el origen
  responde directo). Regla para el futuro: tras conmutar visibilidad, el
  origen manda de inmediato pero la URL puede seguir dando 200 hasta 10 min; juzgar
  por `gh repo view` + API Pages, no por el HTTP.
- **09:58** `/publicar lab2_s02` → `preparar code=0` (dry-run + barrera).
  **09:59** `/confirmar lab2_s02 <token>` → `confirmar code=0` a las 10:00:15
  (32 s con push y conmutación); GitHub `PUBLIC`; índice y alumno 200.
  `pushedAt` sin cambio es lo esperado: el HTML no cambió desde la mañana y el
  comando sólo conmuta visibilidad.
- **Contenido servido** (medido sobre el HTML que responde la URL, no el
  local): las 6 marcas de fuga ausentes; título presente; select con
  exactamente Grupo 1/2/3; `entrega_url` del Worker `cuestionarios-worker-lab2-s2`.
- **F9 en vivo**: los tres comandos resolvieron `lab2_s02` desde la directiva
  YAML, sin reinicio. El CLI de la capa 3 (`execution/telegram_publicar.py
  --chat-id … --texto …`) también quedó probado por la ruta directa.
- **Cierre** (petición del usuario, ~10:07): `/ocultar lab2_s02` por el CLI
  oficial → `code=0, visibilidad private, pages_visible false`; GitHub
  `PRIVATE`. La URL del alumno tardó más que el índice en converger: el CDN
  revalidó la entrada en caché (`age` 577→586→597, `hits: 1`) y expiró sola —
  sonda cada 60 s: intento 1 `200 age 597`, intento 2 **`404 MISS age 0`**
  (~15 min tras el ocultar). Índice 404 de origen desde el primer MISS.
  Estado final verificado: **ambas URLs 404 en el origen**.

## Pendientes
- ~~**Reiniciar `telegram_gateway.service`**~~ **HECHO dos veces**: 09:11
  (para `lab2_s02` con el código de F2) y 09:30 (PID 56515, para el código en
  caliente de F9). Desde F9 el reinicio ya **no** hace falta para añadir claves:
  bastan las directivas. `/estado` **no** aplica a cuestionarios (solo a repos
  con interruptor): para un curso el estado se lee con la URL (200/404).
- ~~**Pruebas de Telegram pendientes**~~ **HECHAS (F10)**: ciclo completo
  `/ocultar` → `/publicar` → `/confirmar` verificado en journal, GitHub y HTTP
  (incluida la caché del CDN: el origen manda de inmediato, la URL puede
  seguir dando 200 hasta ~10 min). `/ocultar` de un curso pasa por
  `flujo_publicar_cuestionario.py --visibilidad private` **sin** `--push`.
- ~~**Tras la prueba de hoy: /ocultar**~~ **HECHO**: cierre por el CLI oficial
  (`code=0`, PRIVATE, `pages_visible false`); verificación post-caché en
  background. Estado final de la URL: 404.
- **Datos de higiene para el estudio del usuario** (aplazado por decisión suya,
  ligado al pendiente del token del bot): el journal también registra el texto
  completo de los comandos, incluido el **token de `/confirmar` en claro**
  (medido: `update 617387240`); radio menor (caduca a 900 s y ese nonce ya se
  consumió), pero es la misma familia de fuga.
- **Token del bot en claro en el journal — DECISIÓN del usuario (2026-12-10):
  dejarlo así por ahora; lo va a estudiar él mismo.** No implementar nada sin
  que lo pida. Hallazgo y mediciones (para no re-investigar):
  - Fuente: `execution/telegram_api.py:55,76` imprimen `str()` de la excepción
    de `requests`, que incluye la URL completa `…/bot<TOKEN>/getUpdates`.
  - Alcance medido: **2 078 líneas** con el patrón en el journal de este
    servicio (y 2 078 en el journal global: no hay otra fuente), desde
    2026-12-04; las ráfagas de 3 líneas/segundo son bucles de reintento en
    cortes de red.
  - Persistencia: `/var/log/journal` existe (`Storage=auto`) → sobrevive
    reinicios. Legible sin root por el grupo `adm` (cero está en él); `.env`
    en cambio está en 600, así que el journal es la superficie más ancha.
  - Doble uso: `TELEGRAM_PUBLISH_SECRET` NO está definido → la clave HMAC de
    los `/confirmar` es el propio token del bot; rotarlo invalida tokens en
    vuelo (caducan a 900 s, impacto real nulo ahora).
  - Hermano de la misma familia: `.groq_api_key` en **664** (legible por
    cualquier usuario local); es legacy (solo rama `groq` con VPN), pero sigue
    siendo un secreto.
  - Remedio propuesto y aplazado (el usuario decidirá tras estudiar):
    (1) redacción en la fuente —función pura `redactar()` en `telegram_api.py`
    + test sin red; cubre a todos los llamantes—; (2) rotar el token en BotFather
    (`/revoke`, acción del usuario) + definir `TELEGRAM_PUBLISH_SECRET` +
    `chmod 600 .groq_api_key`; (3) limpiar el journal NO recomendada como
    primera opción: journald no borra líneas selectas y vaciarlo todo requiere
    sudo del usuario; si se rota (2), las 2 078 líneas pasan a valer nada.
- **Comprobación programada**: automation `aut_25fdfaa1a001Tx9QqqzR4Riter` a las
  09:01 VET del 2026-12-10 verifica el cierre de la ventana (`/salud` →
  `abierta:false, motivo 'ya terminó'` y `verificar_ventana_examen.py` → código 2,
  que es el resultado correcto) y reporta si hay entregas reales.
- Tras la prueba de hoy: `/ocultar lab2_s02` (o `flujo_publicar_cuestionario.py
  --visibilidad private`) para devolver la URL a 404.
- **Ventana real del examen**: la de hoy (08:00–09:00) es de prueba. Las fechas son
  secretos `VENTANA_INICIO`/`VENTANA_FIN`: se reajustan con
  `wrangler secret put` sin redesplegar (el flujo no tiene aún un flag para
  cambiarlas solas).
- **CIBERSEGURIDAD S02**: el mismo defecto de multi-respuesta está publicado en
  `ROL_ROJO` (P4, P6), `ROL_AZUL` (P4, P7, P8) y `ROL_LEGAL` (P4, P7, P10). Ya se
  calificó con esa clave, así que **no se reescribe**; queda registrado y el nuevo
  `verificar_explicaciones()` impedirá que vuelva a colarse en una división nueva.
- Siguen sin tocar los 2 untracked intencionales de Lab I
  (`cursos/LABORATORIO_I_FISICA/practicas/web/`, `publicar_lab1_practicas_web.sh`):
  por eso el cierre se hizo con `git add <rutas>` + `git push`, nunca
  `update_repo.sh`.
