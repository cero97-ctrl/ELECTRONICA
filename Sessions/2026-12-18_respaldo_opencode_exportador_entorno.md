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

## Pendientes
- Mover `/home/cero/RESPALDO_OPENCODE` a un disco externo (idealmente cifrado) y,
  tras verificarlo allí, borrarlo de `~/` — lo hará el operador cuando consiga
  el disco.
- Verificar en la PC nueva que `GOOGLE_API_KEY` del `.env` es la única credencial
  de Google (la entrada `google` heredada ya se eliminó de `auth.json` y del
  respaldo regenerado).
- Restaurar credenciales/config en destino según `README_RESTAURACION.md` del
  propio respaldo (incluye renovar `gh auth login --insecure-storage` si aparece
  401 en arranque en frío).
- El resto de pendientes del plan (usuario/ruta destino, `chroma_db`, historial
  `opencode`, `~/.platformio`, política Colab según hardware real) no se tocaron.
