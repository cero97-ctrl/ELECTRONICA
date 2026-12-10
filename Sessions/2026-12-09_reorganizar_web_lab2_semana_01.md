# 2026-12-09 — reorganizar_web_lab2_semana_01

## Tema
Mover `cursos/LABORATORIO_II_FISICA/evaluaciones/web/` al layout por semana:
HTML y fuentes de la semana 1 pasan a `SEMANA_01/`, con lo ya aplicado en
`SEMANA_01/archivo/`.

## Contexto
- Lab II tenía las fuentes y los HTML de la semana 1 en la **raíz** de `web/`,
  mientras `SEMANA_02/` ya usaba el layout por semana. Ciberseguridad ya está
  organizado por semana, así que Lab II era el único desalineado.
- `evaluaciones/web/**` está gitignored (`.gitignore:75`, verificado con
  `git check-ignore` y `git ls-files` vacío): el movimiento es del sistema de
  archivos, **no** hay `git mv`, no genera commit y no toca `update_repo.sh` ni
  los dos untracked intencionales de Lab I.
- Los flujos ya cubrían ambos layouts: los globs del conversor son
  `cursos/*/evaluaciones/web/SEMANA_*/fuentes/*.md` y
  `cursos/*/evaluaciones/web/fuentes/*.md`, y `md_a_html` escribe en
  `fuente.parent.parent`, o sea `SEMANA_NN/` cuando la fuente está en
  `SEMANA_NN/fuentes/`.

## Decisiones (usuario)
1. Los tres archivos `_2_*` (productos intermedios del pipeline de barajado del
   2026-11-21 del cuestionario **ya aplicado** en la semana 1) van **dentro de
   `SEMANA_01`**, en `archivo/`, no en `fuentes/`.
2. `lab_ii_fisica_cuestionario_origen.md` (cuestionario I-V del 25-nov, marcas
   en español) va también a `SEMANA_01/archivo/`.
3. `nomina_lab_ii_fisica.csv` va a `SEMANA_01/fuentes/`, simétrico con
   `SEMANA_02/fuentes/`.
4. Se añade una regla al `.gitignore` para la nómina del Worker que quede en la
   **raíz** del curso (`cursos/LABORATORIO_II_FISICA/nomina_lab_ii_fisica.csv`):
   es dato personal y el repo es público. No se borra el archivo; solo se deja
   de versionar.

## Actividades
- Movimiento ejecutado con `mv` (sin `git mv`):
  - `index.html`, `lab_ii_fisica_cuestionario_alumno.html`,
    `lab_ii_fisica_cuestionario_docente.html` → `SEMANA_01/`
  - `lab_ii_fisica_cuestionario.md`, `lab_ii_fisica_cuestionario_respuestas.md`,
    `nomina_lab_ii_fisica.csv` → `SEMANA_01/fuentes/`
  - `lab_ii_fisica_cuestionario_2_origen.md`,
    `lab_ii_fisica_cuestionario_2_origen_respuestas.md`,
    `lab_ii_fisica_cuestionario_2_barajado.md`,
    `lab_ii_fisica_cuestionario_origen.md` → `SEMANA_01/archivo/`
  - `fuentes/` de la raíz eliminada con `rmdir` (ya vacía).
- md5 antes/después **idénticos** en los 10 archivos (movimiento sin pérdida).
- Verificación del par en su nueva ruta: `md_a_html --check` ok, 10 preguntas,
  `tiene_clave: true`, `entrega_url` presente.
- Regeneración real con `flujo_evaluacion_web.py --fuente …/SEMANA_01/fuentes/…`:
  escribe alumno, docente e `index.html` **en `SEMANA_01/`** y el índice lista
  solo ese cuestionario (mismos dos enlaces que el índice anterior).
