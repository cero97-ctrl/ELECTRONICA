# 2026-12-05 — caso_ficticio_semana_03_ciberseguridad

## Tema
Caso ficticio común (08_) para la semana 03 de CYBERSEGURIDAD.

## Contexto
- El usuario (docente) trasladó 3 preguntas del grupo 1 sobre la semana 03:
  si firman la carta de autorización, si redactan sus propios casos ficticios
  y qué documento del código de ética firman individualmente.
- La revisión del material canónico (`practica_03.tex`, `semana_03.tex`,
  `grupo_1_03.tex`, `teoria_03.tex`, `curso.yaml` sem. 3, README y borrador
  `00_` del paquete) confirmó: la carta de autorización y el código de ética
  individual sí están especificados, pero el caso ficticio que los pasos 3-4
  mandan a «analizar» no existe en ningún archivo del paquete (01–07) ni del
  repo: hueco real detectado y reportado al usuario.
- Continuidad de `Sessions/2026-11-29_material_semana_03_ciberseguridad.md`
  (paquete S3 preparado sin cuestionario web y con borrador 00_ sin aprobar).

## Decisiones (usuario)
1. Redactar un caso ficticio ÚNICO para los cuatro grupos como
   `08_caso_ficticio_03.{tex,pdf}` en `docs/PAQUETE_SEMANA_03/` (petición
   explícita tras ofrecerle las opciones A: caso único provisto por el docente,
   B: cambiar el descriptor para que cada grupo invente el suyo).
2. Se asumió (precedente documentado del `00_mensaje`): material manual del
   paquete, no derivado de `curso.yaml`; cuerpo redactado por el asistente
   (0 créditos OpenRouter), preámbulo importado de
   `execution/estilo_infografia.py` (nunca duplicado) y compilación aislada en
   `.tmp/latex_build/` con verificación de log antes de copiar al paquete.
3. Se asumió: el caso NO contiene respuestas (tipificación ni admisibilidad),
   porque el paquete es público para los estudiantes y esas son las tareas
   evaluadas por la rúbrica (2,0 + 1,5 puntos).
4. Sin commit ni push (regla heredada de 2026-11-29: nada se commitea sin
   autorización explícita del usuario).
5. (segunda petición, modo build) Autorizado el plan de crear
   `09_codigo_etica_curso.{tex,pdf}` —cinco compromisos derivados SOLO de
   reglas ya documentadas en el curso + bloque de firma individual— y de
   actualizar el borrador `00_` en la misma corrida («ok, ya estas en modo
   build, procede»). Se asumió el nombre sin sufijo `_03` (el código es del
   curso entero, no de la semana 3), propuesto en el plan.
6. Autorizado commit+push explícitos (solo las 9 rutas de la sesión, con
   `git add` manual — nunca `update_repo.sh`): commit `96ccd96` empujado a
   `origin/master`.
7. Revisión visual docente de los PDF `08_` y `09_` completada: «todo está en
   orden» (2026-12-05). Ambos documentos quedan aprobados por el docente.

## Actividades
- Respuestas documentadas a las 3 preguntas del grupo 1 con fuentes: carta de
  autorización firmada antes del primer comando + hash (`grupo_1_03.tex`);
  el material dice «analizar» el caso, no redactarlo; código de ética del
  curso firmado individualmente, una copia por estudiante
  (`codigo_etica_firmado_N.pdf` + `evidencia/etica.sha256`).
- `execution/estado_sesion.py check`: veredicto global `ok`.
- Creado `.tmp/materializar_caso_ficticio_03.py` (script puntual): importa
  `PREAMBULO_INFOGRAFIA`, concatena cabecera de procedencia + cuerpo, escribe
  el `.tex` en el paquete, compila con `compile_latex_code(clean=False)` en
  `.tmp/latex_build/caso_ficticio_03/`, parsea el log (0 líneas `!`, 0
  Overfull exigidos) y solo entonces copia el PDF.
- Caso redactado: «Incidente en Distribuidora Alcaraván, C.A.» — empresa y
  personas ficticias (iniciales M.T./L.G./J.R./A.C., anonimización modelo),
  carta de autorización de referencia (alcance, excluidos, ventana L-V
  08:00-18:00, reglas de hallazgo crítico y datos personales), relato
  lunes→semana siguiente con conductas mezcladas (acceso nocturno fuera de
  autorización, descarga a pendrive, capturas con datos reales en WhatsApp,
  correo personal intervenido sin orden, sondeo fuera de ventana con archivo
  editado y hash recalculado, documento «de memoria», phishing sin vínculo
  probado) e inventario neutro de piezas E1–E8 (sin juicios).
- 4 tareas alineadas con la rúbrica: tipificar (piso: ≥6 conductas + ≥1 hecho
  que es solo mala práctica; artículo solo verificado contra la normativa,
  si no «pendiente de verificar»), juzgar E1–E8 con las 3 preguntas del
  curso, localizar la contaminación, separar hechos de inferencias; tabla de
  énfasis por rol (Rojo/Azul/Púrpura/Legal).
