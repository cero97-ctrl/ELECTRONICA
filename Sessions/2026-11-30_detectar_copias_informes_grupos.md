# 2026-11-30 — detectar_copias_informes_grupos

## Tema
Buscar huellas **literales** de los informes `semana_02/**` de los cuatro grupos en
las justificaciones del cuestionario S02, como pista privada para revisión docente.
No califica, no publica y no decide autoría.

## Contexto
- El aviso de S02 pedía estudiar el material del repositorio del curso y **no
  consultar los repositorios donde los grupos guardan sus informes**.
- El comparador `comparar_justificaciones.py` solo compara alumno contra alumno;
  no mira contra el corpus de informes. Faltaba una capa determinista para eso.
- Los cuatro repos y sus SHAs ya estaban fijados al primer envío `_s2`
  (2026-11-30T15:03:16Z) en `.tmp/evaluacion_informes_grupos/descriptor.yaml`.
- El repo es público; la tabla de señales debe quedar en `revision/`, ignorada
  por git, igual que la comparativa existente.

## Decisiones (usuario)
1. El resultado son **señales**, no veredicto de autoría: `sin huella` no demuestra
   que la justificación salió de la mente del estudiante; el veredicto queda en
   blanco y lo escribe el profesor.
2. Sensibilidad conservadora: shinglas de **15 palabras** consecutivas; `huella
   literal fuerte` con **≥2 spans** o **1 span de ≥30 palabras**; `indeterminada`
   con 1 span de 15–29; `sin huella` en el resto.
3. El corpus es solo `semana_02/**` de los cuatro repos, fijado por SHA. Quedan
   fuera `cursos/CYBERSEGURIDAD/**`, el enunciado, las claves (`_respuestas.md`,
   `_original_con_respuestas.md`, `banco_preguntas.yaml`), `secretos.txt` y
   `*.pem`/`*.key`/`*.p12`.
4. Las 3 entregas del grupo 2 archivadas en Legal siguen excluidas como mal
   dirigidas (las cédulas exactas viven solo en `revision/mal_dirigidas.json`,
   privado), sin calificar ni publicar.
5. Sin commit, push ni publicación sin autorización explícita. No se toca
   `cursos/LABORATORIO_I_FISICA/practicas/web/` ni `publicar_lab1_practicas_web.sh`.
6. (Misma fecha, tras presentar resultados) El usuario autorizó commit+push del
   **código** al repo público para poder visualizar los entregables, con dos
   condiciones acordadas: (a) las tablas de señales/comparativa
   (`revision/*.md|json`, ignoradas por git) se suben al repo **privado**
   `cero97-ctrl/cuestionarios-resultados` en una carpeta `revision_docente/`
   aparte de `resultados/` (que escribe el Worker), para que GitHub las
   renderice sin exponer cédulas; (b) las bitácoras que viajan al repo público
   se anonimizan: cédulas y nombres → referencias genéricas; el detalle exacto
   queda solo en los archivos privados.

## Actividades
- Se creó la arquitectura de 3 capas:
  - `directives/detectar_copias_informes_grupos.yaml` (SOP y corpus declarado).
  - `flujo_detectar_copias_informes_grupos.py` (materializa el corpus, invoca la
    capa 3 y verifica cabecera privada, filas, límite epistémico y rutas).
  - `execution/detectar_copias_informes_grupos.py` (núcleo puro: normalizar,
    shinglas, spans maximales, clasificar; descarga de `semana_02/**` por SHA con
    caché; reutiliza `_gh` de `evaluar_informes_grupos` y las reglas de
    `comparar_justificaciones`).
- `execution/test_detectar_copias_informes_grupos.py`: 81 aserciones, sin red.
- Diagrama ISO 5807 generado en
  `docs/AGENTE_IA/detectar_copias_informes_grupos_flujo.{tex,pdf}` (3 páginas,
  0 errores, 0 solapes).
- Flujo ejecutado: `filas: 70`, `entregas: 7`, `mal_dirigidas: 3`,
  `descartados: 0`, `documentos: 67` (G1 9, G2 14, G3 36, G4 8), código `0`.
- Señales: **68 `sin huella`, 2 `indeterminadas`, 0 `huella literal fuerte`**.
  Las dos indeterminadas son del mismo estudiante del grupo 3 contra el repo de
  su propio grupo (identidad en la tabla privada):
  - P3: 24 palabras en `semana_02/informe.md` (11,1 % de la justificación).
  - P7: 21 palabras en `semana_02/scripts/nonces.py` (9,8 %).
- Salidas privadas (ignoradas por git) en
  `cursos/CYBERSEGURIDAD/evaluaciones/web/SEMANA_02/revision/`:
  `detectar_copias_informes_grupos.md` y `.json`.
- Determinismo verificado: segunda corrida con la caché produjo los mismos bytes
  en Markdown y JSON.
- `python3 execution/estado_sesion.py check` y `python3 execution/bitacoras.py check`
  dieron `veredicto_global: ok`.
- Commit+push ejecutado tras la autorización del usuario: `9db6490` en
  `origin/master` (13 ficheros: 3 capas del detector, 2 tests, diagrama,
  cambios de `comparar_justificaciones` y las 3 bitácoras anonimizadas). El
  material de Laboratorio I (`cursos/LABORATORIO_I_FISICA/practicas/web/`,
  `publicar_lab1_practicas_web.sh`) quedó fuera del staging por instrucción.
- Tablas privadas subidas al repo privado `cero97-ctrl/cuestionarios-resultados`
  para visualizarlas renderizadas en GitHub: `revision_docente/README.md`,
  `revision_docente/SEMANA_02/comparativa_justificaciones.md` y
  `revision_docente/SEMANA_02/detectar_copias_informes_grupos.md`, verificadas
  byte a byte (SHA-256) contra las copias locales. La carpeta `resultados/`,
  que escribe el Worker, no se toca; el repo sigue `PRIVATE`.

## Pendientes
- El profesor debe revisar a mano las dos filas `indeterminada` y escribir el
  veredicto en la tabla privada.
- Sigue abierta la decisión docente sobre el estudiante del grupo 4/Legal sin
  entrega y sobre si se exige reentrega a los 3 del grupo 2 mal dirigidos.
- Commit+push del código al repo público y subida de las tablas `.md` privadas
  a `revision_docente/SEMANA_02/` del repo privado `cuestionarios-resultados`,
  autorizados y ejecutados en esta sesión (ver decisión 6).
- Si se quisiera cubrir S03, hace falta otra ejecución con `--semana SEMANA_03`,
  su propio corpus y sus SHAs; no se asume por defecto.
