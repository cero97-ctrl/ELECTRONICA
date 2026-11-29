# 2026-11-29 — cuestionario_web_secuencial_s02

## Tema
Presentación secuencial de las 10 preguntas en los cuatro cuestionarios web de
Ciberseguridad SEMANA_02, sin publicar el sitio.

## Contexto
- El sitio de `cero97-ctrl/cuestionarios-ciberseguridad-s02` quedó **oculto** el
  2026-11-28 tras la prueba del ciclo publicar → confirmar → ocultar desde
  Telegram (`private: true`, `has_pages: false`, HTTP 404). No hay orden nueva
  de publicación: nada de lo que se haga hoy debe alterar ese estado.
- Los cuatro HTML de alumno mostraban las 10 preguntas juntas. El usuario pidió
  presentarlas de una en una con un botón «Siguiente» hasta la pregunta 10.
- El contenido ya estaba corregido en sesiones anteriores (10 recuadros, rótulos
  de rol, `aviso`, instrucción canónica, sin referencias a repositorios), así
  que no se tocó ni una palabra de los enunciados: solo se cambió la forma de
  presentarlos y el `front matter` que activa el modo.
- Los Workers `_s2` ya estaban desplegados y la ventana está abierta; no se
  desplegó nada de nuevo.

## Decisiones (usuario)
1. El alcance es **solo la variante `alumno`**: la variante `docente` sigue
   mostrando las 10 preguntas juntas, con su clave, para uso privado.
2. «Siguiente» se habilita únicamente con **una opción marcada en la pregunta
   actual** y, cuando aplica, **justificación válida** (mínimo 40 caracteres).
   Las 10 preguntas de SEMANA_02 exigen justificación.
3. **No hay botón «Volver»**: la respuesta queda fijada al primer clic y no se
   puede cambiar. Al reabrir, el borrador devuelve al alumno a la pregunta en
   que iba.
4. No publicar. El sitio se mantiene oculto hasta una orden explícita nueva
   desde Telegram (`/publicar s02` → `/confirmar s02 <token>`).
5. No tocar `cursos/LABORATORIO_I_FISICA/practicas/web/` ni
   `publicar_lab1_practicas_web.sh` (trabajo ajeno, untracked).
6. Cero créditos OpenRouter: la revisión es determinista y privada, sin LLM.

## Actividades
- `execution/estado_sesion.py check` → `veredicto_global: ok`; se creó esta
  bitácora antes de tocar nada.
- Modo secuencial implementado en `execution/md_a_html.py` como opción por
  fuente (`presentacion: secuencial` en el `front matter`). Ausente = modo
  clásico; cualquier otro valor = código 3 antes de escribir HTML. El modo
  exige `entrega_url:` porque la navegación y el borrador con `actual` viven en
  la rama JS que solo se emite con entrega remota.
- CSS de impresión: `@media print` anula el `hidden`, así que el PDF en papel
  muestra las 10 preguntas juntas; botones y progreso no se imprimen.
- Borrador: `BORRADOR_VERSION_SECUENCIAL = BORRADOR_VERSION + 1` (2 vs 1) para
  que un borrador clásico no se aplique sobre una página que ahora empieza en
  la pregunta 1; guarda y restaura `actual`.
- `directives/evaluacion_web.yaml` → v1.1: contrato de `presentacion`,
  requisito de `entrega_url`, borrador v2, determinismo y 4 edge cases nuevos.
- `execution/test_md_a_html.py`: 317 aserciones, sin red, sin fallos. Fija una
  pregunta visible, `p2..p10` ocultas, botón solo en alumno/secuencial,
  deshabilitado sin respuesta y con justificación corta, habilitado con ambas,
  entrega revelada en la última, sin «Volver», docente sin navegación, valor
  inválido → código 3 sin sobrescribir el HTML bueno, mismos bytes al
  regenerar, y comprobación de los cuatro artefactos reales de SEMANA_02.
- `execution/harness_secuencial.js` (nuevo): ejecuta la JS generada con un DOM
  mínimo en `node`, sin navegador ni red; verifica 24 estados de la máquina
  (incluye fijado al primer clic, borrador v2 descartando el v1 y retoma de la
  pregunta 2). Lo invoca el test de Python; si no hay `node`, se omite con
  aviso.
- `flujo_evaluacion_web.py --check` sobre las cuatro fuentes `_S2`: 10/10
  preguntas, clave derivada de los hermanos `_respuestas.md`, `presentacion:
  secuencial`, `tiene_clave: true`, salidas alumno y docente resueltas. El
  emparejamiento es exacto: `ROL_*_CUESTIONARIO_S2_respuestas.md`; los archivos
  `_original_con_respuestas.md` que también están en la carpeta **no** se usan.
- Se añadió `presentacion: secuencial` al `front matter` de las cuatro fuentes
  `_S2` (AZUL, LEGAL, PURPURA, ROJO) y se regeneraron solo los ocho HTML de
  SEMANA_02 con `--variantes alumno,docente`.
- Verificación sobre los artefactos reales: cuatro `*_alumno.html` con 10
  secciones, una visible, 9 ocultas, `id="siguiente"` deshabilitado, entrega
  oculta, cero `const CLAVE`, cero `**Answer:**`, cero `Modo docente`, sin URLs
  nuevas fuera de MathJax y el Worker propio. Cuatro `*_docente.html` siguen
  con las 10 juntas, sin navegación y con su clave.
- Determinismo: SHA-256 de los cuatro `*_alumno.html` idéntico tras regenerar
  (`b7111dfd…`, `134dec43…`, `558f4c92…`, `c339da7e…`). `node --check` sobre la
  JS generada → 0. Máquina funcional → 24/24.
- `execution/test_publicar_cuestionario.py` → 55/55 aserciones OK (barrera
  anti-fuga intacta: solo `*_alumno.html` puede publicarse).

## Pendientes
- Hacer commit y push de los cambios versionados (`execution/md_a_html.py`,
  `execution/test_md_a_html.py`, `execution/harness_secuencial.js`,
  `directives/evaluacion_web.yaml`, esta bitácora) con `git add` explícito. Las
  fuentes y los HTML de `evaluaciones/web/` están gitignorados a propósito.
- Revisar los cuatro HTML en privado (ya pasaron las comprobaciones
  deterministas; falta el visto bueno visual del usuario si lo desea).
- **No publicar** hasta orden nueva desde Telegram. Si llega:
  `/publicar s02` (dry-run) → `/confirmar s02 <token>`; verificar HTTP 200,
  solo `*_alumno.html` y cero marcas de clave. `/ocultar s02` sigue siendo el
  interruptor de emergencia de un paso.
- Al cerrar: `python3 execution/bitacoras.py check`.
