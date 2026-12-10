# 2026-12-10 — trabajo_curso_laboratorio_i_fisica

## Tema
Cuestionario web de la SEMANA_05 de Laboratorio I de Física (flujo completo
como Lab II S02: dividir → justificaciones → Worker → HTML → publicación →
Telegram), con el material guardado bajo `cursos/LABORATORIO_I_FISICA/evaluaciones/web/SEMANA_05/`.

## Contexto
- La fuente canónica ya existence: `SEMANA_5/fuentes/PRACTICA_5_Cuestionario.md`
  (colocada por el usuario el 2026-12-10 12:14), «Incerteza Experimental
  Cuestionario», 10 preguntas con `**Respuesta:**`, `**Pista:**` y
  `**Explicación:**` con marcas ✓/✗, sin front matter.
- Diagnóstico de la fuente: **P3/P5/P7/P10 son multi-respuesta** (clave
  «A… / B…», ✓ en A y B). Toda la cadena es de respuesta única: el parser de
  `dividir_cuestionario.py` conserva una letra, `verificar_explicaciones()`
  (construido esa mañana) rechaza ese caso y el HTML/Worker califican una
  respuesta. La fuente tal cual da código 3 en 4 preguntas.
- Las otras 6 (P1/P2/P4/P6/P8/P9) pasan el verificador: clave única ✓.
- **Las 10 claves son A** (degenerada) → el barajado determinista
  (`barajar_cuestionario.py --max-repeticiones`) es el remedio ya probado.
- Lab I ya tiene infraestructura de noviembre: Worker `env.lab1`
  (`lab_i_fisica_cuestionario`, GRUPOS 2, resultados en
  `cuestionarios-resultados-lab1`), repo Pages `cuestionarios-lab1` y material
  plano del examen del 26-nov en la raíz de `evaluaciones/web/`.
- Nómina: 2 estudiantes (`nomina_lab_I_fisica.csv`, formato cédula+espacio que
  `_leer_nomina` ya acepta). Curso: 10 semanas, 2 grupos.
- `evaluaciones/web/**` está gitignored: la convención de carpetas vive en
  disco y en bitácoras.

## Decisiones (usuario)
1. Alcance: **flujo completo F0–F8** como Lab II S02.
2. Multi-respuesta: **opción (a)** — el agente reformula las 4 preguntas a
   respuesta única y el usuario aprueba cada reformulación.
3. Renombrar `SEMANA_5` → **`SEMANA_05`** (patrón Lab II, con cero) y usar su
   `fuentes/` como ubicación del material.
4. Material plano de noviembre en la raíz de `evaluaciones/web/`: **decidido —
   mover a subcarpeta** (`archivo_noviembre/`, decisión del usuario
   2026-12-10 tras la explicación).
5. Repo de Pages: **nuevo `cuestionarios-lab1-s05`** (reutilizar
   `cuestionarios-lab1` pisaría la página de noviembre con `push --force`).

## Actividades
- **F0 · Instalación de la carpeta canónica**: `SEMANA_5` → `SEMANA_05`
  (nada en el repo referenciaba el nombre viejo); `archivo/` creada; respaldo
  byte-idéntico `PRACTICA_5_Cuestionario_origen.md` (md5 `530f7361c5dfd72e630564c7cdcd70de`
  en ambos ficheros).
- Lectura completa de P3/P5/P7/P10 y diseño de reformulaciones (pendientes de
  aprobación del usuario). Hallazgo en **P5**: la opción C («comprobar la
  ausencia de burbujas») está marcada ✗ pero su propia explicación la sostiene
  como medida necesaria —posible defecto de la fuente, decisión pedagógica del
  usuario.
- **Ítem 4 ejecutado**: `index.html`, `lab_i_fisica_cuestionario_{alumno,docente}.html`
  y `fuentes/` movidos a `evaluaciones/web/archivo_noviembre/`. Impacto
  verificado: nada en código/directivas referencia esas rutas como tales
  (`wrangler.jsonc` usa `lab_i_fisica_cuestionario` como CUESTIONARIO_ID, no
  como ruta); los patrones por defecto de `flujo_evaluacion_web.py`
  (`SEMANA_*/fuentes/*.md` y `web/fuentes/*.md`) dejan de captar la fuente de
  noviembre — deseado, ese examen ya ocurrió. Si el flujo del acta
  (`flujo_acta_cuestionario.py --fuente`) se re-ejecuta algún día, su fuente
  ahora vive en `archivo_noviembre/fuentes/`.
