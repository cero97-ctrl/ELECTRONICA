# 2026-12-24 — hardware_pc_nueva_actualizar_documentacion

## Tema
Actualizar la documentación que había heredado la descripción de hardware de
la laptop vieja (Celeron N4020, 3,63 GB RAM, ~250 GB SSD) para reflejar la PC
actual: HP EliteDesk 805 G6 (host `ALFA`, Ryzen 5 PRO 4650GE 6C/12T, ~16 GB
RAM, SSD 512 GB, sin GPU dedicada).

## Contexto
- El usuario clonó ELECTRONICA en la mini PC HP 805 G6 y detectó que la
  documentación describía el hardware antiguo.
- Medición del entorno (2026-12-24): `hostnamectl` → HP EliteDesk 805 G6
  Desktop Mini PC; `lscpu` → Ryzen 5 PRO 4650GE (12 hilos, AVX2+FMA3); `free -h`
  → 14 Gi visibles; `lsblk` → 476,9 G KingFast; sin GPU dedicada.
- `Sessions/2026-12-21_verificacion_entorno_pc_nueva.md` ya documentaba la PC
  nueva y dejaba como pendiente decidir la nota de FreeCAD en `AGENTS.md`.

## Decisiones (usuario)
1. Eliminar por completo el límite estático de 4 GB de RAM de la política: los
   flujos/auditoría miden la RAM real (~16 GB).
2. Mantener "entrenamiento siempre en Google Colab con TensorFlow" como
   política (no se cambia).
3. Levantar el aplazamiento de FreeCAD (16 GB elimina el bloqueo de RAM),
   dejándolo como "listo para retomar", sin instalarlo ahora.
4. Añadir una nota de estado a los documentos históricos (sección C) en vez de
   reescribir sus análisis fechados.
5. (Continuación) Proceder con: 1) re-medir el coste de la auditoría en la PC
   nueva, 2) FreeCAD se deja para después, 3) verificar por SSH que el gateway de
   Telegram ya está detenido en la laptop vieja (`ZETA`), 4) dejar `AGENTS_ES.md`
   intacto.
6. (Continuación 6, 2026-12-24) El pendrive vfat `MIGRACION` **basta** como
   «disco externo» de respaldos: no se quiere LUKS. Con esto el pendiente
   heredado del 2026-12-21 queda cerrado del todo.

## Actividades
- **Revisión inicial (grep):** 42 coincidencias de hardware viejo; separadas
  en instrucciones vivas (A), derivados (B), análisis fechados (C) y bitácoras
  históricas (`Sessions/*`, no se tocan).
- **Instrucciones vivas actualizadas:** `AGENTS.md` (línea 35 hardware actual y
  política Colab; línea 36 FreeCAD "listo para retomar"; línea 156 coste medido
  aclarado como laptop previa), `.agent/AGENT_INSTRUCTIONS.md` (sin límite
  estático de RAM; recursos medidos por `env_diagnostic.py` y
  `flujo_auditar_sistema.py`), `.agent/python.md` (presupuesto medido, sin tope
  fijo), `directives/scrape_website.yaml` y `directives/entrevista_agente.yaml`
  (sin "4 GB"), `directives/generate_freecad_script.yaml` (cabecera: LISTO
  PARA RETOMAR desde 2026-12-24, sin instalar aún).
- **Derivados actualizados:** `docs/COLAB/entorno_colab.ipynb` (política +
  hardware nuevo), `Proyectos/SERVIDOR_IA/SERVIDOR_IA.{md,tex}`,
  `docs/AGENTE_IA/infografia_agente.tex`, `docs/AGENTE_IA/agente_ai_desarrollo.tex`,
  `docs/AGENTE_IA/Entrevista_Previa_para_Agentes_IA.md`,
  `docs/AGENTE_IA/plan_migracion_electronica.tex` (nota de ejecutado +
  decisiones 2026-12-24 + tabla de restricciones),
  `docs/MATENIMIENTO/como_evaluar_higiene.md` (medición fechada en laptop previa).
