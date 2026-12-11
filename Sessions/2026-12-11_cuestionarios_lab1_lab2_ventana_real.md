# 2026-12-11 — cuestionarios_lab1_lab2_ventana_real

## Tema
Ventana REAL de los cuestionarios de Laboratorio I (SEMANA_05) y Laboratorio II
(SEMANA_02): hoy 2026-12-11, **08:00–09:00 VET** (`12:00Z–13:00Z`), 60 minutos.

## Contexto
- Las ventanas de ayer eran de prueba (Lab II 08:00–09:00 del 10-dic; Lab I
  13:00–14:00 del 10-dic) y ya vencieron: `/salud` de ambos daba «ya terminó».
- La máquina se reinició de nuevo esta madrugada 04:44 (la anterior: ayer
  11:36). El gateway arrancó solo, reanudó desde el offset persistido
  `617387245` y polléa sano; NTP sincronizado (`NTPSynchronized=yes`), que es
  lo que el guardián del cierre automático exige a las 07:50.
- Nóminas sin cambios desde ayer: Lab I 2 estudiantes (mtime 10-dic 12:23),
  Lab II 3 (mtime 09-dic; idéntica en la ruta raíz y en `SEMANA_02/fuentes/`).
  Los `/salud` confirman inscritas 2 y 3 — coinciden.
- Los dos repos de Pages estaban PRIVATE (404) y las claves de Telegram
  `lab1_s05` / `lab2_s02` vivas desde ayer.

## Decisiones (usuario)
1. Examen de **ambos cursos hoy a las 08:00 VET**, duración **60 minutos**.
2. Preparativos ejecutados según el procedimiento documentado en la bitácora
   del 10-dic (despliegue con `--inicio/--fin` + `--auto-ocultar`; el flip de
   las páginas a las 08:00, no antes — decisión del 2026-11-20).
3. **(05:1x) El flip a PUBLIC de las dos páginas lo hará el usuario desde
   Telegram a las 08:00** (`/publicar lab1_s05` + `/confirmar`, y lo mismo con
   `lab2_s02`) — mantiene la revisión humana del dry-run; no se usa
   automatización.
4. **(05:1x) La nómina está completa**: Lab I 2 estudiantes, Lab II 3; no
   hay cambios que aplicar a los secretos `CEDULAS`.

## Actividades
- **Examen EN VIVO verificado (08:04 VET)**:
  - Auto-ocultación: el gateway ocultó `electronica` solo a las **07:50:25**
    («1 ocultado(s), 0 fallo(s), reloj fiable»). GitHub: PRIVATE ✓.
  - Flip por Telegram del usuario (journal 07:51–07:56): dos rechazos
    `code=2` fall-closed correctos antes de los éxitos —
    `/confirmar lab1_s05` con token **rancio** (07:51:58; no es bug:
    `_verificar_token` barre los 901 nonces de la ventana y un token de hace
    41 s habría casado — el pegado era de un mensaje anterior) y
    `/publicar lab_s02` (typo, 07:55:11). Éxitos: `preparar`+`confirmar` de
    `lab1_s05` (07:55:09) y de `lab2_s02` (07:56:51), ambos `code=0`.
  - Estados: repos `cuestionarios-lab1-s05` y `cuestionarios-lab2-s02`
    **PUBLIC**; `/salud` de ambos **`abierta:true`**, inscritas 2 y 3.
  - HTTP: ambas páginas alumno **200 con MISS/age 0** (directo al origen, sin
    caché rancia); barrera limpia (`const CLAVE`/`Explicación` ausentes,
    worker presente); sha256 servido == local en los dos cursos
    (`b887195b4334db37…`, `ff1d3cb97a7c50f9…`).
- **Preflight (05:00 VET)**: NTP ok · gateway activo (PID 859, NRestarts=0,
  offset reanudado) · nóminas 2/3 coincidiendo con `/salud` · repos PRIVATE.
- **Despliegue Lab I** (`env lab1_s5`): `status ok`, ventana
  `2026-12-11T12:00:00Z→13:00:00Z`, nómina 2, `auto_ocultar` **programada y
  guardada** (`ocultar_en 1796989800` = 07:50 VET, `sustituyo_pendiente
  False`).
- **Despliegue Lab II** (`env lab2_s2`): `status ok`, misma ventana, nómina 3,
  misma programación de ocultación (envolvente idéntica, no sobrescrita).
- **Verificación**: `/salud` de ambos → `abierta:false, motivo «todavía no
  empieza», inscritas 2 y 3`. Sonda `verificar_ventana_examen.py` de ambos →
  veredicto «ventana CERRADA» (correcto antes de la apertura), despliegues
  coinciden (sin código 4) y nómina aplicada (2/2, 3/3).
