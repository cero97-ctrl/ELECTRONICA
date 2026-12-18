# 2026-12-18 — respaldo opencode exportador entorno

## Tema
Respaldo de credenciales y configuración del entorno (OpenCode, GitHub CLI, SSH,
skills y `.env`) en `/home/cero/RESPALDO_OPENCODE`, e implementación de la opción
C del plan de migración como flujo de 3 capas con test y diagrama ISO 5807.

## Contexto
- El plan `docs/AGENTE_IA/plan_migracion_electronica.tex` especificaba la opción
  C para ejecutarse justo antes de mudar a una PC nueva; el pendiente de
  `AGENTS.md` (respaldo/exportación) seguía abierto.
- Inventario del entorno crítico en disco (2026-12-18): `~/.local/share/opencode/auth.json`
  (522 B, 0600), `~/.config/opencode/` (8 entradas, sin `node_modules` relevante
  para el runtime v2), `~/.config/gh/hosts.yml` (212 B, 0600), `~/.ssh/` con
  `id_ed25519`, `~/.claude/skills/` (11 skills), `.env` del repo (2275 B, 0600);
  `~/.agents/skills` no existe.
- `auth.json` conserva una entrada `google` con clave presente, aunque la
  bitácora del 2026-12-07 decía que se había revocado/eliminado; no confundir con
  `GOOGLE_API_KEY` del `.env`. Verificar en destino.
- `service.json` contiene un password de 43 caracteres en modo 0600.
- El repo es público por defecto (salvo ventanas de examen) y MEGA sincroniza
  `~/MEGA`: guardar credenciales en claro ahí las expone. Se alertó al usuario y
  se pidió otra ruta.

## Decisiones (usuario)
1. Ubicación del respaldo: `/home/cero/RESPALDO_OPENCODE`, fuera de `ELECTRONICA`,
   fuera de `~/MEGA` y fuera de las fuentes críticas.
2. **Riesgo aceptado explícitamente (2026-12-18):** el respaldo va **sin cifrado**
   (“No aplique cifrado. ya estas en modo Build.”). Queda registrado que el
   paquete contiene secretos en claro, con carpeta 0700 y archivos 0600, y que el
   operador lo moverá a un disco externo cuando lo consiga.
3. No rotar claves ni reescribir historia del repo por secretos históricos
   (decisión previa del 2026-12-02, ratificada).
4. No usar `update_repo.sh` mientras existan untracked intencionales; commitear
   solo los archivos de esta sesión y no hacer push salvo petición expresa.
5. La directiva `directives/exportar_entorno.yaml` es la fuente de verdad del
   flujo: por la decisión de no cifrar y de respaldar solo credenciales y
   configuración crítica, no se implementaron `--cifrar` ni los datos ignorados
   (bancos privados, resultados, datasets) que el plan listaba como “previstos”.
6. Sin flujo de 3 capas ni diagrama para el plan de migración en sí (documento
   único), pero **sí** para el exportador por ser un flujo repetible.
7. **Datos ignorados/privados (2026-12-18, tras consulta):** el operador
   confirmó que hay información en `.gitignore` necesaria para continuar los
   cursos en la universidad y eligió la opción 1: respaldo **aparte y cifrado**
   de solo los datos académicos no versionados de `cursos/` (bancos de
   preguntas, resultados, actas, notas definitivas, justificaciones, nóminas y
   CSV de alumnos). Mientras no tenga disco externo, el destino es
   `/home/cero/RESPALDO_PRIVADO_ELECTRONICA`, fuera del repo y de `~/MEGA`.
8. **Cifrado elegido:** GPG simétrico AES-256 con passphrase leída de un
   archivo `0600` fuera del repo, de `~/MEGA` y del destino
   (`~/.respaldo_privado.pass`, generada aleatoriamente y nunca mostrada por
   pantalla). Se descartó el par de claves GPG dedicado.

