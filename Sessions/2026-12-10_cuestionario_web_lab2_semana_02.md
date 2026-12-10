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

## Pendientes
- **Reiniciar `telegram_gateway.service`** (`sudo ./manage_bot.sh`) para que
  `/publicar lab2_s02` y `/ocultar lab2_s02` estén activos: el servicio corre desde
  el repo y no recarga `CURSOS` solo. Medido: el proceso arrancó a las 05:56 y
  `execution/telegram_publicar.py` se modificó a las 07:44, así que el código
  cargado en memoria es el de `HEAD~1`; ejecutarlo contra el `lab2_s02` actual
  devuelve código 2 «destino 'lab2_s02' no permitido; disponibles: s02, s03,
  electronica». Con el código nuevo el mismo comando parsea ok y el chat está en
  la lista blanca. `/estado` **no** aplica a cuestionarios (solo a repos con
  interruptor): para un curso el estado se lee con la URL (200/404).
- **Pruebas de Telegram pendientes** (tras reiniciar): `/publicar lab2_s02` →
  token de 900 s → `/confirmar lab2_s02 <token>` → `/ocultar lab2_s02` →
  re-publicar. `/ocultar` de un curso pasa por `flujo_publicar_cuestionario.py
  --visibilidad private` **sin** `--push` (solo visibilidad, no sube contenido);
  el token es HMAC con `TELEGRAM_PUBLISH_SECRET`/token del bot, así que sobrevive
  al reinicio.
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