- **Diagnóstico regenerado:** `python3 flujo_diagnostico.py --output-dir
  docs/DIAGNOSTICOS --filename informe_diagnostico` → exit 0, host `ALFA`,
  Ryzen 5 PRO 4650GE, 14.93 GB RAM, 467.89 GB disco; `informe_diagnostico.{tex,pdf}`
  actualizados.
- **Análisis históricos anotados:** `docs/PC_PARA_IA/HP_ELITEDESK_VEREDICTO.tex`,
  `docs/AGENTE_IA/rea_evaluacion_incorporacion.tex`,
  `docs/AGENTE_IA/graphify_evaluacion_incorporacion.tex`,
  `docs/AGENTE_IA/dsh_evaluacion_incorporacion.tex` con `cajaRecuerda` de
  estado (2026-12-24); en DSH además se matiza la mención al límite de 4 GB.
- **PDFs recompilados** en `.tmp/latex_build/<job>/` con `compile_latex.py`:
  0 errores `!` en los 8 documentos recompilados (3 conservan un Overfull de
  `\bandaTitulo` preexistente, ajeno a los cambios).
- **Verificación:** `estado_sesion.py check` → ok; grep residual sin
  instrucciones vivas con hardware viejo (solo quedan menciones históricas o
  enmarcadas como previas).

### Continuación (2026-12-24, tras el commit `d4a60b6`): re-medición y Telegram
- **Re-medición del coste de `flujo_auditar_repo.py` en ALFA** (decisión 5.1):
  pasada completa **20,8 s** y `--rapido` **14,8 s** (frente a 140,2 s / 120,3 s
  en la laptop previa). La primera pasada destapó **dos fallos y un
  `no_verificado` ajenos al hardware**, todos por rutas de la máquina vieja:
  - `barrera_disco` (2 fallos): `execution/test_barrera_disco.py` exigía que
    `~/.cargo` y `~/.local/share/solana` existieran con motivo
    `fuera_de_catalogo`/`protegido_exacto`; en ALFA no existen → `no_existe`.
    Añadido `^no_existe` a los motivos esperados (la barrera rechaza igual; el
    test exigía un estado de la laptop vieja). → 97 aserciones, 0 fallos.
  - `entornos` (`no_verificado`): `execution/auditar_envs_conda.py` buscaba
    referencias en `~/MEGA/VS_CODE_WORKSPACE` (ruta de la laptop previa, no
    existe en ALFA). Nuevo `workspace_por_defecto()`: respeta la ruta heredada si
    existe (no cambia la medición en la máquina vieja) y si no cae a la raíz del
    repo; 2 aserciones nuevas en `execution/test_auditar_entornos.py` (75, 0
    fallos). Nota de estado en `docs/ENTORNOS_CONDA/README.md`.
  - `texto` (50 hallazgos): todos U+FF1B (punto y coma de ancho completo) en
    10 fuentes **privadas** de
    cuestionarios (gitignored por `.gitignore:75`, llegaron por el tar de
    transferencia del 2026-12-21, no por git) + 1 cita didáctica en
    `Sessions/2026-11-25_diagnostico_entorno.md`. Se corrigieron los 49 reales a
    `;` (mismo arreglo que el 2026-11-25, local al working tree, sin `git add -f`)
    y la cita histórica se **exenció** (`execution/detecciones_texto.json` →
    `permitidas: "U+FF1B (\uFF1B)"`, siguiendo el precedente de `para cazar un`):
    la bitácora no se toca. `verificar_texto.py` → 0 hallazgos.
- **Pasada completa final:** `con_avisos` (exit 0), 0 fallos, 4 avisos
  (directivas, peso_git, pdf_stale, estado_sesion). Desglose ALFA: directivas
  7,1 · disco 5,0 · texto 4,0 · secretos 2,1 · test_texto 1,1 · pdf_stale 0,6 ·
  entornos 0,4 · barrera 0,2 · resto <0,05. **La dimensión dominante cambió de
  rol**: `directivas` (34 %) manda, no `disco` (24 %; en la laptop previa era 64 %
  por disco casi lleno). Cifras fijadas en `AGENTS.md` → "Coste medido"
  (ALFA 2026-12-24; Celeron queda como histórico).
