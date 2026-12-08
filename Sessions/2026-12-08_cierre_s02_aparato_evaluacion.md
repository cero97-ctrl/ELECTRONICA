# 2026-12-08 — cierre_s02_aparato_evaluacion

## Tema
cierre_s02_aparato_evaluacion

## Contexto
- S03 quedó cerrado y con aparato de evaluación completo (sesión 2026-12-07).
  S02 (cuestionario de ciberseguridad ya presentado el 2026-11-30) NO tenía
  aparato equivalente: sin actas por rol, sin `acta_semana_02`, sin PDF de
  justificaciones en formato nuevo, sin libro de notas definitivas, y con las
  4 Workers `_s2` aún ABIERTAS (`abierta:true`) ocho días después del examen.
- Hechos medidos antes de actuar (solo lectura):
  - 10 entregas archivadas en `cero97-ctrl/cuestionarios-resultados@main`:
    Rojo/G1 = 2 (notas 7, 8), Azul/G2 = 0 válidas (los 3 entregaron al Worker
    Legal → mal dirigidas), Púrpura/G3 = 3 (notas 10, 10, 10), Legal/G4 = 2
    válidas (notas 8, 8) + 1 sin entrega (V-31157199 Alfonzo).
  - La clave de las 4 variantes S02 es `AAAAAAAAAA` (todo-A). Los tres 10/10 de
    Púrpura respondieron "A" en las diez: con esa clave el 10 no distingue
    acierto de azar. Ya estaba anotado en la bitácora 2026-12-06.
  - Las 10 notas recalculadas contra la clave vigente COINCIDEN → `revisar=0`.
  - Los JSON de S02 ya traen `pegas` y `duracion_s`, así que las columnas
    `copy+paste` y `Dur.` se pueblan solas.
  - Regresión: `54bd9a2` reescribió `comparar_justificaciones.py` (API nueva S03)
    y borró los helpers que consumía `detectar_copias_informes_grupos.py`
    (flujo S02 de huellas literales), dejándolo con `AttributeError`.

## Decisiones (usuario)
1. **Alcance S02 = aparato de evaluación completo** (elegido): cerrar Workers,
   listas por rol, 4 actas por rol con `Final`/`copy+paste`/`Dur.`, PDF de
   justificaciones, `acta_semana_02`, libro de notas definitivas y comparación
   cruzada.
2. **Anomalías = aplicar la regla ya registrada**: las 3 mal dirigidas de G2
   quedan excluidas de las actas y listadas aparte; la no-entrega de G4 aparece
   como faltante. Decisión de recuperación queda al docente.
3. **Clave todo-A**: NO se toca el cuestionario presentado. Se genera el acta con
   la clave vigente (la que usó el Worker) y se deja CONSTANCIA determinista en
   el acta (aviso global + marca en las filas cuyo patrón es la letra dominante
   en todas las respuestas) Y en la bitácora. El usuario confirmó «las dos
   cosas, y de forma determinista».
4. **Comparación cruzada con las 3 mal dirigidas: DEJARLAS DENTRO.** El informe
   no califica ni imprime nota, solo compara texto; sacarlas borraría del único
   análisis cruzado a 3 alumnos. El acta SÍ las excluye. Confirmado por el usuario.
5. **Regresión `detectar_copias`: restaurar el módulo.** Se restaura
   `comparar_justificaciones.py` de `54bd9a2^` como módulo congelado
   `tabla_justificaciones.py`, se repunta el import y su test (87/87). Elegido
   por el usuario frente a refactor o retiro.
6. **Cierre de Workers por el flujo** (no wrangler directo): redespliegue con
   `--fin` en el pasado y `--sin-auto-ocultar`.

## Actividades
- **F0** — bitácora creada; `bitacoras.py check` = ok; `estado_sesion.py check` = ok.
- **F1 — dataset congelado.** Snapshot de rutas (2/0/3/5=10) en
  `.tmp/s02_cierre/`. Desplegadas las 4 Workers con ventana pasada
  (`--inicio 2026-11-30T14:30:00Z --fin 2026-11-30T15:30:00Z
  --sin-auto-ocultar`, envs `s2`/`s2_azul`/`s2_purpura`/`s2_legal`, los 4
  `code 0`). Verificado: `/salud` ×4 → `abierta:false` ("ya terminó");
  `verificar_ventana_examen.py` → código 2; snapshot de rutas idéntico
  antes/después (cerrar no alteró nada).
- **F2 — regresión reparada.** `git show 54bd9a2^:execution/comparar_justificaciones.py`
  → `execution/tabla_justificaciones.py` (819 líneas, cabecera que lo marca
  CONGELADO y explica la historia). Repuntado el import en
  `detectar_copias_informes_grupos.py` (`import tabla_justificaciones as C`) y
  su docstring; actualizadas las 2 referencias en
  `directives/detectar_copias_informes_grupos.yaml`; añadido el test al
  inventario de `AGENTS.md`. `test_detectar_copias_informes_grupos.py` = 87/87.
  Confirmado que ningún otro módulo importa el viejo; el flujo S03 usa
  `comparar_justificaciones.py` por subprocess (COMPARADOR), intacto.
