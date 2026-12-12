# 2026-12-12 — desarrollo agentes ia

## Tema
Requisitos para desarrollar agentes de IA en ELECTRONICA, documentados como
entregable LaTeX/PDF.

## Contexto
- El usuario preguntó qué se necesita para desarrollar agentes de IA y pidió
  vaciar la respuesta en `agente_ai_desarrollo.{tex,pdf}` dentro de una
  subcarpeta `AGENTE_IA`.
- `Proyectos/AGENTE_IA/` no existía; `docs/AGENTE_IA/` sí y ya concentra el
  material de agentes del proyecto (charladas de 3 capas, delegación,
  implementación). Consultadas las sesiones `2026-08-27_revision_docs_agentes_ia.md`
  y `2026-08-25_entrevista_agentes.md` para no reinvestigar.
- No se creó flujo nuevo: es un documento de una sola vez, no un proceso
  repetible, así que no aplica el requisito de tres capas ni diagrama ISO 5807.

## Decisiones (usuario)
1. Ubicación: `docs/AGENTE_IA/` (no `Proyectos/AGENTE_IA/`, que no existe).
2. Alcance: sólo el documento; sin directiva, orquestador ni script nuevo.
3. Extensión: técnico-pedagógica, 10–14 páginas.

## Actividades
- Revisado el patrón de preámbulo infográfico real de
  `docs/AGENTE_IA/delegacion_subagentes.tex` y reutilizado tal cual (paleta,
  `\bandaTitulo`, cajas, estilos de código) para no duplicar preámbulos a mano.
- Redactado `docs/AGENTE_IA/agente_ai_desarrollo.tex` (11 páginas): mitos,
  tres capas, enrutador determinista, contrato de capa 3, memorias y estado,
  MCP/delegación, hardware y seguridad, calidad/coste/gobernanza, checklist y
  cierre en diez puntos. Todo anclado a rutas y reglas reales del workspace.
- Compilación aislada en `.tmp/latex_build/agente_ai_desarrollo/` con
  `compile_latex_code(..., clean=False)`; verificación del `.log`: 0 líneas
  `!` y 0 `Overfull \hbox`. `verificar_pdf.py`: `status ok`, 11 páginas, sin
  solapes.
- Correcciones de estilo aplicadas durante la revisión visual:
  - `cajaConcepto`/`cajaRecuerda` son entornos (`\newtcolorbox`), no estilos;
    se usaron como entornos (trampa 17 de `.agent/latex.md`).
  - El listado de código ya se auto-envuelve en caja oscura; envolverlo otra
    vez lo desbordaba. Se quitó la caja contenedora y se acortaron líneas.
  - Títulos de `cajaMejora`/`cajaFortaleza` ilegibles (texto oscuro sobre
    banda del mismo color): se forzó `colbacktitle` oscuro y `coltitle=white`.
  - `--flag` en `\texttt` se renderizaba como guion largo; se forzó `-{}-` en
    todos los flags (incluida la tabla del descriptor).
  - Regla de subsección huérfana al pie de la página 9: break explícito antes
    de 8.2 (se probó `needspace` y rompía el formato número/título).
  - Título de portada partido con "IA?" solo: salto manual en dos líneas.
  - Índice partido dejando media página vacía: página propia para el índice.
- `estado_sesion.py check`: veredicto global `ok`.

## Pendientes
- Nada abierto del entregable. El PDF se re-genera desde el `.tex` con
  `compile_latex.py`; no se versiona ninguna figura externa.
