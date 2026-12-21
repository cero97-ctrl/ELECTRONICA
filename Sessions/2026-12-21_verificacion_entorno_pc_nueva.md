# 2026-12-21 — verificacion_entorno_pc_nueva

## Tema
Verificación del entorno restaurado en la PC nueva (ALFA) tras completar la
transferencia de respaldos y dejar el entorno 100% operativo.

## Contexto
- La transferencia de los respaldos a la PC nueva y la clonación completa del
  repo ELECTRONICA ya se ejecutaron (cierre del pendiente de la bitácora
  2026-12-19). Esta sesión corre en la PC nueva: host `ALFA`, AMD Ryzen 5 PRO
  4650GE (12 hilos), 14,93 GB RAM, disco NVMe 467,89 GB, Linux 7.0.0-44-generic.
- El usuario pidió actualizar bitácoras, verificar el estado del entorno
  (conda, plugins, credenciales, `--check` de respaldos) y dejarlo 100 %
  operativo.

## Decisiones (usuario)
1. La transferencia de respaldos por pendrive y el clonado de ELECTRONICA en la
   PC nueva se dan por completados.
2. Se instruye dejar el entorno 100 % operativo (instalar lo que falte para
   que todos los flujos funcionen en la PC nueva).

## Actividades
- **Diagnóstico base:** `execution/env_diagnostic.py` (hardware Ryzen 5 PRO
  4650GE, 14,93 GB RAM, sin GPU, 424,86 GB libres). `CONDA_DEFAULT_ENV=elect_env`
  (Python 3.10.20, `anaconda3 → miniconda3`). Node v22.23.1 vía nvm.
- **Credenciales:** `.env` con todas las claves (`OPENROUTER_API_KEY`,
  `GITHUB_TOKEN*`, `TELEGRAM_BOT_TOKEN`, `HF_TOKEN`, etc.); `auth.json`,
  `~/.config/gh/hosts.yml` y `~/.ssh/*` en 0600; skills globales restauradas
  en `~/.config/opencode/skills/` y `~/.claude/skills/`; `.groq_api_key`
  ausente (legacy opcional).
- **Respaldos verificados:** `flujo_exportar_entorno.py --check` → exit 0
  (819 archivos, 3 716 463 bytes); `flujo_respaldar_datos_privados.py --check`
  con passphrase → exit 0 (353 archivos, 55 399 050 bytes); ambos
  `sha256sum -c` OK. Bancos de preguntas y resultados restaurados en `cursos/`.
- **Git:** repo en `origin/master` (0/0), último commit `bffe7d1`; untracked
  intencional `cursos/LABORATORIO_I_FISICA/practicas/web/` presente. La PC nueva
  no tenía `~/.gitconfig`; se configuró la identidad global acordada con la
  historia del repo (`CESAR RODRIGUEZ <cero97@yahoo.com>`). El remoto HTTPS
  falló al hacer push sin credential helper; se resolvió con
  `gh auth setup-git` (helper de `gh` en `~/.gitconfig`) y el push de
  `4bd8ef9` quedó en `origin/master`.
- **Brechas detectadas:** `pdflatex` no instalado; `gh` CLI no instalado
  (`hosts.yml` sí); `telegram_gateway.service` no registrado en systemd;
  `~/.npm-global/bin` fuera del PATH de shell (el MCP platformio usa ruta
  absoluta y funciona).
- **Entorno completado (mismo día, con sudo autorizado por el usuario):**
  instalados vía apt `gh` 2.45.0 y TeX Live (`texlive-latex-base`,
  `-recommended`, `-extra`, `-fonts-recommended`, `-fonts-extra`, `-lang-spanish`,
  `-pictures`, `-science`, `latexmk`). Prueba de compilación con todos los
  paquetes del repo (`babel spanish`, `siunitx`, `circuitikz`, `pgfplots`,
  `tcolorbox`, `fontawesome5`, `sourcesanspro`): exit 0, 0 errores.
  `gh auth status` → cuenta `cero97-ctrl` autenticada. Se corrigió
  `telegram_gateway.service` en el repo (rutas antiguas de `~/MEGA/...` y
  `.venv` → `/home/cero/ELECTRONICA`, Python de `elect_env`, `network-online`),
  se instaló en `/etc/systemd/system/` y se habilitó: servicio `active`.
- **Incidencia abierta del gateway:** los logs muestran `409 Conflict` en
  `getUpdates` (solo hay un proceso local en ALFA, PID 11852); la causa
  esperada es que el gateway de la laptop vieja sigue activo con el mismo bot.
  Hay que detenerlo/deshabilitarlo en la laptop vieja.

## Pendientes
- Detener/deshabilitar `telegram_gateway.service` en la laptop vieja (o apagarla)
  para que el de la PC nueva deje de recibir `409 Conflict` de Telegram.
- Mover los respaldos de `~/` a un disco externo cifrado cuando esté disponible
  y borrar copias locales tras verificar; mantener la passphrase separada.
- Revisar la nota de `AGENTS.md` sobre FreeCAD aplazado por RAM: la PC nueva
  tiene 14,93 GB (decisión pendiente).