- Verificación: `execution/verificar_pdf.py` → `status ok`, 5 páginas,
  0 errores, 0 overfull, 0 solapes. Compiló limpio al primer intento.
- `README.md` del paquete actualizado: fila `08_` en Contenido, párrafo de
  archivos no derivados de `curso.yaml` (ahora 00_ y 08_), paso 3 de «Antes
  de empezar», nota en «Regeneración» (los flujos no regeneran 00_/08_; el
  .tex es autocontenido y recompilable con pdflatex) y addendum fechado en
  «Alcance».
- (2ª parte) Respondida la pregunta «¿cuál es el archivo de código de ética
  que firma el grupo 1?»: búsqueda exhaustiva (`find` por
  `*etic*`/`*codigo*`/`*conduct*` + grep «reglas de conducta») confirmó que
  el archivo **no existe**; solo referencias dispersas: definición del
  glosario (`semana_03.tex:494`, `curso.yaml:3986`), norma de firma
  individual (`teoria_03.tex:557,574`) y formato de entrega esperado
  (`grupo_4_03.tex:400-443`, `codigo_etica_firmado_N.pdf` +
  `evidencia/etica.sha256`). Propuesto el plan de materializarlo; aprobado.
- Creado `.tmp/materializar_codigo_etica.py` (mismo método que 08_): importa
  `PREAMBULO_INFOGRAFIA`, escribe `09_codigo_etica_curso.tex` en el paquete,
  compila aislado con verificación de log (0 `!`, 0 Overfull exigidos) y
  copia el PDF; en la misma corrida recompila el borrador `00_` editado.
- Código de ética (2 páginas): cinco compromisos —solo objetivos autorizados,
  evidencia anonimizada, sin daño, divulgación responsable, responsabilidad
  individual— cada uno derivado de reglas ya documentadas del curso;
  declaración + bloque de firma por estudiante (nombre/cédula/grupo/fecha/
  firma); «Cómo entregarlo» con `sha256sum semana_03/codigo_etica_firmado_*.pdf
  > semana_03/evidencia/etica.sha256` (flujo exacto del ejemplo grupo 4);
  `cajaRecuerda` sobre la privacidad de las copias firmadas (único documento
  del repo con datos personales de los integrantes; repo privado).
- **Fallo y autocorrección (2 intentos, overfull del icono de banda):**
  `file-signature` (aspect ratio 1.125) y `balance-scale` (1.25) desbordan la
  minipage de `0.07\linewidth` (~30.7pt) de `\bandaTitulo` a 30pt
  (+3.04pt y +6.79pt exactos en el log). Arreglo: `stamp` (cuadrado
  512×512, ratio 1.0). Documentado como entrada 24 de `.agent/latex.md`
  (los iconos anchos sí valen en `\iconotexto` de sección; el problema es
  exclusivo de los 30pt de la banda).
- Actualizado el borrador `00_mensaje_whatsapp` (autorizado por el usuario):
  «7 PDF»→«9 PDF», dos ítems nuevos en el enumerate (caso ficticio y código
  de ética); para devolverlo a 1 página: `enumerate[itemsep=0pt,topsep=4pt]`
  + `\enlargethispage{2\baselineskip}` antes de la caja final. Recompilado:
  1 página, 0 errores, 0 overfull. Sigue marcado «no aprobado» dentro del PDF.
- `README.md` del paquete (2ª ronda): fila `09_codigo_etica_curso.pdf`,
  párrafo introductorio (tres archivos no derivados de `curso.yaml`),
  párrafo de materiales manuales ampliado, paso 3 de «Antes de empezar»,
  bullet de Entregable (plantilla firmable `09_`), nota de «Regeneración»
  (00_/08_/09_ no los regeneran los flujos) y addendum «Alcance» fechado.
- Verificación final: `execution/verificar_pdf.py` → `09_` ok (2 páginas,
  0 errores, 0 overfull, 0 solapes); `00_` ok (1 página, 0/0/0).

## Pendientes
- CERRADO: revisión del docente al caso 08_ y al código de ética 09_ —
  revisados visualmente y aprobados (decisión 7); commit `96ccd96` empujado.
- El borrador `00_mensaje_whatsapp` quedó actualizado (lista los 9 PDF,
  1 página) pero SIGUE pendiente de aprobación humana antes de enviarlo.
- La actualización final de esta bitácora (decisiones 6-7 y cierre de
  pendientes) quedó SIN commitear: incluirla en el próximo commit autorizado.
- Opcional: si el docente quiere que las instrucciones canónicas
  (`semana_03.tex` etc.) mencionen el caso y el código como herramientas de
  la semana, hay que editar `curso.yaml` (bloque `herramientas`) y regenerar
  los canónicos con los flujos — no hecho a propósito por cambiar artefactos
  ya verificados y byte-idénticos.
- Heredados de 2026-11-29 (no abordados): cuestionario web S3 (el usuario
  suministrará la fuente), infografías SEM_3, evaluación de entregas S2.