- **F3 — mal dirigidas como dato compartido (3 capas) + constancia todo-A.**
  - Capa 3 nueva `execution/exclusiones_entregas.py`: `ruta_mal_dirigidas`
    (convención `<fuente>.parent.parent/revision/mal_dirigidas.json`),
    `ruta_por_semana` (la misma vista desde la semana, para el consolidado),
    `clave_registro` (normaliza la cédula con la regla del Worker),
    `leer_mal_dirigidas` (JSON roto/regla incompleta = `ExclusionError` código 3;
    ausente/None = lista vacía; duplicadas colapsan) y
    `filtrar(registros, reglas, cuestionario) -> (validos, excluidos)` con la
    invariante válidos+excluidos==entrada, más `reglas_para` y
    `cedulas_mal_dirigidas`.
  - `descargar_resultados.py`: `--mal-dirigidas` (default por convención);
    filtra ANTES de `marcar_copias`/`comparar`; reporta `excluidas` en el JSON;
    avisa de reglas que no casan con ninguna entrega; caja «Entregas mal
    dirigidas (excluidas)» en el acta. Constancia todo-A: helper
    `letra_dominante` (desempate alfabético determinista) + `\textdagger` en la
    fila que respondió la letra dominante en todas las preguntas, SOLO si la
    clave es degenerada (`barajar_cuestionario._clave_degenerada`), + caja
    «Clave degenerada (aviso)». No cambia `estado` ni nota; el CSV no gana
    columnas (esquema fijo).
  - `tabla_justificaciones.py` re-exporta `ruta_mal_dirigidas`/`clave_registro`/
    `leer_mal_dirigidas` desde el módulo nuevo (una sola implementación;
    `ExclusionError` envuelto en su `ComparacionError`).
  - `acta_semana.py`: `--mal-dirigidas` (default por convención de la semana) y
    anotación de los faltantes mal dirigidos en la caja «Sin entrega»
    (`anotacion`), porque el semanal consolida CSV que ya los excluyeron.
  - Capa 2 `flujo_acta_cuestionario.py`: reenvía `--mal-dirigidas` en el acta
    simple y en `--consolidar`.
  - Capa 1 `directives/acta_cuestionario.yaml`: input, contrato, edge cases
    (mal dirigida; clave degenerada) y references del `consolidar_semana`.
  - Tests: nuevo `execution/test_exclusiones_entregas.py` (37 aserciones) y
    extensiones de `test_descargar_resultados.py` (170), `test_acta_semana.py`
    (84) y `test_flujo_acta_cuestionario.py` (21). Un test cazó un fallo
    defensivo real (el † no dependía de que la clave fuese degenerada) y se
    corrigió la fuente, no el test.
  - Verificación e2e con datos reales a `.tmp/`: Legal → 2 entregas, 3
    excluidas, `a_revisar=0`, único faltante Alfonzo, PDF 0 `!`/0 overfull;
    Púrpura → 3 entregas, las 3 con †, caja de clave degenerada.