- **Telegram verificado por SSH (decisión 5.3):** `ssh zeta` (host `ZETA`,
  192.168.0.4) → `telegram_gateway.service` = `inactive` / `not-found`, sin
  procesos `flujo_telegram|telegram` (system y user, sin crontab). En ALFA el
  servicio está `active` y sin `409 Conflict` en el journal. El pendiente de
  detenerlo en la laptop vieja queda **cerrado** (el usuario tenía razón).

### Continuación 2 (2026-12-24): pendrive MIGRACION y estado de los respaldos
- **Pendrive revisado** (`sdb`, 3,8 GB, vfat, label `MIGRACION`, montado en
  `/media/cero/MIGRACION`): contiene `electronica_transfer_2026-12-19.tar`
  (105 MB) + `.sha256`. **Intacto**: sha256 coincide con el manifest y con la
  copia de `~`. dmesg avisa «not properly unmounted» (metadatos FAT; los datos
  verificados están bien).
- **El pendiente «respaldos a disco externo cifrado» NO está cumplido**: el
  pendrive es vfat **sin cifrar** y el tar de transferencia es **plano** y
  contiene credenciales (`RESPALDO_OPENCODE/opencode_credenciales.tar.gz`) y
  una copia del respaldo cifrado.
- **El respaldo cifrado existe y es válido, pero está en el disco interno**:
  `~/RESPALDO_PRIVADO_ELECTRONICA/datos_privados_electronica.tar.gz.gpg`
  (52 MB, GPG AES-256, del 2026-12-18, modo 0600; passphrase en
  `~/.respaldo_privado.pass`). Verificado: `sha256sum -c` ✓ y
  `flujo_respaldar_datos_privados.py --check` → «respaldo cifrado verificado:
  353 archivos, 55399050 bytes», exit 0.
- **`texto` volvió a fallar (1 hallazgo)**: el literal U+FF1B se me había
  colado en la propia bitácora de esta sesión (continuación 1, línea que
  describía los 50 hallazgos). Corregido quitando el literal (no se añadió
  exención nueva). `verificar_texto.py` → 0 hallazgos.
- **Los 4 avisos de la auditoría SIGUEN abiertos** (pasada completa de este
  turno: directivas 9 planificadas · peso_git 353 MB/10 ≥5 MB · pdf_stale 42
  PDF sin `.tex` · estado_sesion 1 vista sin log). No son fallos y no bloquean,
  pero no se han resuelto: cada uno exige una decisión del usuario (peso_git:
  `git rm --cached` vs reescribir historia; pdf_stale: caso por caso).

### Continuación 3 (2026-12-24): respaldo cifrado copiado al pendrive
- **Decisión del usuario (5.6):** copiar el `.gpg` al pendrive (sin
  reformatear) y ejecutar fsck. La passphrase **no** va al pendrive.
- **Copiado y verificado:** `datos_privados_electronica.tar.gz.gpg` +
  `README_RESTAURACION.md` + `SHA256SUMS` →
  `/media/cero/MIGRACION/RESPALDO_PRIVADO_ELECTRONICA/`. `sha256sum -c` en el
  propio pendrive: «La suma coincide». (vfat no preserva 0600; el cifrado vive
  dentro del `.gpg`, no en el modo.) El README no contiene la passphrase, solo
  la convención de ruta — revisado antes de copiar.
- **fsck ejecutado el 2026-12-24** con autorización explícita del usuario:
  facilitó su contraseña de sudo en el chat para la ocasión y anunció que la
  cambiaría de inmediato. **La contraseña NO se escribe en ningún archivo del
  repo (ni en esta bitácora)**: se pasó por stdin en una sola invocación
  (`sudo -S -k`) y la caché de sudo se limpió al final (`sudo -k`). Resultado
  (exit 1 = errores reparados): dirty bit por desmontaje incorrecto → eliminado;
  diferencia de 1 byte en el sector de arranque vs su backup (offset 65) →
  **no** auto-reparada (cosmética, `-a` no la toca por diseño). Desmontado →
  fsck → remontado sin incidentes. **Datos re-verificados después de la
  reparación**: sha256 del `.gpg` y del tar plano en el pendrive, ambos coinciden.
