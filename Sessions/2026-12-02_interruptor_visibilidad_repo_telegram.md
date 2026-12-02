# 2026-12-02 — interruptor visibilidad repo telegram

## Tema
Interruptor de visibilidad del repositorio principal (`public` ↔ `private`) accionable
desde el bot de Telegram, con el mismo patrón de comando fijo y doble confirmación que
ya usan los cuestionarios.

## Contexto
- El bot ya publica y oculta los cuestionarios SEMANA_02 y SEMANA_03 con `/publicar`,
  `/confirmar` y `/ocultar`, y desde 2026-11-28 lo hace en modo directo: el servicio
  `telegram_gateway.service` ejecuta la orden sin necesitar una sesión de OpenCode.
- Faltaba el mismo interruptor para el repo ELECTRONICA. La primitiva REST ya existía y
  estaba probada (`execution/publicar_github.py::cambiar_visibilidad`), usada por los
  publicadores de cuestionarios y del material de Sara.
- El repo es público y **no tiene GitHub Pages** (404 verificado en la sesión anterior),
  así que ocultarlo no rompe ninguna página servida.

## Decisiones (usuario)
1. Solo el repo `electronica`; no se abre el registro a otros repositorios por ahora.
2. Misma sintaxis que los cuestionarios: `/publicar`, `/confirmar`, `/ocultar`, más
   `/estado` (solo lectura). No se inventa un `/visibilidad` aparte.
3. La barrera **bloquea** de verdad cuando la comprobación de secretos falla; no se
   limita a avisar.
4. Se mantiene como **aviso** (no bloqueo) el hallazgo de nombres sensibles en el
   historial, incluido el `.env` descrito abajo: convertirlo en bloqueo impediría
   publicar el repo para siempre hasta reescribir la historia, y eso es una decisión
   aparte.
5. **Uso previsto (aclarado por el usuario al cerrar la sesión):** el repo ELECTRONICA
   es **público por defecto** y se oculta **solo durante la ventana de presentación de
   los cuestionarios** (~60 minutos), volviendo a público al terminar. Es una clausura
   temporal que se repite en cada examen, no un modo de operación permanente. De ahí se
   sigue que la barrera histórica sea aviso: un bloqueo dejaría el repo sin forma de
   volver a público tras la ventana.
6. **Las 4 credenciales expuestas en el histórico se dejan tal cual** (decisión explícita
   del usuario, 2026-12-02): no se rotan y no se reescribe la historia. Es un riesgo
   aceptado, no un pendiente olvidado; rotar o `git filter-repo` son irreversibles y no
   se ejecutan sin autorización suya.
7. **Primera ventana real: lunes 2026-12-07** (dicho por el usuario al cerrar la sesión).
   El repo no tiene calendario de presentaciones —`curso.yaml` solo guarda la fecha de
   inicio del curso— así que la fecha no se podía derivar: es un dato suyo. Se programa
   un aviso a las **06:30** de ese día; la hora no la dio, se eligió temprano para que
   llegue antes de cualquier sesión y se puede mover con una frase.
   - El aviso es un `automation` del harness (`aut_2376491c9001V7r5jYT0kPEdGB`) con
     acción **shell**: llama a `execution/telegram_api.send_message` con
     `parse_mode=None`. Determinista y sin modelo: no consume créditos de OpenRouter.
   - Dependencia declarada: si el equipo/opencode está apagado a esa hora, el job se
     ejecuta tarde al arrancar (no se pierde, pero puede llegar después del inicio). El
     recordatorio de re-publicar del propio gateway no depende de esto.
   - Se envió un mensaje de **prueba** por el mismo camino para no descubrir el lunes que
     el envío no funcionaba.

## Actividades
- Capa 3 pura nueva `execution/visibilidad_repo.py::evaluar_barrera`: recibe las tres
  mediciones (secretos, cédulas, histórico) y devuelve `permitido`, `motivos` y `avisos`.
  Bloquea con secreto en fichero trackeado (`fallo`) y con medición no verificada
  (fail-closed); avisa por secretos latentes, patrones de cédula e histórico. Nunca
  devuelve el valor de un secreto, solo ruta y línea.
- Capa 2 nueva `flujo_visibilidad_repo.py`: valida la directiva, resuelve el repo desde
  la lista blanca, mide con `auditar_repo.comprobar_secretos`, `git grep -lE
  'V-[0-9]{7,9}'` y `git log --all --diff-filter=A`, delega el veredicto en la función
  pura y el cambio en `publicar_github`. Acciones: `estado`, `preparar`, `publicar`,
  `ocultar`; códigos 0/2/3/4/5. `--check` coteja que el YAML y `telegram_publicar.REPOS`
  declaren los mismos repos.