- Los HTML regenerados **no** se conservaron: el conversor evolucionó desde el
  21-nov (CSS nuevo de aviso, navegación secuencial, bloques de código), así que
  regenerar cambiaba la plantilla del examen ya aplicado sin que nadie lo haya
  pedido. Se restauraron los originales desde `/tmp/opencode/lab2_web_backup/`
  y se comprobó que los md5 vuelven a ser los de antes. Conclusión medida: la
  diferencia era **del conversor, no del movimiento**.
- Publicador: `flujo_publicar_cuestionario.py --web-dir …/SEMANA_01 --dry-run`
  acepta la carpeta de semana (`_validar_web_dir`) y recolecta solo
  `*_alumno.html`. El default sigue apuntando a Ciberseguridad, así que publicar
  Lab II exige pasar `--web-dir …/web/SEMANA_01`.
- Convención de excluidas: para una fuente en `SEMANA_01/fuentes/` el archivo
  pasa a ser `SEMANA_01/revision/mal_dirigidas.json` (hoy no existe; ausente →
  lista vacía, sin fallo).
- El acta de la semana 1 **no** se movió: sigue en
  `resultados/acta_lab_ii_fisica_cuestionario.{csv,pdf}` porque
  `descargar_resultados` deriva su salida de `--salida`/`resultados/`, no de la
  ubicación de la fuente.
- Tests: `test_md_a_html.py` 320/320 · `test_publicar_cuestionario.py` 68/68 ·
  `test_flujo_acta_cuestionario.py` 21/21. Sin fallos.

### Hallazgos (no tocados en esta sesión)
- `SEMANA_02/fuentes/PRACTICA_2_Cuestionario.md` es una mina latente: usa
  `**Respuesta:**`/`**Pista:**`/`**Explicación:**` en español, que el parser de
  `md_a_html` **no** reconoce, así que esas líneas se concatenan a la última
  opción y la respuesta correcta acabaría impresa en el HTML de alumno. Además
  no tiene hermano `_respuestas.md`, así que una corrida por defecto (variantes
  `alumno,docente`) devuelve código 4. Ya estaba así antes del movimiento.
- Una corrida de `flujo_evaluacion_web.py` **sin `--fuente`** sigue sin ser
  segura, por razones ajenas a Lab II: además del caso anterior, el glob raíz
  incluye tres `.md` de `LABORATORIO_I_FISICA/evaluaciones/web/fuentes/`, que son
  material untracked intencional del usuario.
- `.gitignore`: añadida la regla `cursos/*/nomina_*.csv` (línea 88) con el mismo
  criterio de dato personal que `alumnos_*.csv`. Verificado con
  `git check-ignore -v`: `cursos/LABORATORIO_II_FISICA/nomina_lab_ii_fisica.csv`
  queda ignorado y desaparece de `git status`. El archivo **no** se borró: sigue
  en disco (duplicado de `SEMANA_02/fuentes/`).

## Pendientes
- **Siguiente paso acordado:** el contenido de `SEMANA_02/`
  (`fuentes/PRACTICA_2_Cuestionario.md`) se usará para elaborar el cuestionario
  de la semana 02 de Lab II de Física. La sesión se pausó aquí (2026-12-09) y se
  retomará más tarde. Antes de convertir nada, resolver el punto siguiente.
- Decidir qué hacer con `SEMANA_02/fuentes/PRACTICA_2_Cuestionario.md`:
  normalizar sus marcas a `**Answer:**`/`**Hint:**` y derivar el par
  fuente+clave antes de cualquier conversión, o archivarlo.
- Si se quiere regenerar el acta de la semana 1 con el layout nuevo, la nómina
  del Worker (`SEMANA_01/fuentes/nomina_lab_ii_fisica.csv`, una cédula por
  línea, sin cabecera) **no** sirve como `--lista`: hace falta derivar la CSV con
  cabecera como se hizo el 2026-11-24 (`.tmp/nomina_lab_ii_acta.csv`).
- Si en algún momento se republica el cuestionario de la semana 1, regenerar el
  HTML primero: la versión guardada es la del 21-nov y el conversor actual
  produce una plantilla distinta.