- **F4 — listas y actas por rol.** Creado `alumnos_roles_s2.csv` (misma partición
  2/3/3/3 que S03). `dividir_nomina_por_rol.py` → `SEMANA_02/listas/`
  (`alumnos_<rol>.csv` + `grupo_<N>.csv`, 2/3/3/3=11). Generadas las 4 actas con
  `flujo_acta_cuestionario.py` (repo `cero97-ctrl/cuestionarios-resultados@main`,
  lista `grupo_N.csv`, convención de mal dirigidas): Rojo 2, Azul 0, Púrpura 3,
  Legal 2 (+3 excluidas); `revisar=0` en las cuatro; 4 PDF de acta + 4 de
  justificaciones, todos con 0 `!` y 0 `Overfull \hbox`.
  - **Fallo real cazado y corregido (Púrpura):** el PDF de justificaciones
    abortaba con `Unicode character ≥ (U+2265)`. El `≥` venía de la
    justificación escrita por dos alumnos (no de la fuente), y `_tex` solo
    escapaba ASCII especiales. Es la trampa 21 de `.agent/latex.md`.
    - Se extrajo el mapa canónico a `execution/latex_unicode.py` (definición
      ÚNICA; `generar_material_curso.py` ahora lo importa en vez de duplicarlo)
      y `_tex` lo aplica DESPUÉS del escape (sus `$`/`\` no se re-escapan).
      `test_generar_material_curso` = 124/124 intacto.
    - Segundo fallo: un hash de 64 hex en una justificación de Legal producía
      overfull de 79 pt (trampa 11). Nuevo `_tex_partible` (solo para texto
      libre de justificaciones) inserta `\allowbreak{}` cada 28 caracteres
      dentro de tokens sin espacios; la prosa normal no cambia. Marcador NUL
      para no chocar con el escape.
    - `test_descargar_resultados` = 182/182 (mapa Unicode + cortes de token).

- **F5 — acta semanal y comparación cruzada.** Con las 4 actas por rol como
  entrada:
  - `flujo_acta_cuestionario.py --consolidar --semana 2 --curso CYBERSEGURIDAD
    --actas-dir .../actas_grupo --listas-dir .../listas --salida-dir .../SEMANA_02`
    → `acta_semana_02.{tex,pdf}`: 7 entregas válidas, 4 grupos, `a_revisar=0`,
    0 `!`, 0 overfull. Las 3 mal dirigidas no entran a la tabla pero sí aparecen
    anotadas como faltantes ("no se compara contra la clave Legal"), y
    `V-31157199` (Alfonzo) aparece como `Sin entrega` del grupo 4.
  - `flujo_comparar_justificaciones.py` con las 4 fuentes S2 → 10 entregas
    (mal dirigidas **incluidas**), 4500 comparaciones, **0 pares** sobre 0,85,
    0 caracteres perdidos. Calibración: el máximo es 82,5 % y es *mismo grupo*
    (Rojo p3 vs Rojo p3); entre grupos queda por debajo. El CSV de pares sale
    solo con cabecera, que es correcto cuando no hay ninguno.
  - **Tercer fallo cazado (tabla de entregas del PDF cruzado):** con
    `\begin{tabular}{llllrrr}` el ancho de Rol/Nombre lo fijaba la celda más
    larga y la tabla daba `Overfull \hbox (20,75pt)`. Se pasaron ambas a `p{}`
    (`p{3,1cm}` y `p{4,3cm}` con `>{\raggedright\arraybackslash}`) y se recortó
    el `\tabcolsep` de los bordes con `@{}`: 0 overfull. Test nuevo en
    `test_comparar_justificaciones` (76 aserciones) que prohíbe volver a `llllrrr`.

- **F6 — notas definitivas (COMPLETADO).**
  - **Decisión nueva del usuario (2026-12-08):** las 7 entregas válidas
    conservan la nota del acta tal cual (7, 8, 8, 8, 10, 10, 10); las 3 mal
    dirigidas quedan **sin nota** en el libro Azul (confirmado tras mostrar el
    solape medido: son 3 de los 4 «faltantes»); el único 0.0 explícito es
    **V-31157199 (Derek Alfonzo)** por no entrega a ningún Worker.
  - Capa de decisión: descriptor
    `SEMANA_02/calificaciones_inasistencia_s02.yaml` (gitignored, fuente única
    del 0.0 de Derek) + lotes `.tmp/s02_cierre/notas_{rojo,purpura,legal}_s02.csv`.
  - Refuerzo de capa 2 en `flujo_registrar_nota_definitiva.py`: `_comando_acta`
    extraída (función pura testeable) y ahora reenvía **`--mal-dirigidas` y
    `--calificaciones`** al regenerar el acta (sin eso el acta regenerada no es
    la revisada). Test `test_flujo_registrar_nota_definitiva.py` = 25/25;
    `AGENTS.md` actualizado (25 aserciones + línea del flujo).
  - Hecho y VERIFICADO: acta Legal regenerada con el descriptor (Derek entra
    como `sin_entrega`, cobertura 3/3 cerrada, 0 `!`/0 overfull); libros y
    `--regenerar` OK para Rojo (2), Púrpura (3), Legal (3) — todas las cédulas
    con `Final` verificada en su acta; acta semanal regenerada:
    7 entregas + 1 calificada con 0, 8 notas finales, promedio final 7,62,
    las 3 mal dirigidas siguen anotadas como faltantes sin nota.
  - Verificación final del PDF semanal `acta_semana_02.pdf`: **0 `!` y
    0 overfull**; el 0.00 de Derek aparece en el acta; los 4 daggers y la caja
    «Clave degenerada (aviso)» de Púrpura siguen intactos. Cobertura del
    semanal: 7 entregas + 1 calificada con 0 = 8 notas finales, promedio final
    7,62; las 3 mal dirigidas siguen anotadas como faltantes SIN nota (la
    decisión del usuario las deja fuera del libro Azul).
- **Revisión del usuario (2026-12-08, tras el push):** revisó los PDFs
  resultantes del ajuste (actas por rol, semanal, comparación cruzada) y
  confirmó «todo cuadra». Tema cerrado sin observaciones pendientes.
- **F7 — cierre.** `bitacoras.py check` = ok; `estado_sesion.py check` = ok.
  Commit selectivo de los 4 archivos del tema (código + test + AGENTS.md +
  bitácora); los artefactos generados (`resultados/**`, fuentes web,
  descriptor de inasistencias) viven en rutas gitignored y no viajan. Push
  con `git push` a secas (nunca `update_repo.sh`: los dos untracked
  intencionales de Lab I siguen en el árbol).

## Pendientes
- (Nada abierto de este tema. F7 cierre hecho; los pendientes acordados de
  otras sesiones que NO se tocaron siguen pendientes.)