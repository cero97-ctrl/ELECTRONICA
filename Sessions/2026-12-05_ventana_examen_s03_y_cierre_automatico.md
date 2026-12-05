# 2026-12-05 — ventana_examen_s03_y_cierre_automatico

## Tema
ventana_examen_s03_y_cierre_automatico

## Contexto
- El cuestionario S03 de Ciberseguridad ya está publicado en
  `cero97-ctrl/cuestionarios-ciberseguridad-s03` (Pages `built`, 4 HTML de alumno
  en 200) y el usuario lo acaba de devolver a público hoy.
- Los 4 Workers `s3*` se desplegaron el 2026-11-29 **sin** `VENTANA_INICIO`/
  `VENTANA_FIN`, así que su `/salud` decía `ventana.abierta: true`: aceptaban
  entregas 24/7 y cada alumno tiene **un solo intento**. La ocultación automática
  del repo tampoco estaba armada (`.tmp/visibilidad_ventanas.json` vacío).
- El usuario fijó la fecha del examen: **lunes 2026-12-07, 10:40 → 11:40**
  (hora de Caracas, UTC−4).

## Decisiones (usuario)
1. **Sí cerrar las entregas hoy** redesplegando los 4 Workers con la ventana,
   sin tocar la página: la S03 sigue pública porque el usuario tiene que hacerle
   modificaciones.
2. **No ocultar la página S03 ahora** (petición explícita): se necesita visible
   para editar. El ocultado de `electronica` es otra cosa y sí se arma solo.
3. Añadir **dos verificaciones automáticas** para el lunes: 10:20 (pre-examen) y
   10:32 (confirmar el ocultado).

## Actividades
- Verificado antes de desplegar: `wrangler whoami` autenticado (OAuth,
  cuenta `Cero2k6@gmail.com`), árbol git limpio salvo los 2 untracked
  intencionales, `estado_sesion.py check` = `ok`.
- **Corrección de un supuesto previo:** `cursos/*/evaluaciones/web/**` está en
  `.gitignore:75` y `git ls-files` devuelve **0** archivos de `SEMANA_03/`. El
  repo público de ELECTRONICA **no** expone las fuentes ni la clave; ocultarlo
  es precaución general, no la barrera anti-fuga. La barrera real es la ventana
  del Worker.
- Claves desplegadas vs fuentes: **idénticas** (rojo/azul/legal comparten
  `7364424d…`, púrpura `8909ddbc…`), replicando el cálculo exacto del
  desplegador (`clave` ordenada + `json.dumps(sort_keys=True)`). Sin riesgo de
  corregir con clave vieja.
- Simulación pura de la programación con `execution/ventana_visibilidad.py`:
  `ocultar_en = 2026-12-07 10:30`, y los 4 grupos con la misma ventana se
  **fusionan en una sola** programada, sin `sustituyo_pendiente`.
- Desplegados los 4 con `flujo_desplegar_worker_cuestionarios.py --env <s3|
  s3_azul|s3_purpura|s3_legal> --fuente <rol> --nomina
  cursos/CYBERSEGURIDAD/evaluaciones/alumnos_cyberseguridad.csv
  --inicio 2026-12-07T10:40:00-04:00 --fin 2026-12-07T11:40:00-04:00`.
  Sin `--actualizar-fuente` a propósito: el `entrega_url` ya estaba escrito y no
  se tocan los archivos que el usuario va a editar. rc=0 en los 4.
- Verificación medida:
  - `/salud` de los 4: `{"ventana":{"abierta":false,"motivo":"todavía no
    empieza"},"inscritas":11}`.
  - `POST` con cédula inventada `00000000` a los 4: **HTTP 403** «fuera de la
    ventana del examen», rechazado **antes** de leer el cuerpo (no escribe en el
    repo de resultados ni consume intento).
  - `.tmp/visibilidad_ventanas.json`: `programadas.electronica` con
    `ocultar_en=2026-12-07 10:30`, `inicio=10:40`, `fin=11:40`, `intentos=0`,
    `env=s3_legal` (el último que la anotó; cosmético).
  - `mensaje_programada()` → «Ocultación automática: 2026-12-07 10:30 (hora de
    Caracas), ventana hasta las 2026-12-07 11:40».
  - Repos: `ELECTRONICA` **PUBLIC**, `cuestionarios-ciberseguridad-s03`
    **PUBLIC**; los 4 HTML de alumno en **200**.
- Creadas dos automatizaciones (America/Caracas):
  - `aut_24624ba9a001UVem5iYnLn5p41` — lunes 10:20, pre-examen (gateway,
    páginas, `/salud`, programada). No cambia visibilidad ni redespliega.
  - `aut_24624baa4001eE8bWU0sygKXW7` — lunes 10:32, confirma que `electronica`
    quedó `PRIVATE`; si sigue `PUBLIC`, alerta y pide acción (sin sudo).
- Se conserva la automatización previa de las 06:30 del lunes
  (`aut_237b98659001IK1FR95vWz9WE4`).