- **Actas generadas (09:2x VET), decisión del usuario: faltantes con 0**:
  - Descriptores de inasistencia (fuente única del 0, gitignored bajo
    `resultados/**`, precedente de noviembre):
    `LABORATORIO_I_FISICA/.../calificaciones_inasistencia.yaml` (ORTIZ
    V-09270123 y ZAMORA V-33570600) y
    `LABORATORIO_II_FISICA/.../calificaciones_inasistencia_s02.yaml` (GARCIA
    V-24535276 y SUAREZ V-33093899). `grupo: 1` por no traer la nómina
    columna de grupo (precedente noviembre); nombres de la nómina oficial.
  - **Fix de capa 3 en el camino**: `leer_lista` (actas) sólo entendía CSV con
    cabecera y la nómina real es el export sin cabecera `cédula APELLIDOS,
    NOMBRE` — el DictReader se comía al primer estudiante como cabecera y el
    descriptor fallaba con «no figura como faltante». Ahora detecta la ausencia
    de cabecera y parsea línea a línea con el mismo criterio que
    `_leer_nomina` del despliegue (aprendido el 10-dic). Tests:
    `test_descargar_resultados.py` **186/186** (+4: cédulas con cero a la
    izquierda, grupo None, línea sin cédula avisada).
  - Actas: `acta_practica_5_cuestionario.{csv,pdf}` (Lab I: 2 filas
    `sin_entrega` nota 0.00) y `acta_practica_2_cuestionario.{csv,pdf}` (Lab
    II: MALAVER 9/10 nota 9.00 `ok`, enviado 12:47:39Z dentro de ventana,
    justificaciones ok, `duracion_s` 2382, **`pegas` 3**; GARCIA y SUAREZ
    `sin_entrega` 0.00 con motivo+fecha+referencia en `avisos`). PDFs sanos
    según `verificar_pdf.py` (1 y 2 páginas, 0 errores/overfull/solapes).
  - De regalo del flujo: `justificaciones_<cid>.pdf` de ambos cursos (4 y 6
    páginas, sanos) — material para que el docente decida la `nota_definitiva`
    (relevante en Lab II por las 3 pegas de Malaver).

## Pendientes
- ~~**07:50 VET**~~ **HECHO**: gateway ocultó `electronica` a las 07:50:25
  (verificado arriba).
- ~~**08:00 VET**~~ **HECHO**: flip por Telegram del usuario y verificado
  (PUBLIC ×2, ventanas abiertas, HTTP 200 íntegro).
- **Cierre de ventana verificado (09:03 VET)**: `/salud` de ambos → «ya
  terminó». Entregas archivadas de hoy:
  - Lab II (`practica_2_cuestionario`): **1 de 3** — `V-33717614` (MALAVER
    ROSALES, MARÍA ANDREÍNA), grupo 01. Integridad comprobada sobre el JSON
    real: respuestas `A A D A D A B D A D` vs clave `A A D A D A A D A D` →
    falla solo P7, `nota: 9` coherente con 9/10; campos completos
    (`aciertos`, `duracion_s`, `enviado_en`, `justificaciones`, `nombre`,
    `pegas`, `total`). La cadena ventana→nómina→calificación→archivo queda
    probada con dato real.
  - Lab I (`practica_5_cuestionario`): **0 de 2** — el repo solo conserva la
    entrega de noviembre (`lab_i_fisica_cuestionario/V-33570600`). Los
    no-inscritos-fallidos (403 fuera de ventana, etc.) no dejan rastro en el
    repo de resultados: si el docente esperaba entregas, la verificación es
    con los estudiantes.
- ~~**Tras el examen**: re-publicar `electronica`~~ **HECHO y verificado
  (09:19 VET)**: el usuario cerró el ciclo por Telegram —
  `/ocultar lab1_s05` (09:08, code=0), re-publicación con dos rechazos
  fall-closed (`/confirmar` a secas y token rancio, ambos code=2),
  `/confirmar lab1_s05` exitoso (09:13), `/ocultar lab1_s05` (09:16),
  `/ocultar lab2_s02` (09:17, code=0), `/publicar` + `/confirmar
  electronica` (09:18–09:19, code=0). Estado final medido: `ELECTRONICA`
  **PUBLIC** (HTTP 200), `cuestionarios-lab1-s05` y `cuestionarios-lab2-s02`
  **PRIVATE**. Día cerrado.
- Candidatos heredados (no bloquean): estudio de secretos en el journal;
  `/confirmar`-fija-ventana.