- Capa 3 existente `execution/telegram_publicar.py`: registro `REPOS` (clave
  `electronica`), rama `_preparar_repo`, acción `estado`, `comando_visibilidad` y
  `_resumen_repo`. El token HMAC es el mismo (`chat|clave|nonce`, ventana 900 s), así que
  un token de `s02`/`s03` no confirma `electronica` ni al revés.
- `execution/publicar_github.py`: se añade `estado_repo()`, que lee visibilidad y último
  push en una sola llamada `gh api ... | @tsv` para que no haya dos lecturas que
  discrepen.
- Capa 1 nueva `directives/visibilidad_repo_telegram.yaml` (v1.0.0) y
  `directives/telegram_gateway.yaml` a v1.3.0 con el bloque `visibilidad_repo`.
  `flujo_telegram.py` reconoce `/estado ` y construye el `/help` desde los registros.
- Pruebas sin red: `execution/test_visibilidad_repo.py` (48 aserciones),
  `execution/test_flujo_visibilidad_repo.py` (32 aserciones) y
  `execution/test_telegram_publicar.py` ampliado a 47 pruebas.
- Diagrama ISO 5807 en dos secciones: `docs/AGENTE_IA/visibilidad_repo_flujo.{tex,pdf}`,
  5 páginas, 0 errores de LaTeX y 0 solapes.
- Verificación end-to-end de solo lectura: `/estado electronica` devuelve
  `public` y `2026-11-30T18:53:26Z`; `/publicar electronica` responde «ya está público;
  nada que hacer» y aun así enseña la exposición actual. No se cambió la visibilidad.
- `directives/visibilidad_repo_telegram.yaml` sube a v1.0.1 con el bloque
  `uso_previsto`: el ciclo `/ocultar` → exámenes → `/publicar` + `/confirmar` que se
  repite en cada ventana, por qué el aviso histórico no puede ser bloqueo, y qué **no**
  cubre la clausura (los repos de cuestionarios son aparte y el contenido de
  `cursos/*/evaluaciones/` no está en este repo).
- **Ventana con recordatorio** (`/ocultar electronica 60`), pedida por el usuario al
  cerrar la sesión. Capa 3 nueva `execution/ventana_visibilidad.py`: `minutos_de`
  (sólo dígitos ASCII, 1–1440), `crear`/`anotar`/`quitar`/`vencidas`/`debe_cancelar`
  puras, `mensaje_recordatorio` sin token, y persistencia atómica en
  `.tmp/visibilidad_ventanas.json` reutilizando `run_state.escribir_vista`.
  `telegram_publicar.ejecutar_orden` abre la ventana sólo si el ocultado salió bien y
  la cancela cuando un `/confirmar` deja el repo público; `flujo_telegram.py` la
  comprueba en cada ciclo de long polling (`avisar_ventanas_vencidas`), reintenta si
  el envío falla y no se descarta la ventana. Directiva a v1.1.0 con el bloque
  `ventana` y 5 edge cases nuevos.
  - Decisión de diseño: el aviso **no lleva token**. El token HMAC vive 900 s, así que
    uno emitido al ocultar habría caducado antes de los 60 min, y adelantarlo
    autorizaría una barrera que nadie corrió.
  - Decisión de alcance: `minutos` sólo en repositorios. `/ocultar s02 60` se rechaza
    con motivo explícito; aceptarlo y no programar nada sería peor que decir que no.
  - Pruebas: `execution/test_ventana_visibilidad.py` (96 aserciones, 23 pruebas) y
    `test_telegram_publicar.py` de 47 a 61 pruebas (66 tras el cierre de `/estado`).

### Cierre del círculo: `/estado` durante la ventana y mensajes en texto plano
- El usuario explicó la intención completa: ELECTRONICA es público por defecto y se oculta
  **sólo durante la presentación de los cuestionarios**, para que cada grupo consulte
  únicamente el material de su propio repositorio; al cerrar, vuelve a público. Con eso,
  la pregunta operativa que faltaba era «¿cuánto queda?».
- `/estado electronica` ahora adjunta la ventana anotada (`ventana_de` + `minutos_restantes`
  en capa 3) y responde «quedan N min» redondeando hacia arriba, o «Ventana cumplida: toca
  /publicar» si ya venció y el aviso aún no salió. El cálculo vive en la capa 3, no en el
  formateador.
- Defecto corregido de paso: todos los mensajes del interruptor se envían con
  `parse_mode=None`, pero traían `*negrita*` y comillas invertidas, que se veían literales.
  Pasan a texto plano. No se activa Markdown: los hallazgos de la barrera traen rutas con
  `_` y un carácter de entidad mal puesto tumba el mensaje entero.
