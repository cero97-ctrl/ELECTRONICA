# 2026-11-29 — material semana 03 ciberseguridad

## Tema
material semana 03 ciberseguridad

## Contexto
- El usuario quiere el material de la semana 03 separado en su propia carpeta,
  sin mezclarlo con las semanas 01 y 02, para después elaborar un cuestionario
  y generar su página web.
- La semana 03 ya estaba en `curso.yaml` (fase 1, «Marco legal, ético y
  normativo») con práctica, evaluación y ejemplos de los cuatro grupos, pero no
  tenía bloque `teoria:` ni paquete de entrega. Los canónicos `_03` databan del
  7–8 de nov, anteriores al arreglo de estilo aplicado a la semana 02.
- La publicación web posterior debe publicar solo `*_alumno.html`, con doble
  confirmación por Telegram y cero créditos OpenRouter en la preparación local.

## Decisiones (usuario)
1. Incluir la guía teórica de la semana 03: añadir `teoria:` a `curso.yaml`
   derivada de los seis `contenidos` ya declarados (nunca texto inventado en el
   chat ni edición manual del `.tex`).
2. Preparar el mensaje de WhatsApp como **borrador para aprobación**: no se
   envía ni se da por aprobado; lleva aviso visible dentro del propio PDF.
3. Regenerar los canónicos `_03` en su sitio (`docs/` y `practicas/`), sin
   tocar las semanas 01 y 02.
4. **Sin commit ni push**: todo queda en el árbol de trabajo para revisión.
5. Infografías `SEM_3`, cuestionario y web quedan fuera de esta sesión.

## Actividades
- Línea base: 34 hashes SHA-256 de artefactos `_01`/`_02`, `teoria_02` y
  `tareas/fase_1/` guardados en `.tmp/semanas_01_02_baseline.json`. Comparados
  al cierre: **0 diferencias**.
- `execution/estado_sesion.py check`: veredicto `ok` (sin vistas huérfanas).
- `curso.yaml`: bloque `teoria:` nuevo en la semana 03 con 6 temas, tabla de 4
  columnas, checklist de 6 ítems y cierre. `validar_guia()` devuelve `[]` y
  `execution/test_guia_teorica.py` pasa (65 aserciones, 0 fallos).
- **Fallo y autocorrección (intento 1):** al corregir erratas se insertaron
  comillas dobles dentro de un escalar YAML con comillas dobles; los tres
  flujos fallaron con código 2 (`descriptor ilegible`). Se cambió el escalar a
  comillas simples externas, se revalidó el YAML y los flujos corrieron bien.
  No se agotó el retry budget (máx 3).
- Flujos ejecutados (todos sin créditos OpenRouter):
  `flujo_instrucciones_semana.py --semana 3`, con `--grupo 1..4`,
  `flujo_guia_teorica.py --semana 3` y
  `flujo_disenar_curso.py --solo practicas --salida .tmp/semana_03/`; de este
  staging se copiaron solo `practica_03.{tex,pdf}` al curso.
- Verificación de los 7 PDF canónicos con `execution/verificar_pdf.py` y su
  `.log`: 0 líneas `!`, 0 `Overfull \hbox`, 0 solapes, estado `ok`
  (5/2/4/4/4/4/8 páginas).
- Reproducibilidad: segunda corrida aislada en `.tmp/semana_03_replica/`;
  14/14 hashes SHA-256 idénticos (7 `.tex` + 7 `.pdf`).
- `docs/PAQUETE_SEMANA_03/`: 7 PDF `01_`…`07_` copias byte-idénticas de los
  canónicos, `README.md` con contenido, corte, estructura de entrega, reglas de
  privacidad, nota sobre el cuestionario web posterior y comandos de
  regeneración, y el borrador `00_mensaje_whatsapp_semana_03_BORRADOR.{tex,pdf}`
  (1 página, 0 errores). El borrador reutiliza el preámbulo infográfico del
  paquete S2; se evitó la trampa #17 de `.agent/latex.md` usando
  `\begin{tcolorbox}[cajaMejora, ...]` en vez de `\begin{cajaMejora}`.
- `cursos/CYBERSEGURIDAD/README.md`: se añadió la referencia al paquete S3 y el
  aviso de que su `00_` está pendiente de aprobación.
- `python3 execution/bitacoras.py check`: 0 anomalías, veredicto `ok`.

## Pendientes
- Revisión y aprobación humanas del borrador de WhatsApp antes de enviarlo.
- Revisión visual de los 8 PDF del paquete (el agente no puede ver imágenes).
- No hacer `git add` ni `git commit` sin autorización explícita del usuario.
- El cuestionario de la semana 03 lo suministrará el usuario después; entonces
  generar la web con `flujo_evaluacion_web.py` en
  `evaluaciones/web/SEMANA_03/` (sufijo `_S3`, solo `*_alumno.html`, doble
  confirmación por Telegram).
- No abordados y heredados: infografías `SEM_3`, evaluación de entregas de S2,
  y los 2 archivos sin seguimiento de Laboratorio I (fuera de alcance).