## Actividades
- Creada la capa 3 `execution/exportar_entorno.py`:
  - `validar_destino`: resuelve symlinks y rechaza destino dentro del repo,
    dentro de `~/MEGA`, dentro de las fuentes críticas, el home o `/`.
  - `recolectar`: lee en memoria `~/.config/opencode` (excluye `node_modules`,
    `.git`, `.venv`, `.tmp`, `chroma_db`, `__pycache__` y omite symlinks con
    aviso), `auth.json`, `hosts.yml`, `~/.ssh`, `~/.claude/skills`,
    `~/.agents/skills` (opcional) y `.env`; archivo faltante o symlink
    obligatorio → código 3.
  - `construir_paquete`: tar.gz determinista (GNU_FORMAT, orden alfabético,
    `mtime=0`, `uid/gid=0`, archivos 0600, directorios 0700, gzip sin fecha ni
    nombre).
  - Escribe atómicamente `opencode_credenciales.tar.gz`, `MANIFEST.json`,
    `SHA256SUMS` y `README_RESTAURACION.md` en carpeta 0700 / archivos 0600;
    autoverifica; `--dry-run` lista sin escribir; `--check` valida paquete,
    manifiesto, sumas y cada miembro del tar (código 3 ante faltante o alterado).
- Creada la capa 2 `flujo_exportar_entorno.py`: valida banderas
  (`--forzar` incompatible con `--dry-run`/`--check`), invoca la capa 3 por
  subproceso con `--json`, verifica de forma independiente existencia, modos
  0700/0600, coherencia del manifiesto y un `--check` posterior; emite alerta
  audible salvo `--no-alert`.
- Creada la capa 1 `directives/exportar_entorno.yaml` (SOP completo con contrato,
  exclusiones, determinismo, permisos, verificacion y edge cases).
- Creado `execution/test_exportar_entorno.py`: **76 aserciones, 0 fallos**, sin
  red y sin secretos reales (fixture en temporal del sistema con secreto falso).
  Cubre validación de destino (incluido symlink a `~/MEGA`), exclusiones de
  `node_modules`/`.git`, fuentes faltantes, determinismo del tar, permisos, no
  fuga del secreto en stdout/manifiesto, `--check` ante paquete/manifiesto/sumas
  alterados o ilegibles, rechazo sin `--forzar`, preservación de archivos ajenos
  y recorrido completo del orquestador.
- Ejecución real en la máquina origen:
  - `--dry-run`: 819 archivos, 3 716 553 bytes; único aviso `~/.agents/skills`
    no existe; ningún contenido impreso.
  - Exportación real: **819 archivos, 3 716 553 bytes**;
    `opencode_credenciales.tar.gz` SHA-256 `4e44f7b21e69096cb5531976bd506090dd91b01e5567eefe15c6a9b9ac623d8d`;
    carpeta `/home/cero/RESPALDO_OPENCODE` en 0700; los cuatro artefactos en 0600.
  - `sha256sum -c SHA256SUMS`: paquete y manifiesto “La suma coincide”.
  - `flujo_exportar_entorno.py --check`: `respaldo verificado`.
  - Restauración de prueba en directorio temporal fuera del repo: 819 archivos
    verificados con 0 fallos, permisos de archivos restaurados 0600; temporal
    eliminado después (no queda copia sin cifrar adicional).
- Generado el descriptor `.tmp/descriptor_exportar_entorno.json` y el diagrama
  ISO 5807 con `execution/generar_diagrama_flujo.py` en
  `docs/AGENTE_IA/exportar_entorno_flujo.{tex,pdf}`: 5 páginas, 0 líneas `!`,
  0 `Overfull`, 0 solapes (`verificar_pdf.py` → `status: ok`).
- **Limpieza de credencial heredada (mismo día, tras revisar la bitácora del
  2026-12-07):** la entrada `google` de `~/.local/share/opencode/auth.json`
  (clave almacenada de 39 caracteres) era la que causaba `HTTP 400 /
  API_KEY_INVALID` y tenía precedencia sobre `GOOGLE_API_KEY` del entorno; se
  eliminó de `auth.json` conservando `opencode`, `groq`, `openrouter` y
  `deepseek`, modo 0600 y JSON válido. `opencode auth list --format json`
  muestra `google` únicamente como `GOOGLE_API_KEY` (environment).
  - Respaldo regenerado con `flujo_exportar_entorno.py --destino
    /home/cero/RESPALDO_OPENCODE --forzar`: 819 archivos, 3 716 463 bytes;
    `opencode_credenciales.tar.gz` SHA-256
    `562f2cf3433675fb2e368c90a0d9caa54012b4d0e071945af3cb09ec1b641bb5`;
    `sha256sum -c` y `--check` en verde; el `auth.json` dentro del tar ya no
    lleva la entrada `google`.