### Cambio del aviso de cabecera (pedido del usuario)
- Texto pedido: «El respositorio GitHub del curso Cyberseguridad estará oculto
  durante la presentación del cuestionario». Se aplicó con **dos erratas
  corregidas** (`respositorio` → `repositorio`, `Cyberseguridad` →
  `Ciberseguridad`) porque el aviso lo leen los alumnos; queda anotado por si el
  usuario las quería literales.
- Editado el campo `aviso:` del frontmatter en las **4 fuentes**
  (`ROL_{ROJO,AZUL,PURPURA,LEGAL}_CUESTIONARIO_S3.md`), regenerados los 8 HTML
  con `flujo_evaluacion_web.py` y verificado: aviso nuevo presente y el viejo
  ausente en los 8; `const CLAVE` solo en los 4 docente; `ENTREGA_URL` solo en
  los 4 alumno; 10 secciones por archivo.
- Huellas de clave recalculadas tras el cambio: **idénticas** a las desplegadas
  (`7364424d…` rojo/azul/legal, `8909ddbc…` púrpura) → **no hizo falta
  redesplegar** ningún Worker.
- Publicado con `flujo_publicar_cuestionario.py --web-dir
  cursos/CYBERSEGURIDAD/evaluaciones/web/SEMANA_03 --repo
  cero97-ctrl/cuestionarios-ciberseguridad-s03 --push` (payload = 4
  `*_alumno.html`, barrera en verde). Verificado contra el remoto: los 4 SHA-256
  **byte-idénticos** a los locales y el aviso nuevo en el HTML servido; índice
  con solo los 4 enlaces de alumno y 0 menciones de «docente».
- Trampa encontrada: `--visibilidad public` **sin** `--push` toma la rama de
  «solo cambia visibilidad» y no sube contenido (`publicado: false`, sin
  `archivos`). Para publicar hay que omitir `--visibilidad` o combinarla con
  `--push`.

### Calificación preliminar al terminar (pedido del usuario)
- El Worker ahora devuelve el agregado `{recibido, aciertos, total, nota}` en
  vez de `{recibido: true}`. Es la calificación **preliminar**: la página la
  muestra al pie tras enviar («Calificación preliminar: N/10 (X de Y
  correctas). La calificación definitiva la asignará el docente al revisar tus
  justificaciones»).
- Se devuelve **solo el agregado**, nunca la clave ni qué preguntas falló: el
  detalle por pregunta sigue solo en el JSON archivado. El único intento por
  cédula es lo que impide usar el agregado como oráculo (ver la nota una vez no
  permite reintentar).
- Cambios: `respuestaPublica()` en `src/logica.js`, `src/index.js` responde con
  ella, y `execution/md_a_html.py` pinta la nota si viene (si no, mensaje
  neutro). Pruebas: `npm test` 37/37 (nuevo `test/worker.test.mjs` con `fetch`
  simulado) y `test_md_a_html.py` 320/320.
- Regenerados los 4 `*_alumno.html` (la marca `typeof datos.nota === 'number'`
  presente, sin `const CLAVE`), redesplegados los 4 Workers y republicado el
  sitio; los 4 SHA-256 remotos coinciden byte a byte con los locales.
- Directivas actualizadas: `entregar_respuestas_worker.yaml` (contrato de la
  respuesta y 38/38) y `evaluacion_web.yaml` (qué muestra la página y que el
  agregado no se persiste en el borrador).
- **Bug de integridad corregido de paso**: `guardarEnRepo` escribía y *luego*
  devolvía 409, así que un reenvío sobrescribía el archivo original. Ahora se
  comprueba antes de escribir. Además el «único intento» se verifica por cédula
  en **todos** los grupos: la ruta incluye el grupo que declara el alumno, y sin
  eso reenviar con otro grupo devolvía otra nota preliminar (oráculo). Prueba
  nueva: segunda entrega, mismo y otro grupo → 409 y cero escrituras.

## Pendientes
- **Modificaciones de la página S03**: el aviso de cabecera ya está cambiado y
  publicado (ver arriba). Si el usuario pide más cambios: solo texto →
  regenerar HTML + republicar; preguntas/opciones/respuestas → además
  **redesplegar** los 4 Workers (cambia la clave). Publicar antes de las 10:00
  del lunes (Pages cachea 10 min).
- **Lunes 10:30**: el ocultado de `electronica` exige PC encendida y gateway
  `active`; si arranca después de las 11:40, caduca con aviso.
- **Lunes 11:40**: `/ocultar s03` + `/publicar electronica` + `/confirmar`.
- Después del examen: acta con `flujo_acta_cuestionario.py`.
- **Calificación definitiva (abierto)**: el acta actual registra la nota
  preliminar y solo el *estado* de las justificaciones, no su texto. Falta
  decidir cómo el docente las lee y dónde anota la definitiva (ver pregunta al
  usuario al cierre de la sesión).
- Pendientes docentes abiertos (no tocados): veredicto de las 2 filas
  `indeterminada` del detector S02, estudiante del grupo 4/Legal sin entrega y la
  posible reentrega de los 3 del grupo 2.
- Diagrama `docs/AGENTE_IA/visibilidad_repo_flujo.{tex,pdf}` sin la rama del
  cierre automático (postergado a después del estreno).
