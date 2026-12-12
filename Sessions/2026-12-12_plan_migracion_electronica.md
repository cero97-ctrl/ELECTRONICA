# 2026-12-12 — plan migracion electronica

## Tema
Plan de migración del entorno ELECTRONICA a una PC nueva, más la especificación
del exportador (opción C) que se implementará justo antes de la mudanza.

## Contexto
- El usuario anunció que mudará la plataforma a hardware mejor «quizás la semana
  que viene» y pidió el plan (opción B) y C justo antes de la mudanza.
- Existía un pendiente en `AGENTS.md`: «implementar un script de respaldo/exportación
  de estos elementos cuando se vaya a migrar de verdad (acordado 2026-08-27)». Este
  es ese momento.
- No existe ningún script de exportación en `execution/`; se confirmó con
  `ls execution | grep -i export|respaldo|backup|migra` (solo `migrar_preguntas_a_banco.py`).

## Decisiones (usuario)
1. Hacer el plan ahora (opción B) y el exportador (C) justo antes de mudar.
2. Entregable en `docs/AGENTE_IA/plan_migracion_electronica.{tex,pdf}`, con el
   mismo preámbulo infográfico que `agente_ai_desarrollo.tex`.
3. No crear aún el flujo de 3 capas de C: se especifica (directiva, orquestador,
   script, test) pero se implementa en la sesión previa a la mudanza.

## Actividades
- Inventario medido en la máquina de origen (2026-12-12): árbol de trabajo 2,5 GB;
  `.venv` 245 MB (Python 3.12.3, lo arranca `telegram_gateway.service`); 3 bancos
  privados de preguntas (41 KB); resultados 9 MB; material de examen 8 MB;
  `chroma_db` 81 MB (derivado); `.tmp` 323 MB; `~/.config/opencode` 65 MB;
  `~/.platformio` 2,4 GB; `~/.npm-global` 74 MB; Node v22.23.1 404 MB;
  `~/.opencode/bin` 262 MB; `opencode.db` 1,5 GB; imágenes Docker 5,5 GB;
  videos de `docs/AGENTE_IA` 222 MB. Disco: 190 GB de 234 GB.
- Identificadas **seis** rutas absolutas que rompen si cambia el usuario:
  `opencode.json` (tres referencias), `.opencode/plugins/conda-env.js`,
  `.opencode/plugins/nvm-env.js`, `start_opencode.sh`, la unidad systemd y
  `db_state.json`.
- Redactado `docs/AGENTE_IA/plan_migracion_electronica.tex` (11 páginas):
  qué significa migrar, inventario de lo que git no lleva, decisiones previas,
  runbook en seis fases, criterios de aceptación con códigos de salida, riesgos
  ya materializados, qué se relaja con más hardware y qué no, especificación de
  la opción C, checklist D-7…D+7 y cierre.
- Prohibiciones explícitas en el plan: no apagar la máquina vieja antes de D+7,
  no rotar claves ni reescribir historia, no usar `update_repo.sh` con untracked
  intencionales, no subir el paquete de secretos a MEGA ni al chat.
- Compilación aislada en `.tmp/latex_build/plan_migracion_electronica/` con
  `compile_latex_code(..., clean=False)`. Resultado: 0 líneas `!`, 0 `Overfull`,
  `verificar_pdf.py` → `status ok`, 11 páginas, 0 solapes.
- Correcciones de maquetación aplicadas: rutas largas en tablas con `\allowbreak`
  tras cada `/`; tablas de inventario en `\footnotesize` para que quepan dos por
  página; `\needspace` en encabezados que quedaban huérfanos; `cajaRecuerda` usada
  como entorno; `--flag` con `-{}-`; página 12 casi vacía eliminada comprimiendo
  el checklist; ficha rápida en portada para no dejar media página en blanco.

## Pendientes
- Implementar la opción C (3 capas + test + diagrama ISO 5807) la víspera de la
  mudanza, en la máquina de origen.
- Decisiones del usuario antes de mudar: usuario/ruta destino, copiar o reconstruir
  `chroma_db`, copiar o no el historial de `opencode`, copiar o no `~/.platformio`,
  y si se mantiene la política «entrenar siempre en Colab» según el hardware real.