- Verificado con un dry-run real: la barrera permite (0 bloqueos) y sólo avisa de 13
  ficheros con patrones de cédula y 3 nombres sensibles del histórico. Es decir, después
  del examen `/publicar` no se va a quedar bloqueado.
- ELECTRONICA **no** tiene GitHub Pages (`has_pages: false`), así que ocultarlo no rompe
  ningún sitio: sólo deja los enlaces en 404. Es lo que se busca.
- Al vencer, el gateway **relee la visibilidad** antes de avisar: si el repo ya es público
  (cambio desde la web de GitHub, que el bot no ve), descarta la ventana en vez de pedir
  algo ya hecho. Si la lectura falla, avisa igual — no verificar no puede volverse silencio
  sobre un repo oculto. `test_telegram_publicar.py` pasa a 68 pruebas.

### Servicio recargado y aviso de la primera ventana
- El gateway llevaba corriendo desde las 06:07 con el código anterior (los commits son
  de 11:08–11:21), así que **no conocía** `ventana_visibilidad`: un `/ocultar electronica 60`
  habría devuelto código 2 («sin argumentos adicionales») y el repo habría quedado público
  durante todo el examen. Reiniciado a las 11:27:59 (`systemctl restart`, autorizado por
  polkit sin `sudo`): PID 55226, `active (running)`, `NRestarts=0` y sin tracebacks, es
  decir el import nuevo cargó a la primera.
  - Antes del reinicio se hizo *preflight* con el intérprete exacto del servicio
    (`.venv/bin/python`, 3.12.3): importa `flujo_telegram`, `avisar_ventanas_vencidas` y
    `ventana_visibilidad` sin error. La unit usa `.venv`, no el conda `elect_env` de las
    shells de opencode; con `Restart=always` un fallo de import habría entrado en bucle.
- Aviso de la primera ventana (lunes 7 dic, 06:30) creado como automation del harness con
  acción shell; probado el mismo día de creación con un mensaje real al chat.
- Nota operativa: `./manage_bot.sh restart` **no** existe como tal — el script abre un menú
  interactivo e ignora los argumentos. El comando correcto es
  `systemctl restart telegram_gateway.service`.

### Hallazgo de seguridad (no causado por esta sesión)
- `git log --all` conserva un `.env` con credenciales reales (`GOOGLE_API_KEY`,
  `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `GITHUB_TOKEN`), añadido en `6333d32`/`98730c8`
  y borrado en `acdb783`. Está en `origin/master` y el repo ha sido público, así que esas
  claves **deben rotarse**; borrar el fichero no las saca de la historia.
- La barrera lo reporta como aviso («nombres sensibles que estuvieron en el histórico»).
- La medición de cédulas detecta 11 ficheros trackeados con patrones, entre ellos
  bitácoras de `Sessions/` y documentación del Worker. Son avisos, no bloqueos; limpiarlos
  es trabajo pendiente.

## Pendientes
- ~~Rotar las cuatro credenciales del histórico~~ — **descartado por el usuario
  (2026-12-02): se dejan tal cual**, sin rotación ni reescritura de historia. Queda como
  riesgo aceptado en la decisión 6; la barrera lo sigue mostrando en cada dry-run.
- Revisar los 11 ficheros con patrones de cédula y anonimizar o sustituir por fixtures
  cuando proceda. Se vuelven visibles en cada ventana pública, no solo al publicar.
- **Primera ventana real: lunes 2026-12-07** (dato del usuario). Objetivo de esa sesión:
  cerrar con `/ocultar electronica 60` y abrir con `/publicar` + `/confirmar`
  cronometrados, para medir cuánto tarda el ciclo completo y si el retraso del aviso
  (hasta el `poll_timeout`, ~30 s) es aceptable.
  - Comprobar antes de la sesión que el aviso de las 06:30 sigue `active`
    (`aut_2376491c9001V7r5jYT0kPEdGB`); si la sesión es a otra hora, moverlo.
  - Si ese lunes el repo aparece oculto y **no** llega el recordatorio, mirar primero
    `systemctl is-active telegram_gateway.service` y el contenido de
    `.tmp/visibilidad_ventanas.json`.
- Siguen abiertos los pendientes docentes del detector S02: veredicto en las 2 filas
  `indeterminada`, el estudiante del grupo 4/Legal sin entrega y la posible reentrega a
  los 3 del grupo 2.
- `cursos/LABORATORIO_I_FISICA/practicas/web/` y `publicar_lab1_practicas_web.sh`
  siguen sin trackear a propósito.