- **Respaldo cifrado de datos privados de cursos (mismo día):**
  - Inventario: bajo `cursos/` hay 341 archivos ignorados y 12 no rastreados
    (353 archivos, 55 399 050 bytes) —bancos de preguntas, resultados,
    actas, notas definitivas, justificaciones, nóminas, PDFs y material web—;
    el resto de ignorados del repo es regenerable o dependencias
    (`Proyectos/`, `.venv/`, `.tmp/`, `chroma_db/`, `__pycache__/`).
  - Creada la capa 3 `execution/respaldar_datos_privados.py`: interroga a git
    por los no versionados bajo `cursos/`, omite symlinks con aviso, construye
    el tar.gz determinista con `MANIFEST.json` interno (reutilizando
    `construir_paquete` de `exportar_entorno.py`), cifra con GPG simétrico
    AES-256 (`--s2k-mode 3`, SHA-512, `--s2k-count 65011712`,
    `--pinentry-mode loopback --passphrase-file`), escribe atómicamente
    `datos_privados_electronica.tar.gz.gpg`, `SHA256SUMS` y
    `README_RESTAURACION.md` en carpeta 0700 / archivos 0600, y verifica
    descifrando en memoria contra el manifiesto. `--dry-run` solo resume
    totales por curso (no lista rutas ni nombres); `--check` devuelve 3 ante
    faltante, alteración o passphrase incorrecta.
  - Creada la capa 2 `flujo_respaldar_datos_privados.py`: valida banderas
    (`--forzar` incompatible con `--dry-run`/`--check`), invoca la capa 3 por
    subproceso con `--json`, comprueba de forma independiente modos
    0700/0600, `SHA256SUMS` contra el paquete cifrado real y una segunda
    pasada de `--check`; alerta audible salvo `--no-alert`.
  - Creada la capa 1 `directives/respaldar_datos_privados.yaml` con contrato,
    alcance, cifrado, determinismo del tar plano, permisos, verificación,
    restauración y edge cases; validada con PyYAML.
  - Creado `execution/test_respaldar_datos_privados.py`: **66 aserciones, 0
    fallos**, sin red y con datos ficticios en temporal: recolección
    ignorados+untracked sin rastreados ni symlinks, rechazo de destinos
    prohibidos y passphrase insegura, tar determinista y manifiesto, cifrado
    y descifrado GPG (sal/IV aleatorios, passphrase incorrecta y alteración
    fallan), dry-run sin fuga de rutas, exportación/permisos/check,
    `--forzar` sin tocar archivos ajenos, y recorrido completo de la capa 2.
  - Generada la passphrase aleatoria en `/home/cero/.respaldo_privado.pass`
    (modo 0600, 65 bytes; no se mostró) y ejecutada la exportación real:
    - `--dry-run`: **353 archivos, 55 399 050 bytes**, agrupados por curso.
    - Exportación real: **353 archivos, 55 399 050 bytes** en
      `/home/cero/RESPALDO_PRIVADO_ELECTRONICA` (carpeta 0700, tres artefactos
      0600); paquete cifrado
      `datos_privados_electronica.tar.gz.gpg` SHA-256
      `c4b6cfc44bdcd79a69f5d6072c6bec2cf0335cec89b4e12aed812af5009cd7f5`
      (52 315 199 bytes; el texto plano no aparece en el cifrado).
    - `sha256sum -c SHA256SUMS`: “La suma coincide”.
    - `flujo_respaldar_datos_privados.py --check --json`: `status ok`,
      `verificado: true` (353 archivos, 55 399 050 bytes descifrados en memoria
      y validados contra el manifiesto).
  - Generado el descriptor `.tmp/descriptor_respaldar_datos_privados.json` y
    el diagrama ISO 5807 en
    `docs/AGENTE_IA/respaldar_datos_privados_flujo.{tex,pdf}`: 5 páginas,
    0 líneas `!`, 0 `Overfull`, 0 solapes (`verificar_pdf.py` → `status: ok`).