- **F1 · Reformulaciones aprobadas** (usuario 2026-12-10: «Aprueba P3, P7 y
  P10 tal cual, y la P5 en su forma recomendada»): P3/P7/P10 consolidadas en
  3 opciones con clave única ✓=A; P5 con enunciado negativo («**no** es
  necesaria»), marcas A✓B✓C✓D✗ y clave D — la C quedó ✓ porque su propia
  explicación la sostiene como medida necesaria (defecto de la fuente
  corregido). Verificado: `NEGACION` del verificador casa con `**no** es`.
- **F2 · División**: `dividir_cuestionario.py --curso LABORATORIO_I_FISICA
  --grupos 2 --titulo "Volumen de un sólido por dos métodos — Práctica 5"`
  (título oficial del descriptor, semana 5). 35 normalizaciones, 10
  preguntas, clave **A A A A D A A A A A**; `cargar_clave` de vuelta
  coincide; fuente sin fugas (0 marcas `Answer:/Respuesta:/✓/✗`).
  Front matter añadido a mano: `aviso` (texto de Lab II S02) y `semana: 5`.
- **F4 · Barajado** (heurística de claves degeneradas: 9/10 en A):
  `barajar_cuestionario.py --canonico ..._respuestas.md --fuente ...md
  --max-repeticiones 3` → semilla `PRACTICA_5_Cuestionario_respuestas#2`,
  clave **C C A D B D C B A A** (máx 3 repeticiones, reparto A3 B2 C3 D2).
  Pareja alineada verificada: opciones idénticas fuente/respuestas, ✓/✗
  remapeadas coherentes con la nueva clave (P5 conserva su ✗ única = B bajo
  enunciado negativo), front matter conservado.
- **F3 · Justificaciones**: `flujo_agregar_justificaciones_web.py --fuente
  ... --grupos 2` → `justificacion_items: [1..10]`, 10 bloques
  `**Justificación:**` en fuente y respuestas, instrucción por defecto (la
  misma de Lab II), `grupos: 2` conservado.
- **F5 · Worker (desplegado y sondado)**: entorno `lab1_s5` añadido a
  `wrangler.jsonc` (`cuestionarios-worker-lab1-s5`, `CUESTIONARIO_ID:
  practica_5_cuestionario` —el slug que el flujo deriva y exige—, GRUPOS 2,
  `REPO_RESULTADOS` compartido con lab1 porque la ruta prefija el
  cuestionario). Desplegado con ventana de **prueba** `17:00Z–18:00Z`
  (13:00–14:00 VET), nómina de 2 y `--sin-auto-ocultar` (una ventana de
  prueba no debe programar el cierre real del repo). Verificado: `/salud` →
  `{"ok":true,"abierta":true,"inscritas":2}`; sonda
  `verificar_ventana_examen.py` → **TODO OK**, exit 0 («ventana ABIERTA y
  nómina aplicada 2/2»); `entrega_url` escrito en la fuente (línea 9).
  - **Bug consumado y corregido**: `flujo_desplegar_worker_cuestionarios.py`
    aún consumía `telegram_publicar.REPOS` (constante eliminada en F9 de la
    sesión de la mañana) → `AttributeError` con `--check`. El grep de
    consumidores cubría imports y `T.REPOS`, pero no el acceso por atributo.
    Corregido a `cargar_vocabulario()["repos"]` + mensaje que nombra la
    directiva; regresión añadida (`test_auto_ocultar_usa_vocabulario_caliente`,
    estilo texto-fuente del fichero): **31/31**. Lección: al eliminar un
    símbolo, buscar también `<módulo>.<símbolo>`.
  - La propia regresión se cazó a sí misma la primera corrida: el comentario
    del fix contenía el literal `telegram_publicar.REPOS` (misma familia que
    el falso positivo `extbf` de `.agent/python.md`). Comentario reformulado.
