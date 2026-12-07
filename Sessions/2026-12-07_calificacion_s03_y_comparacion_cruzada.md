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


## Segunda ronda (misma sesión): dry-run, columnas Pegas/Dur. y diagnóstico del reloj

- **Bug del dry-run corregido.** `_verificar_libro` ahora recibe `dry_run` y no exige el
  libro que el dry-run no escribe; la legibilidad sí se conserva (un libro corrupto se
  avisa igual) y la comparación contra el libro anterior se omite, porque en dry-run ese
  libro legítimamente aún no tiene la nota nueva. Verificado en vivo con el lote azul:
  `status ok`, `code 0` (antes: `code 1`, «el libro de notas no existe»).
- Nuevo `execution/test_flujo_registrar_nota_definitiva.py`: 13 aserciones sin red
  (libro ausente, libro previo, valor divergente, libro corrupto, contrato).
- **Columnas `Pegas` y `Dur.` en la tabla impresa.** Vivían solo en el CSV, así que el
  docente leía el PDF sin el contexto con el que había juzgado las justificaciones. Se
  añadieron a `latex_acta` (10 columnas: la `p{4.2cm}` de Nombre pasó a `3.4cm`) y se
  propagan en `acta_semana.leer_acta`, de modo que el acta por rol y la consolidada
  imprimen lo mismo. El pie aclara que no son sanción ni prueba de copia.
- Tests: `test_descargar_resultados.py` 152/152 (nuevas aserciones de cabecera, valor,
  formato `XmYYs` y `--` sin dato), `test_acta_semana.py` 81/81 (10 columnas y
  propagación desde el CSV).
- Artefactos regenerados y verificados: 4 actas por rol + `acta_semana_03.pdf`, 1 página,
  0 errores, 0 overfull, 0 solapes; las columnas se ven alineadas en el render.
- `AGENTS.md`: entrada del test nuevo y conteos/columnas de los dos tests tocados.

### Corrección del reloj + guardián del cierre automático (tercera ronda)

- **Corrección del sistema ejecutada** (el usuario autorizó «ejecútalos tú»;
  contraseña vía `sudo -A` + zenity askpass, X11 disponible):
  `timedatectl set-local-rtc 0` y `systemctl enable --now
  systemd-time-wait-sync.service`. `hwclock` NO existe en este sistema (Linux
  Mint sin el paquete `util-linux` completo en PATH de sudo): no hizo falta,
  `set-local-rtc 0` reescribió el RTC en UTC en el acto. Verificado:
  `RTC time == Universal time` (20:10:39), `RTC in local TZ: no`, servicio
  `enabled + active`. El reloj del sistema ya coincidía con la red (±2 s,
  medido contra `Date:` de google.com y cloudflare.com), así que la escritura
  fue segura.
- **Guardián del reloj (decisión del usuario: sí, con aviso por Telegram).**
  Tres capas:
  - Capa 3 nueva: `execution/reloj_sistema.py` — sonda determinista de
    `timedatectl show -p NTPSynchronized --value` con TRES estados
    (sincronizado / no sincronizado / no se pudo preguntar); una salida
    inesperada o un subproceso roto nunca cuentan como «fiable». CLI con
    códigos 0/1/2.
  - Capa 3 extendida: `execution/ventana_visibilidad.py` — puras
    `aplazar_cierre` y `aplazar_caducada` + mensajes + `TOLERANCIA_RELOJ`
    (15 min). `ocultar_si_toca` recibe `reloj_fiable` inyectable; sin sonda,
    comportamiento histórico (tests viejos intactos). Con reloj no confirmado:
    el cierre debido se APLAZA (ancla `aplazado_desde` persistida, aviso único
    por aplazamiento — el bucle pasa cada ~30 s), tras 15 min se ejecuta igual
    («de todos modos», porque fallar abierto es lo caro), y una programada que
    sólo PARECE caducada no se borra (un reloj adelantado falsifica
    `fin <= ahora`). Un salto atrás de NTP reancla el plazo.
  - Capa 2: `flujo_telegram.py::ocultar_programadas` cablea
    `reloj_sistema.reloj_fiable` (param `reloj` para tests) y loguea
    aplazadas + estado del reloj.
  - Capa 1: `directives/visibilidad_repo_telegram.yaml` v1.3.0 — historia +
    subsección `guardian_reloj` en `cierre_automatico`.
- Tests: nuevo `execution/test_reloj_sistema.py` (47/47, ejecutor inyectado);
  `test_ventana_visibilidad.py` crece 50→64 pruebas / 230→299 aserciones
  (aplazamientos, borde de tolerancia, reancla, caducada conservada, sonda que
  lanza, bool pelado, sin-sonda-histórico). Regresión verde:
  `test_telegram_publicar.py` 72/72, `test_flujo_visibilidad_repo.py` 32.
- Humo del cableado real (estado temporal, efectos inyectados): ciclo con reloj
  dudoso → `aplazadas=1`, 0 llamadas a la API, aviso «No oculté todavía»;
  ciclo con reloj fiable → `ocultados=1` + confirmación.
- `AGENTS.md`: bullet del interruptor con el guardián v1.3.0 y entradas de los
  dos tests en Commands.
