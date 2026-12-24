# 2026-12-24 — hardware_pc_nueva_actualizar_documentacion

## Tema
Actualizar la documentación que había heredado la descripción de hardware de
la laptop vieja (Celeron N4020, 3,63 GB RAM, ~250 GB SSD) para reflejar la PC
actual: HP EliteDesk 805 G6 (host `ALFA`, Ryzen 5 PRO 4650GE 6C/12T, ~16 GB
RAM, SSD 512 GB, sin GPU dedicada).

## Contexto
- El usuario clonó ELECTRONICA en la mini PC HP 805 G6 y detectó que la
  documentación describía el hardware antiguo.
- Medición del entorno (2026-12-24): `hostnamectl` → HP EliteDesk 805 G6
  Desktop Mini PC; `lscpu` → Ryzen 5 PRO 4650GE (12 hilos, AVX2+FMA3); `free -h`
  → 14 Gi visibles; `lsblk` → 476,9 G KingFast; sin GPU dedicada.
- `Sessions/2026-12-21_verificacion_entorno_pc_nueva.md` ya documentaba la PC
  nueva y dejaba como pendiente decidir la nota de FreeCAD en `AGENTS.md`.

## Decisiones (usuario)
1. Eliminar por completo el límite estático de 4 GB de RAM de la política: los
   flujos/auditoría miden la RAM real (~16 GB).
2. Mantener "entrenamiento siempre en Google Colab con TensorFlow" como
   política (no se cambia).
3. Levantar el aplazamiento de FreeCAD (16 GB elimina el bloqueo de RAM),
   dejándolo como "listo para retomar", sin instalarlo ahora.
4. Añadir una nota de estado a los documentos históricos (sección C) en vez de
   reescribir sus análisis fechados.

## Actividades
- **Revisión inicial (grep):** 42 coincidencias de hardware viejo; separadas
  en instrucciones vivas (A), derivados (B), análisis fechados (C) y bitácoras
  históricas (`Sessions/*`, no se tocan).
- **Instrucciones vivas actualizadas:** `AGENTS.md` (línea 35 hardware actual y
  política Colab; línea 36 FreeCAD "listo para retomar"; línea 156 coste medido
  aclarado como laptop previa), `.agent/AGENT_INSTRUCTIONS.md` (sin límite
  estático de RAM; recursos medidos por `env_diagnostic.py` y
  `flujo_auditar_sistema.py`), `.agent/python.md` (presupuesto medido, sin tope
  fijo), `directives/scrape_website.yaml` y `directives/entrevista_agente.yaml`
  (sin "4 GB"), `directives/generate_freecad_script.yaml` (cabecera: LISTO
  PARA RETOMAR desde 2026-12-24, sin instalar aún).
- **Derivados actualizados:** `docs/COLAB/entorno_colab.ipynb` (política +
  hardware nuevo), `Proyectos/SERVIDOR_IA/SERVIDOR_IA.{md,tex}`,
  `docs/AGENTE_IA/infografia_agente.tex`, `docs/AGENTE_IA/agente_ai_desarrollo.tex`,
  `docs/AGENTE_IA/Entrevista_Previa_para_Agentes_IA.md`,
  `docs/AGENTE_IA/plan_migracion_electronica.tex` (nota de ejecutado +
  decisiones 2026-12-24 + tabla de restricciones),
  `docs/MATENIMIENTO/como_evaluar_higiene.md` (medición fechada en laptop previa).
- **Diagnóstico regenerado:** `python3 flujo_diagnostico.py --output-dir
  docs/DIAGNOSTICOS --filename informe_diagnostico` → exit 0, host `ALFA`,
  Ryzen 5 PRO 4650GE, 14.93 GB RAM, 467.89 GB disco; `informe_diagnostico.{tex,pdf}`
  actualizados.
- **Análisis históricos anotados:** `docs/PC_PARA_IA/HP_ELITEDESK_VEREDICTO.tex`,
  `docs/AGENTE_IA/rea_evaluacion_incorporacion.tex`,
  `docs/AGENTE_IA/graphify_evaluacion_incorporacion.tex`,
  `docs/AGENTE_IA/dsh_evaluacion_incorporacion.tex` con `cajaRecuerda` de
  estado (2026-12-24); en DSH además se matiza la mención al límite de 4 GB.
- **PDFs recompilados** en `.tmp/latex_build/<job>/` con `compile_latex.py`:
  0 errores `!` en los 8 documentos recompilados (3 conservan un Overfull de
  `\bandaTitulo` preexistente, ajeno a los cambios).
- **Verificación:** `estado_sesion.py check` → ok; grep residual sin
  instrucciones vivas con hardware viejo (solo quedan menciones históricas o
  enmarcadas como previas).

## Pendientes
- FreeCAD vía MCP: listo para retomar (instalar flatpak GUI + configurar
  `freecad-mcp` por `uvx`), sin fecha fijada.
- Re-medir en la PC nueva el coste de `flujo_auditar_repo.py` (las cifras de
  `AGENTS.md` siguen siendo las de la laptop previa).
- Pendientes heredados de `2026-12-21`: detener `telegram_gateway.service` en la
  laptop vieja (409 Conflict), mover respaldos a disco externo cifrado.
