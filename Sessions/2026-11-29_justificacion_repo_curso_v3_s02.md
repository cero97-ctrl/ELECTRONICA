# 2026-11-29 — justificacion_repo_curso_v3_s02

## Tema
Aclaración semántica de la justificación de SEMANA_02: el material de estudio
está en el **repositorio del curso**, mientras que los repositorios que el
`aviso` prohíbe consultar son los de los **estudiantes** (sus informes).

## Contexto
- La v2 (`ae2fb9a`) decía «conceptos señalados en el repositorio» y el sitio ya
  había pasado un ciclo publicar → confirmar → ocultar → publicar exitoso.
- El usuario explicó que en el repo del curso él coloca TODO el material que se
  repasa en clase, y que los repo de los alumnos son solo sus entregas. Por eso
  la frase anterior era ambigua: un estudiante podía leer «el repositorio» como
  el suyo.
- No hay cambio en enunciados, opciones ni clave: la huella del cuestionario
  sigue igual y los Workers `_s2` no requieren redespliegue.

## Decisiones (usuario)
1. Elevar la instrucción a v3: «...conceptos señalados en el repositorio del
   curso.»
2. Alinear el `aviso` del encabezado en las 4 fuentes: estudiar antes el material
   del repo del curso y NO consultar los repositorios donde guardan sus informes.
3. Ejecutar el plan completo en local; la publicación final exige los comandos
   `/publicar s02` → `/confirmar s02 <token>` desde Telegram (doble confirmación
   del usuario), que NO se simuló desde OpenCode.

## Actividades
- `execution/agregar_justificaciones_web.py`: `INSTRUCCION` v3.
  `execution/test_agregar_justificaciones_web.py`: 3 aserciones de versión
  (v3 presente, v2 y v1 ausentes) → **14/14**.
- `directives/agregar_justificaciones_web.yaml`: texto canónico v3, distinción
  repo del curso vs. repos de entregas y nuevo caso límite. `yaml.safe_load` OK.
- `aviso` reescrito en las 4 fuentes con `edit` (una línea por fuente); el
  insertador lo conservó al regenerar.
- `python3 flujo_agregar_justificaciones_web.py --semana SEMANA_02 --forzar
  --json --no-alert` → `ok/0`, 4 fuentes con ítems 1..10 y la instrucción v3.
- `python3 flujo_evaluacion_web.py --fuente
  '.../fuentes/ROL_*_CUESTIONARIO_S2.md' --variantes alumno,docente --json
  --no-alert` → 4/4, 8 HTML + índice regenerados; `presentacion: secuencial`
  conservada.
- Recuento: v3 = 80 en fuentes/solucionarios y 80 en HTML (10 por archivo);
  v2 = 0, v1 = 0. Aviso nuevo = 4 en fuentes y 8 en HTML; aviso viejo = 0.
- Los 4 `*_alumno.html` siguen sin `const CLAVE`, `**Answer:**` ni
  `Modo docente`; los 4 `*_docente.html` conservan su clave.
- `node execution/harness_secuencial.js ..._alumno.html` → `status: ok`, 31
  comprobaciones. `test_md_a_html.py` 317/317,
  `test_publicar_cuestionario.py` 68/68.
- Determinismo: segunda regeneración reproduce los mismos sha256
  (`a3983d751fdb`, `9e0cf45a2d52`, `8a7c477990ed`, `449a9b97ea19`).
- Dry-run del publicador → `code: 0`, `publicado: false`, payload con 4
  `*_alumno.html` y esos mismos sha256. Sin créditos OpenRouter.
- [HECHO 2026-11-29] Commit `05f5e6d` pusheado con el cambio v3 y las bitácoras.
- [HECHO 2026-11-29] El usuario ejecutó desde Telegram `/publicar s02` y
  `/confirmar s02 <token>` con éxito. Verificación final: `private: false`,
  `has_pages: true`; índice y 4 URLs en HTTP 200 con headers `no-cache`;
  v3 = 10 por página y 0 de v2/v1; aviso nuevo = 1 por página; cero
  `const CLAVE`/`**Answer:**`/`Modo docente`. Árbol remoto: `.nojekyll`,
  `index.html` y los 4 `*_alumno.html`, sin variante docente.

## Pendientes
- Ninguno de la sesión. El usuario pidió una pausa; nos conectamos más tarde.
- No tocar `cursos/LABORATORIO_I_FISICA/practicas/web/` ni
  `publicar_lab1_practicas_web.sh` (trabajo ajeno, untracked).
- Al cerrar: `python3 execution/bitacoras.py check` (ejecutado sin anomalías).