- **Desplegado y verificado:** `telegram_gateway.service` reiniciado a las
  16:34:40 (PID 16219, `NRestarts=0`, journal limpio: «Escuchando mensajes
  (Long Polling timeout: 30s)»). El commit del guardián (8c4f753, 16:32:10) es
  anterior al arranque, así que el proceso vivo ya carga
  `reloj_sistema.reloj_fiable`. Evidencia extra del fallo en el propio journal:
  el proceso anterior (PID 851) registró sus entradas de arranque con hora
  `21:55` (el reloj falso del boot, +5h53m) y sólo tras la corrección de NTP
  volvió a fechar bien (`16:06`) — el salto de reloj quedó filmado.
  Nota: las líneas de error de `getUpdates` incluyen el token del bot en la URL
  (formato del error de Telegram); el journal es local y no viaja al repo.

## Cuarta ronda: «copy+paste» permanente (tres capas)

- Petición del usuario: que el acta semanal impresa diga `copy+paste` en vez de
  `Pegas` (los estudiantes lo entienden mejor); primero fue un edit puntual del
  `.tex` de S03 + PDF, y después pidió hacerlo permanente «con las tres capas».
- **Capa 3:** constante única `ETIQUETA_PEGAS = "copy+paste"` en
  `execution/descargar_resultados.py` (el campo interno, CSV/JSON/Worker, sigue
  siendo `pegas`: sólo cambia la etiqueta impresa). La leen `latex_acta` (actas
  por rol), `acta_semana` (semanal, reusa `latex_acta`) y
  `comparar_justificaciones.latex_informe`: tres documentos, un vocabulario,
  divergencia imposible. Ancho de `Nombre` `p{3.4cm}` → `p{2.9cm}` (el nombre
  nuevo es más ancho; sin eso, Overfull de 13.9 pt).
- **Capa 2:** `flujo_acta_cuestionario.py` no cambia (la etiqueta no vive en el
  orquestador); su verificación y `test_flujo_acta_cuestionario.py` (17/17)
  siguen verdes.
- **Capa 1:** `directives/acta_cuestionario.yaml` (clave nueva
  `nombre_impreso_de_pegas` + expected output corregido a 10 columnas, que
  decía 7) y `directives/comparar_justificaciones_cruzadas.yaml` (3 menciones).
- Tests: `test_descargar_resultados.py` 152→154, `test_acta_semana.py` 81→82,
  `test_comparar_justificaciones.py` 74→75 (aserciones de que la etiqueta sale
  de la constante y de que el nombre interno ya no se imprime).
- **Prueba de determinismo:** regenerar el acta semanal OFFLINE
  (`--consolidar` desde los CSV existentes) produce un `.tex` **idéntico byte a
  byte** al editado a mano minutos antes; PDF 1 página, 0 errores, 0 overfull.
- `AGENTS.md`: vocabulario y conteos de los tres tests.

### Hallazgo: credenciales GitHub caídas (bloqueante, fuera del repo)

- `GITHUB_TOKEN` del `.env` → **401 Bad credentials**; `gh` (hosts.yml) →
  **401** también. Esta mañana ambos funcionaban (las actas se descargaron con
  entregas de las 15:39Z). El flujo reporta 404 porque GitHub oculta repos
  privados a un cliente sin auth válida.
- Consecuencias: no se pueden regenerar las 4 actas por rol ni la comparación
  cruzada de S03 (quedan con la etiqueta vieja `Pegas`, coherente con lo que se
  entregó en su momento); y —más importante— el interruptor de visibilidad por
  Telegram y cualquier descarga futura de entregas fallarán hasta rotar el
  token / rehacer `gh auth login --insecure-storage`.
- No se inventó una ruta offline para regenerar sin credenciales: el
  descargador no la tiene y añadirla era otra funcionalidad, no este cambio.

## Pendientes
- **Rotar credenciales GitHub** (usuario): `GITHUB_TOKEN` en `.env` y
  `gh auth login --hostname github.com --git-protocol ssh --with-token
  --insecure-storage`. Verificar después con un `/estado electronica` o un
  curl a la API. Hasta entonces: sin descargas de entregas ni interruptor de
  visibilidad operativo.
- Con credenciales sanas: regenerar las 4 actas por rol y
  `comparacion_cruzada` de S03 para que toda la carpeta hable `copy+paste`
  (comandos en la bitácora: `flujo_acta_cuestionario.py --fuente … --lista …
  --repo cero97-ctrl/cuestionarios-ciberseguridad-s03 --rama master` y
  `flujo_comparar_justificaciones.py --fuente ×4 --repo …`). Ojo: la rama del
  repo privado hay que confirmarla cuando la auth funcione (el 404 de hoy era
  por credenciales, no por rama).
- No usar `update_repo.sh` mientras existan los dos untracked intencionales de Lab I
  (`cursos/LABORATORIO_I_FISICA/practicas/web/`, `publicar_lab1_practicas_web.sh`):
  commit selectivo.
- S03 sigue privado (`cuestionarios-ciberseguridad-s03`, `has_pages:false`); ELECTRONICA
  público. No hay acción pendiente.