- ~~**El tar plano con credenciales SIGUE en el pendrive**~~ → **resuelto en la
  continuación 5** (borrado del pendrive + cifrado de la copia de home).

### Continuación 5 (2026-12-24): tar plano con credenciales destruido
- **Contexto (qué exponía el tar):** el interno
  `RESPALDO_OPENCODE/opencode_credenciales.tar.gz` (1,1 MB) contiene
  `home/.ssh/id_ed25519` (clave privada SSH), `repo/.env` (OPENROUTER, GOOGLE,
  GITHUB, TELEGRAM, HF tokens), `home/.local/share/opencode/auth.json` y
  `home/.config/gh/`. Pendrive portátil + vfat sin cifrar = pérdida del
  soporte ⇒ compromiso total. Su propósito (transporte de la migración) ya
  estaba cumplido desde el 2026-12-21.
- **Decisiones del usuario (5.7):** 1) borrar el tar del pendrive; 2) cifrar la
  copia de home con GPG y borrar el plano.
- **Ejecutado (todo-o-nada, verificación antes de borrar):**
  1.sha256 de la copia de home re-verificado contra su manifest ✓.
  2. Cifrado con los MISMOS parámetros que `respaldar_datos_privados.py`
     (`--symmetric --cipher-algo AES256 --s2k-mode 3 --s2k-digest-algo SHA512
     --s2k-count 65011712`, passphrase `~/.respaldo_privado.pass`) →
     `~/electronica_transfer_2026-12-19.tar.gz.gpg` (109 MB, modo 0600) +
     manifest `.sha256` propio.
  3. **Round-trip verificado ANTES de borrar**: descifrar → sha256
     `34e6f1bed8190cce05ecedcee3712ebd0f0ea95f4e9c5780d36fa78607312266` =
     idéntico al original.
  4. Borrado del tar plano y su `.sha256` en home.
  5. `shred -u -n 1 -z` del tar en el pendrive (sobrescritura + cero + unlink;
     en vfat no hay garantía forense de borrado, pero cubre el modelo de
     amenaza) y borrado de su `.sha256`.
- **Estado final:** pendrive `MIGRACION` = SOLO `RESPALDO_PRIVADO_ELECTRONICA/`
  (`.gpg` AES-256 + README + SHA256SUMS; sha256 re-verificado ✓). Home =
  `electronica_transfer_2026-12-19.tar.gz.gpg` cifrado (0600, manifest
  verificado ✓). **Cero credenciales en texto plano** fuera de las vivas
  (`~/.ssh/id_ed25519`, `.env`, `auth.json` — que son las de trabajo).
- **Restaurar el tar cifrado de home** (si alguna vez hace falta):
  `gpg --batch --pinentry-mode loopback --passphrase-file ~/.respaldo_privado.pass --decrypt ~/electronica_transfer_2026-12-19.tar.gz.gpg | tar -xOf - RESPALDO_OPENCODE/...`

## Pendientes
- FreeCAD vía MCP: listo para retomar (instalar flatpak GUI + configurar
  `freecad-mcp` por `uvx`), sin fecha fijada (decisión 5.2: "para después").
- **Respaldos en disco externo (heredado de 2026-12-21): CERRADO del todo**
  (continuaciones 3, 5 y decisión 6): respaldo cifrado en pendrive y home, fsck
  ejecutado, tar plano con credenciales destruido en ambos soportes, y el
  usuario decidió que el pendrive vfat basta (sin LUKS). Salvo una cosa que
  depende del usuario: **cambiar su contraseña de sudo** (quedó expuesta en el
  chat; dijo que lo haría más tarde).
- Avisos de la auditoría (no bloquean): directivas (9 capacidades declaradas con
  `Status: planificado`), peso_git (353 MB, 10 ficheros ≥ 5 MB), pdf_stale (42
  PDF sin `.tex` del mismo nombre), estado_sesion (1 vista sin log).
