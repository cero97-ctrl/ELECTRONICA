# 2026-12-14 — rotacion_semestral_cuestionarios_web_antipegado

## Tema
rotacion_semestral_cuestionarios_web_antipegado

## Contexto
- El usuario pidió bloquear copy/paste en las justificaciones de los 16
  cuestionarios web con `entrega_url` (Cyber S01/S02/S03, 4 roles c/u; Lab I
  `archivo_noviembre` y `SEMANA_05`; Lab II `SEMANA_01` y `SEMANA_02`), regenerar
  los HTML y republicarlos en GitHub Pages.
- Al cerrar, explicó el motivo: **el próximo semestre dictará los mismos cursos
  y reutilizará estos cuestionarios, cambiando las preguntas**. Por eso el cambio
  tenía que vivir en el generador (`execution/md_a_html.py`) y quedar
  documentado, no solo en un HTML suelto.
- La política anterior (bitácora `2026-11-27_justificaciones_cuestionarios_semana_02`,
  decisión 9) era «ninguna pregunta debe requerir consultar el repositorio». El
  aviso propio de S02 decía «NO consultes los repositorios donde guardas tus
  informes» y el de S03, «El repositorio GitHub del curso estará oculto». La
  decisión de hoy **sustituye** esa redacción: ahora se permite consultar los
  repositorios para ubicar la evidencia, pero no copiar/pegar su contenido.
- Las fuentes y los HTML de `cursos/*/evaluaciones/web/` están ignorados por git
  (`.gitignore:75`). La copia durable es el generador (en el repo ELECTRONICA) y
  el contenido subido a los repos de Pages, no el árbol de trabajo.

## Decisiones (usuario)
1. **Opción 1:** bloquear pegado en las justificaciones, salvo los ítems
   declarados en `justificacion_evidencia` (hoy, único caso real: Cyber S01 ROL
   PÚRPURA pregunta 10). Sin esa declaración, el default es `[]` → fail-closed.
2. El aviso debe decir explícitamente que **SÍ se permite ver/consultar los
   repositorios** para ubicar la evidencia, pero **NO se permite copiar y pegar**
   contenido de los repositorios ni de otras fuentes en las justificaciones.
3. Ajustar el `aviso:` propio de las fuentes S02 y S03 a ese mismo texto (no solo
   el recuadro «Antes de empezar») y regenerar/republicar.
4. Reutilizar los mismos 16 cuestionarios el semestre que viene, cambiando las
   preguntas; por eso hay que dejar un checklist de rotación semestral.
5. Commitear **solo** los 4 archivos de código con `git add` + `git commit` +
   `git push` manual, sin `update_repo.sh`/`git-update.sh`. Conservar los
   untracked intencionales (`cursos/LABORATORIO_I_FISICA/practicas/web/`,
   `publicar_lab1_practicas_web.sh`) y no incluirlos.
6. Del plan ofrecido eligió la **opción 1**: dejar rastro durable (bitácora +
   checklist en las directivas). **No** volver a tocar el generador, para no
   repetir el ciclo de regeneración/publicación de los 16 cuestionarios.

## Actividades
- `execution/md_a_html.py`: intercepta `paste`/`drop`/`dragover` en justificaciones
  no-evidencia (`preventDefault`), incrementa `pegas`, guarda borrador y avisa;
  `justificacion_evidencia` permite pegar y sigue contando (`EVIDENCIA` se
  inyecta al JS), con placeholder/ayuda propios; aviso remoto reescrito;
  `_validar_salida()` admite una subcarpeta directa bajo `evaluaciones/web/`
  (necesario para `archivo_noviembre`).
- `execution/publicar_cuestionario.py`: `_validar_web_dir()` alineado con la
  misma compatibilidad; barrera anti-fuga intacta.
- Tests: `execution/test_md_a_html.py` **341/341**,
  `execution/test_publicar_cuestionario.py` **68/68** aserciones.
- Regenerados los 16 HTML (alumno + docente) con `flujo_evaluacion_web.py`.
  Publicados los 7 lotes con `flujo_publicar_cuestionario.py --push` en:
  `cuestionarios` (Cyber S01), `cuestionarios-ciberseguridad-s02`,
  `cuestionarios-ciberseguridad-s03`, `cuestionarios-lab1` (Lab I
  `archivo_noviembre`), `cuestionarios-lab1-s05`, `cuestionarios-lab2` (Lab II
  S01), `cuestionarios-lab2-s02`. Todos quedaron `private` / Pages no visible,
  igual que antes; payload solo `*_alumno.html` + `index.html` + `.nojekyll`.
- Ajustados los 8 `aviso:` de S02 y S03 a la redacción acordada; regenerados y
  republicados esos 8 HTML en sus dos repos. Verificado: 0 frases viejas en
  fuentes y HTML, 0 material docente en el payload, visibilidad sin cambios.
- Commit `a7bbcd8` (`fix(web): bloquear pegado en justificaciones salvo evidencia
  declarada`), push `da561b9..a7bbcd8` en `master`: 4 archivos, 107 inserciones
  y 29 borrados. Índice revisado antes del commit; solo esos 4 estaban marcados.
- Esta sesión (opción 1): se decide **no crear un flujo nuevo de 3 capas** porque
  es documentación de SOP (capa 1), no lógica repetible nueva. Se añade la
  sección `rotacion_semestral` a `directives/evaluacion_web.yaml`, se corrige el
  párrafo de `contract.aviso` que todavía afirmaba lo contrario y se añade el
  caso de rotación semestral a `directives/publicar_cuestionario.yaml`.

## Pendientes
- Próximo semestre, por cada lote: copiar las fuentes actuales → revisar
  `aviso:`, `justificacion_items:` y `justificacion_evidencia:` contra las
  preguntas nuevas → ejecutar el paso 1 (`barajar_cuestionario.py`) → regenerar
  con `flujo_evaluacion_web.py` → publicar con `--web-dir` y `--repo` propios →
  leer la visibilidad antes y después (`gh api repos/<repo> --jq .private`).
- No regenerar ni republicar un cuestionario que un alumno ya haya abierto:
  cambia la `huella` y se descarta su borrador (ver `directives/evaluacion_web.yaml`).
- Si se crean fuentes desde cero (no copiando las actuales), hay que escribir a
  mano el `aviso:` y las listas de justificación; el recuadro «Antes de empezar»
  sí se emite solo con `entrega_url`.
- No usar `update_repo.sh`/`git-update.sh` mientras sigan existiendo los dos
  untracked intencionales de Lab I.
