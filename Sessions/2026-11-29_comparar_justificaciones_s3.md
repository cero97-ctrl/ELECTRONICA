# 2026-11-29 — comparar_justificaciones_s3

## Tema
Preparar la comparativa privada de justificaciones de SEMANA_03 contra las
explicaciones de referencia, con el mismo flujo de tres capas usado en S02.

## Contexto
- S03 ya está preparado, commiteado (`279b0ac`, bitácora `9150108`) y oculto;
  los 4 Workers `_s3` están desplegados y S02 sigue intacto para mañana.
- El flujo `flujo_comparar_justificaciones.py` existía pero estaba fijado a
  `SEMANA_02`: buscaba `ROL_*_CUESTIONARIO_S2.md` y exigía el respaldo
  `_original_con_respuestas.md`, que S03 **no tiene** en `fuentes/`.
- El usuario aclaró explícitamente que las respuestas de referencia de S03
  están en `cursos/CYBERSEGURIDAD/evaluaciones/web/SEMANA_03/fuentes/`
  (`ROL_ROJO_CUESTIONARIO_S3_respuestas.md` y análogos de azul, púrpura y
  legal), no en un `_original_con_respuestas.md`.

## Decisiones (usuario)
1. Usar los `_respuestas.md` de `SEMANA_03/fuentes` como referencia de
   explicaciones, igual que se usaron los `_original_con_respuestas.md` en S02.
2. Mantener S03 oculto y no publicar nada de esta fase; no tocar S02 ni el
   trabajo untracked de Laboratorio I.
3. No se autorizó commit/push en esta fase; los cambios quedan en local.

## Actividades
- Capa 3 `execution/comparar_justificaciones.py`: parametrizada con `--semana`
  (default `SEMANA_02`); regla pura `patron_fuentes()` deriva el sufijo
  (`SEMANA_02` → `S2`, `SEMANA_03` → `S3`) y rechaza semanas mal formadas con
  código 3. `ruta_referencia()` usa el respaldo si existe y, si no, el
  `_respuestas.md` canónico. El extractor acepta tanto `**Respuesta:**` /
  `**Explicación:**` (S02) como `**Answer:**` / `**Explanation:**` (S03).
  El JSON de `--check` informa `referencia` por rol.
- Capa 2 `flujo_comparar_justificaciones.py`: importa `patron_fuentes()` de la
  capa 3 (sin duplicar la regla), propaga `--semana` al script y valida igual.
- Capa 1 `directives/comparar_justificaciones.yaml`: documenta `--semana`, el
  patrón derivado, el fallback de referencia y el paso 1b para S03. Se
  aprovechó para corregir el YAML (dos entradas sin comillar rompían el parseo).
- Pruebas `execution/test_comparar_justificaciones.py`: 56/56 (antes 39), con
  patrones derivados, semana inválida, marcadores ingleses, precedencia del
  respaldo y las 4 fuentes reales de S03 (10 referencias cada una).
- Verificación: `--check` S03 → 4 fuentes, 10 ítems, `referencia` =
  `ROL_*_CUESTIONARIO_S3_respuestas.md`. `--check` S02 → 4 fuentes con sus 4
  respaldos, sin regresión. Semana inválida `S02` → código 3.
- Tabla generada en
  `cursos/CYBERSEGURIDAD/evaluaciones/web/SEMANA_03/revision/comparativa_justificaciones.{md,pdf}`
  (ruta ignorada por git: contiene nombres, cédulas y clave). PDF con 0 líneas
  `!` y 0 `Overfull \hbox`; regeneración byte-idéntica del Markdown.
- No hay entregas archivadas `_s3` en `cero97-ctrl/cuestionarios-resultados`,
  así que la tabla está vacía con el aviso «no hay entregas archivadas» y
  código 0 — mismo estado inicial que tuvo S02.

## Pendientes
- Cuando los estudiantes entreguen y el Worker archive los JSON `_s3`, ejecutar
  `python3 flujo_comparar_justificaciones.py --semana SEMANA_03 --json` y
  entregar al profesor el Markdown/PDF privado; el veredicto se escribe a mano.
- NO publicar S03, NO tocar S02 ni `cursos/LABORATORIO_I_FISICA/practicas/web/`
  ni `publicar_lab1_practicas_web.sh`.
- Sin commit/push de esta fase hasta autorización explícita.
