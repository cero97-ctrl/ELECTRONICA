# 2026-12-07 — calificacion_s03_y_comparacion_cruzada

## Tema
Calificación definitiva de S03 y comparación cruzada de justificaciones entre roles.

## Contexto
- S03 (Ciberseguridad, 4 roles) se rindió el 2026-12-06; el Worker archivó 11 entregas
  (2 rojo, 3 azul, 3 púrpura, 3 legal), todas 10/10 en la selección múltiple.
- El acta compara justificaciones solo dentro de cada grupo (`marcar_copias`), así que
  no puede ver una copia entre roles distintos. Los 4 roles son exámenes distintos:
  medido sobre los 40 enunciados, ningún par alcanza 0,60 de similitud; luego una prosa
  idéntica entre roles no puede venir de responder la misma pregunta.
- Se necesitaba una herramienta repetible (3 capas) que comparara texto contra texto y
  un informe para que el docente decidiera la nota definitiva.

## Decisiones (usuario)
1. La nota definitiva la decide el docente tras leer las justificaciones; el asistente
   no la fija por su cuenta.
2. Criterio elegido para S03: **10.0 a los 11 alumnos**. Las 110 justificaciones son
   correctas y explican la opción elegida; las diferencias son de profundidad y
   trazabilidad (Caballero P7 telegráfica; Alfonzo P5 con cierre truncado; Rodríguez sin
   rutas ni hashes del repositorio) y se registran como observación, no como rebaja.
3. El cruce entre roles es un **indicio**, no un veredicto: copiar una definición del
   repositorio es legítimo y `pegas` no es prueba de copia.

## Actividades
- Capa 3 `execution/comparar_justificaciones.py`: compara todas las justificaciones
  contra todas, sin alinear por número de pregunta; excluye los ítems de
  `justificacion_evidencia` por rol, normaliza el espaciado con la regla del acta y
  aplica umbral inclusivo (0,85 por defecto). Reporta `pares`, `por_estudiante` y
  `cercanos` (calibración por debajo del umbral, para distinguir «nadie copió» de «no se
  midió»). Emite CSV, TeX y PDF; traduce los caracteres que pdflatex no compone y cuenta
  los perdidos.
- Capa 2 `flujo_comparar_justificaciones.py`: reenvía flags, verifica que el CSV tenga
  exactamente tantas filas como pares, que el `.tex` cierre y que el PDF exista;
  trazabilidad en `run_state` + `sesion_log`; códigos 0/1/3/4/5.
- Capa 1 `directives/comparar_justificaciones_cruzadas.yaml` (5 pasos, 10 casos límite,
  contrato y privacidad).
- Tests `execution/test_comparar_justificaciones.py`: 74 aserciones, sin red. Cubren
  determinismo con las fuentes en orden invertido, exclusión de la auto-comparación,
  umbral inclusivo, calibración y `--check` de las 4 fuentes reales.
- Ejecución sobre S03: 11 entregas → 110 justificaciones → **5500 comparaciones → 0
  pares ≥ 0,85**. Máximo real 0,5049 (Púrpura P9, mismo grupo); el mejor par entre roles,
  0,4875 (Azul P2 vs Legal P6). Informe en `SEMANA_03/comparacion_cruzada.{csv,tex,pdf}`
  (2 páginas, 0 errores, 0 overfull).
- Lectura de las 110 justificaciones: todas correctas. Puntos débiles documentados:
  Caballero P7 (107 caracteres, cita la regla sin explicar el hueco 30/50 min), Alfonzo
  P5 (cierre truncado) y Rodríguez (ensayo correcto sin rutas ni hashes).
- Registro de notas: 4 lotes `cedula,nota,observaciones` →
  `flujo_registrar_nota_definitiva.py --acta ... --notas ... --regenerar --fuente ...`,
  uno por rol. Los 4 libros `notas_definitivas_<cuestionario>.csv` quedan en
  `SEMANA_03/actas_grupo/`; las 4 actas se regeneran y muestran
  `nota_definitiva=10.00` en las 11 filas.
- Consolidación semanal: `flujo_acta_cuestionario.py --consolidar --semana 3 ...` →
  `acta_semana_03.{tex,pdf}`, 11 filas, `notas_finales=11`, `promedio_final=10.0`,
  `a_revisar=0`, 1 página, 0 errores y 0 overfull.
- `AGENTS.md`: nueva entrada del test y del flujo en Commands.

## Corrección posterior (misma sesión): aviso del informe de justificaciones

- Al revisar la tabla del acta se detectó que los `justificaciones_*.pdf` imprimían
  «La extbfnota preliminar…» y «columna extbfFinal»: `latex_justificaciones` escribía
  `\textbf{...}` dentro de un string **no raw**, y Python convirtió `\t` en tabulador
  (escape válido, por eso no emite `SyntaxWarning`). El `.tex` compilaba sin un solo `!`,
  así que ningún test lo veía.
- Corregido duplicando la barra (`\\textbf`) en las 3 líneas afectadas.
- Nuevo test `test_tex_justificaciones` (148 aserciones en total): comprueba los tres
  `\textbf` literales y que el fuente no tenga tabuladores. Verificado que **falla** con
  el código anterior (4 aserciones) y pasa con el arreglo.
- Los 4 `justificaciones_*.pdf` y las 4 actas se regeneraron; el texto ahora dice «La
  nota preliminar», «La definitiva» y «columna Final». 0 errores, 0 overfull.
- Consolidación semanal repetida: 11 entregas, `notas_finales=11`, `promedio_final=10.0`,
  `a_revisar=0`, 0 overfull.
- Documentado el caso en `.agent/python.md` (entrada 2): los escapes válidos (`\t`, `\b`,
  `\f`, `\v`) corrompen el LaTeX en silencio, y la huella para detectarlo es el tabulador.


## Pendientes
- **Bug del dry-run** en `flujo_registrar_nota_definitiva.py`: con `--dry-run` y sin
  libro previo, `_verificar_libro` falla con código 1 porque el libro no se escribe. Un
  dry-run debería validar sin exigir el artefacto. Corregir y añadir aserción (no se tocó
  en esta sesión para no mezclar con la calificación).
- **Desfase de reloj (RTC +5h52m al arrancar)**: causa raíz del cierre automático
  temprano de S03. Valorar `systemd-time-wait-sync` y corregir `oculta_en` en
  `.tmp/visibilidad_ventanas.json`. Requiere decisión y permisos de sistema.
- No usar `update_repo.sh` mientras existan los dos untracked intencionales de Lab I
  (`cursos/LABORATORIO_I_FISICA/practicas/web/`, `publicar_lab1_practicas_web.sh`):
  commit selectivo.
- S03 sigue privado (`cuestionarios-ciberseguridad-s03`, `has_pages:false`); ELECTRONICA
  público. No hay acción pendiente.
