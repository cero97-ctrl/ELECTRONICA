# 2026-11-30 — comparar_justificaciones_s02_entregas

## Tema
Generar la tabla privada de comparación de justificaciones de SEMANA_02 ya con
las entregas archivadas por los cuatro Workers `_s2`, y tratar las entregas
archivadas en el Worker equivocado.

## Contexto
- El usuario informó que todos los estudiantes presentaron el cuestionario S02.
- El flujo de comparación estaba preparado desde 2026-11-27 y parametrizado el
  2026-11-29 para S03; los cambios de esa fecha siguen sin commitear.
- No hay entregas `_s3` todavía; esta sesión es solo S02.

## Decisiones (usuario)
1. Generar la comparativa con las entregas reales archivadas, sin publicar nada
   ni calificar automáticamente: el veredicto lo escribe el profesor.
2. Las tres entregas del grupo 2 archivadas en Legal se **marcan como mal
   dirigidas**: se excluyen de la comparación y se listan aparte con aviso.
   No se aceptan como Legal `ok`, no se espera su reentrega para publicar la
   tabla y no se comparan con la clave Azul.
3. No se autorizó commit/push ni publicación de S02/S03 en esta sesión.

## Actividades
- `estado_sesion.py check` → `ok`. Creada esta bitácora antes de investigar.
- Archivo `cero97-ctrl/cuestionarios-resultados` consultado: 10 JSON `_s2`
  archivados hoy (2 rojo, 3 púrpura, 5 legal), 0 azul. El Worker azul responde
  `/salud` con `ok:true`, `inscritas: 11`, ventana abierta; el HTML alumno
  lleva la URL correcta `...worker-s2-azul...`.
- Primera generación: Markdown con 100 filas, pero el PDF falló con
  `Unicode character ​ (U+200B)` y `≥ (U+2265)` escritos por estudiantes.
  Corregido en `execution/comparar_justificaciones.py` con la función pura
  `unicode_a_texto()` (invisibles y operadores → ASCII) aplicada dentro de
  `celda_tex()` antes del escape de `descargar_resultados._tex`.
- Según `docs/semana_02.tex`, los roles son G1 Rojo, G2 Azul, G3 Púrpura,
  G4 Legal. Las 3 entregas bajo `rol_legal_cuestionario_s2/grupo_02` son de
  estudiantes del grupo 2 (Azul): usaron el enlace/clave Legal (las cédulas
  exactas viven solo en `revision/mal_dirigidas.json`, privado e ignorado por
  git). Además falta un estudiante del grupo 4 / Legal sin entrega (cédula en
  la nómina, privada).
- La decisión del usuario se convirtió en **dato**, no en lógica del chat:
  `cursos/CYBERSEGURIDAD/evaluaciones/web/SEMANA_02/revision/mal_dirigidas.json`
  (ignorado por git) con tres reglas `cuestionario:cedula` + grupo/rol real +
  motivo. La capa 3 lee ese archivo por convención (`<SEMANA>/revision/`) o por
  `--mal-dirigidas`; una regla rota falla con código 3, nunca excluye a medias.
- Funciones puras nuevas en la capa 3: `ruta_mal_dirigidas()`,
  `clave_registro()`, `leer_mal_dirigidas()`, `markdown_mal_dirigidas()` y
  `latex_mal_dirigidas()`. `cargar_entregas()` excluye ANTES de descargar y
  devuelve `(registros, descartados, fuera)`. La capa 2 reenvía `--mal-dirigidas`
  y verifica que el Markdown declare `> mal dirigidas: N`. Directiva actualizada.
- `execution/test_comparar_justificaciones.py`: **80/80** (14 aserciones nuevas:
  normalización de clave, lectura/deduplicación/rechazo de reglas, exclusión
  antes de validar, y avisos en Markdown/LaTeX).
- Tabla final: `filas: 70`, `entregas: 7`, `descartados: []`, `mal_dirigidas: 3`,
  código 0. PDF con 0 líneas `!`; 43 `Overfull \hbox` cosméticos (columnas
  `p{}` con texto largo, no error). Markdown byte-idéntico al regenerar.
  Salidas y archivo de reglas ignorados por git. `--check` de S03 sigue igual.
- El usuario confirmó que lo que quiere ver es **qué respondieron y cómo
  justificaron** los estudiantes. Se le recomendó `comparativa_justificaciones.pdf`
  (58 páginas, A4): columnas «Respuesta» y «Justificación del estudiante» frente
  a la referencia, con veredicto en blanco. El acta solo da nota y cobertura,
  no el texto. El bloque Azul sale vacío; al final va el aviso de las 3
  entregas mal dirigidas y la falta de un estudiante del grupo 4.
- El usuario preguntó si los roles son grupos. Confirmado en `curso.yaml`:
  4 grupos fijos, un rol por grupo, rotación de una posición al inicio de cada
  fase (fase 1 = semanas 1-3, fase 2 = 4-5, fase 3 = 6-7, fase 4 = 8-9; fase 5
  sin roles). En S02: G1 Rojo, G2 Azul, G3 Púrpura, G4 Legal. El cuestionario
  es individual, pero se responde con la clave del rol que toca al grupo.
- El usuario preguntó la distribución de S03. Confirmado por la función pura y
  por `docs/semana_03.tex`: semana 3 sigue en fase 1, así que G1 Rojo, G2 Azul,
  G3 Púrpura, G4 Legal (igual que S02). La rotación llega en semana 4 (fase 2):
  G1 Azul, G2 Púrpura, G3 Legal, G4 Rojo.
- El usuario preguntó si eran 3 fases. Corrección con fuente: `curso.yaml`
  declara **5 fases** (1: semanas 1-3, 2: 4-5, 3: 6-7, 4: 8-9, 5: semana 10).
  `fase_con_roles: [1, 2, 3, 4]`: las 4 primeras tienen roles de grupo y la
  última es individual. No hay una configuración de 3 fases.

## Pendientes
- El profesor debe decidir qué hacer con el estudiante del grupo 4 sin entrega
  y con la reentrega de los tres estudiantes del grupo 2 si la requiere. No se
  ha tocado el acta ni la nota; la tabla solo apoya la revisión manual.
- Para deshacer la exclusión: borrar `revision/mal_dirigidas.json` y regenerar.
- No publicar S02 ni S03.
- (Resuelto 2026-11-30, sesión `detectar_copias_informes_grupos`): el usuario
  autorizó el commit+push del código al repo público; las tablas con datos
  personales siguen ignoradas por git y viajan solo al repo privado. Ver
  `Sessions/2026-11-30_detectar_copias_informes_grupos.md`.