- **Manifiestos de entornos Anaconda (mismo día):** ante la consulta del
  operador se inventariaron los entornos (`elect_env` 5,6 GB/192 pip, `IA`
  2,3 GB/78, `agro_env` 817 MB/123, `bio_env` 451 MB/45; caché `pkgs` 6,9 GB)
  y se confirmó que el plan mencionaba `elect_env.yml`/`venv_requirements.txt`
  pero no existían. Se generaron en `docs/AGENTE_IA/entorno_conda/` los
  manifiestos `conda env export --no-builds` (sin línea `prefix`) y
  `pip freeze` de los cuatro entornos, más un `README.md` de restauración;
  se copiaron a `/home/cero/RESPALDO_OPENCODE/entorno_conda/` (carpeta 0700,
  archivos 0600) con `SHA256SUMS` propio verificado. No se respaldaron los
  binarios de Anaconda ni la caché `pkgs`; base se reinstala desde el
  instalador.

- **Paquete offline del driver WiFi AIC8800D80 (mismo día):** el operador
  avisó que la mini PC nueva es de segunda mano (ex-servidor, sin tarjeta WiFi
  interna) y que lo primero será activar el pendrive WiFi AIC8800D80. Se
  preparó `/home/cero/RESPALDO_OPENCODE/wifi_aic8800d80/` (0700/0600) con el
  fuente `radxa-pkg/aic8800` en `d0b8883` (`aic8800_d0b8883_fuente.tar.gz`,
  54 MB, sin `.git`), el parche, el script, la guía y un `README_OFFLINE.md`
  con `SHA256SUMS` verificado. Se adaptó `docs/HARDWARE/install_aic8800d80_8d80.sh`
  para aceptar fuente preextraída sin `.git` y aplicar con `patch -p1` (sin
  exigir git), y se documentó en §10.1 de la guía; `bash -n`, extracción del
  tar y `patch -p1 --dry-run` verificados. Aviso registrado: los 5 commits
  locales (incluido `docs/HARDWARE`) aún no están en `origin/master`, así que
  un clon de GitHub en la PC nueva no los verá hasta hacer push; el paquete
  offline cubre el driver, pero `make`/`gcc`/cabeceras del kernel deben estar
  en la mini PC (si faltan, USB tethering/Ethernet un momento).

## Pendientes
- Mover `/home/cero/RESPALDO_OPENCODE` (credenciales, sin cifrar) a un disco
  externo cifrado y, tras verificarlo allí, borrarlo de `~/`.
- Mover `/home/cero/RESPALDO_PRIVADO_ELECTRONICA` (datos académicos cifrados)
  al disco externo y, tras verificar `--check` allí, borrarlo de `~/`.
- Conservar `/home/cero/.respaldo_privado.pass` en un lugar seguro **separado**
  del respaldo cifrado; sin ella el respaldo de datos privados es
  irrecuperable. No subirla a git, MEGA ni a ningún chat.
- Push pendiente de los commits locales cuando el operador lo pida; el clon
  desde GitHub no incluye estos cambios hasta entonces.
- Verificar en la PC nueva que `GOOGLE_API_KEY` del `.env` es la única credencial
  de Google (la entrada `google` heredada ya se eliminó de `auth.json` y del
  respaldo regenerado).
- Restaurar credenciales/config en destino según `README_RESTAURACION.md` del
  propio respaldo (incluye renovar `gh auth login --insecure-storage` si aparece
  401 en arranque en frío).
- El resto de pendientes del plan (usuario/ruta destino, `chroma_db`, historial
  `opencode`, `~/.platformio`, política Colab según hardware real) no se tocaron.