- **Decisión 1 matizada (registrada)**: publicar desde Telegram conmuta la
  visibilidad de Pages pero NO toca los secretos `VENTANA_INICIO/FIN` del
  Worker. Procedimiento del día del examen acordado: el usuario comunica la
  hora de inicio → se relanza el despliegue con `--inicio X --fin X+60min
  --auto-ocultar electronica` (fija secretos y programa el cierre automático)
  → el usuario `/publicar lab1_s05` + `/confirmar`. Candidato a feature
  futura: que `/confirmar` fije la ventana (flujo de publicación → API de
  Cloudflare); NO implementado (toca calificación en ventana de examen).
- **F6 · HTML**: `presentacion: secuencial` añadido tras el despliegue
  (como Lab II S02, exige `entrega_url`). `flujo_evaluacion_web.py` →
  `practica_5_cuestionario_{alumno,docente}.html` + `index.html` en
  `SEMANA_05/`. Barrera sobre el alumno: 7 marcas ausentes (`const CLAVE`,
  `**Answer:**`, `**Respuesta:**`, `Modo docente`, `Explanation:`,
  `Explicación`, nombre del archivo de respuestas). Select con exactamente
  Grupo 1/2. Módulo de entrega presente. Regeneración **byte-idéntica**
  (md5 `b9e1edd4…`/`dfe90beb…`/`f292cbcb…` antes y después).
- **F7 · Publicación**: repo nuevo `cero97-ctrl/cuestionarios-lab1-s05`
  creado por el publicador con `--push --visibilidad private`: contenido
  `.nojekyll` + `index.html` propio + **solo** `practica_5_cuestionario_alumno.html`
  (docente excluido); HTTP **404** hasta el flip del día del examen.
  (`--dry-run` sin `--push` sobre repo inexistente da 404 de gh: la creación
  vive en la ruta con `--push`.)
- **F8 · Telegram**: clave `lab1_s05` añadida a `allowed_courses`
  (web_dir `SEMANA_05`, repo `cuestionarios-lab1-s05`, label «Lab I de Física
  SEMANA_05 (2 grupos)»). Probado por el CLI oficial (ruta directa del
  gateway): `/publicar lab1_s05` → `code=0`, payload alumno con sha256
  idéntico al publicado, etiqueta correcta. Con el vocabulario en caliente
  (F9 de la sesión mañana) el servicio vigente lo ve **sin reinicio**.
- **Ciclo Telegram probado en vivo (usuario, 13:24–13:29 VET)** — con el
  gateway arrancado a las 11:36 tras reinicio de máquina (offset persistido
  `617387241`, DNS no listo en los 2 primeros ciclos, sin errores desde):
  - `/publicar lab1_s05` → `preparar code=0` en 1 s; `/confirmar … <token>`
    → `confirmar code=0` en 48 s; GitHub PUBLIC; sha256 del alumno servido ==
    `b887195b…` == payload publicado (integridad ponta a punta); barrera sobre
    el cuerpo servido limpia; índice enlaza solo al alumno.
  - **El error tipográfico quedó como validación del vocabulario cerrado**:
    `/ocultar lab_s05` (sin el `1`) → `rechazada code=2` sin ejecutar nada;
    `/ocultar lab1_s05` correcto → `code=0` en 3 s, GitHub PRIVATE.
  - HTTP: mismas URLs en 200 por caché CDN tras ambos flips (mismo patrón que
    Lab II: origen manda, copias vivas hasta `max-age=600`); sonda en
    background: **convergió a 404 en el intento 9 (~8 min)** — índice
    primero, alumno después. Ciclo completo del curso cerrado.

## Pendientes
- **Día del examen**: comunicar la hora de inicio → relanzar despliegue con
  `--inicio/--fin` (X+60 min) y `--auto-ocultar electronica` → publicar por
  Telegram (`/publicar lab1_s05` + `/confirmar`). La ventana de prueba vence
  18:00Z (14:00 VET); para reajustarla sin redesplegar: `wrangler secret put`.
- ~~Prueba del ciclo Telegram~~ **HECHA (13:24–13:29 VET)**: publicar,
  confirmar, ocultar (y el rechazo `code=2` del typo como validación extra).
  Repo vuelve a PRIVATE/404; sonda de convergencia de caché corriendo.
- Candidato a feature (futuro, no ahora): `/confirmar` fijando la ventana del
  Worker automáticamente.
- De la sesión anterior (no bloquea): estudio del usuario sobre secretos en el
  journal (bitácora `2026-12-10_cuestionario_web_lab2_semana_02.md`).
