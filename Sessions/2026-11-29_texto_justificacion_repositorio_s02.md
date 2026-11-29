# 2026-11-29 — texto_justificacion_repositorio_s02

## Tema
Cambio de la instrucción de justificación en los cuatro cuestionarios web de
Ciberseguridad SEMANA_02: «conceptos vistos en clase» → «conceptos señalados en
el repositorio».

## Contexto
- El usuario acababa de verificar el ciclo completo `/ocultar s02` →
  `/publicar s02` → `/confirmar s02 <token>` desde Telegram. El sitio quedó
  **público** con `has_pages: true`; por eso este cambio NO se publicó: solo se
  preparó en local.
- La frase no estaba repetida a mano: es la constante canónica
  `INSTRUCCION` de `execution/agregar_justificaciones_web.py`, inyectada en
  4 fuentes + 4 solucionarios y de ahí a 8 HTML.
- Existe una tensión semántica que NO se tocó: el `aviso` del encabezado sigue
  diciendo «NO consulten sus repositorios GitHub para responder el cuestionario».
  El usuario pidió cambiar solo la frase de la justificación; alinear el aviso
  queda como decisión pendiente suya.

## Decisiones (usuario)
1. Cambiar exactamente «los conceptos vistos en clase» por «los conceptos
   señalados en el repositorio». Sin texto libre interpretado ni cambios en los
   enunciados, opciones o clave.
2. No se publicó: no hubo orden de `/publicar` ni `/confirmar`. El repo remoto
   sigue con la versión anterior hasta un ciclo nuevo de publicación.
3. El cambio se fijó en la capa 3 y se propagó con los flujos existentes
   (`flujo_agregar_justificaciones_web.py --forzar` y `flujo_evaluacion_web.py`),
   no editando HTML a mano.

## Actividades
- `execution/agregar_justificaciones_web.py`: `INSTRUCCION` pasó a la v2 con la
  frase pedida. `execution/test_agregar_justificaciones_web.py`: 2 aserciones
  nuevas (contiene la v2, no contiene la v1) → 13/13.
- `directives/agregar_justificaciones_web.yaml`: texto canónico v2 y aclaración
  de que la mención al repositorio es conceptual y no deroga el `aviso`.
  Al validar el YAML apareció un fallo **preexistente** (listas de
  `expected_outputs` y un `caso` empezando con backtick sin comillas, que ya
  fallaba en `HEAD`); se corrigió y `yaml.safe_load` ahora pasa.
- `python3 flujo_agregar_justificaciones_web.py --semana SEMANA_02 --forzar
  --json --no-alert` → `code: 0`, las 4 fuentes con `items 1..10` y la
  instrucción nueva; los 4 solucionarios espejo también se reescribieron.
- `python3 flujo_evaluacion_web.py --fuente
  '.../fuentes/ROL_*_CUESTIONARIO_S2.md' --variantes alumno,docente --json
  --no-alert` → 4/4 fuentes, 8 HTML + índice regenerados.
- Recuento: 80 apariciones de la frase nueva en fuentes/solucionarios y 80 en
  HTML (10 por archivo); **0** de la frase vieja. Los 4 `*_alumno.html` siguen
  sin `const CLAVE`, `**Answer:**` ni `Modo docente`; los 4 `*_docente.html`
  conservan su clave y las 10 preguntas juntas.
- `node execution/harness_secuencial.js ..._alumno.html` → `status: ok`, 31
  comprobaciones. `test_md_a_html.py` 317/317 y
  `test_publicar_cuestionario.py` 68/68.
- Determinismo: regenerar una segunda vez reproduce los mismos sha256
  (`8feef8429468`, `fc6fffdf48c0`, `791871f1cb5d`, `69d3eb12a836`).
- Estado remoto comprobado: `private: false`, `has_pages: true` (sitio público
  con la instrucción anterior). Sin créditos OpenRouter.

## Pendientes
- Hacer commit/push de `execution/agregar_justificaciones_web.py`,
  `execution/test_agregar_justificaciones_web.py`,
  `directives/agregar_justificaciones_web.yaml` y esta bitácora. Las fuentes y
  los HTML de `evaluaciones/web/` siguen gitignorados a propósito.
- Decidir si se alinea el `aviso` («NO consulten sus repositorios GitHub…») con
  la nueva mención a «los conceptos señalados en el repositorio». No se tocó
  sin orden explícita.
- Si se quiere ver el cambio en Pages: `/publicar s02` → `/confirmar s02
  <token>` desde Telegram; `/ocultar s02` sigue siendo el interruptor de un paso.
- No tocar `cursos/LABORATORIO_I_FISICA/practicas/web/` ni
  `publicar_lab1_practicas_web.sh` (trabajo ajeno, untracked).
- Al cerrar: `python3 execution/bitacoras.py check`.
