# 2026-11-28 — telegram_publicar_gh_auth_401

## Tema
Fallo de autenticación de GitHub (`HTTP 401: Requires authentication`, GraphQL)
al confirmar desde Telegram la publicación de los cuestionarios SEMANA_02 tras
un arranque en frío, y su resolución sin tocar la barrera anti-fuga.

## Contexto
- El modo directo del gateway (`flujo_telegram.py` → `execution/telegram_publicar.py::despachar`)
  ya había funcionado desde el celular: `/publicar s02` → `/confirmar s02 <token>`
  → HTTP 200, y después `/ocultar s02` → HTTP 404.
- Tras encender el PC sin abrir OpenCode, `/ping` y el dry-run respondieron,
  pero `/confirmar s02 <token>` devolvió el 401 de GraphQL.
- Estado comprobado antes de tocar nada: repo `private`, `has_pages: false`,
  URL HTTP 404. Es decir, el 401 ocurrió antes de cualquier push o cambio de
  visibilidad: no hubo publicación parcial.

## Decisiones (usuario)
1. No hay una decisión nueva del usuario en esta sesión. Se actuó sobre la
   orden de publicación que él mismo había enviado y que falló por el 401;
   repetir `/publicar` + `/confirmar` con el mismo código fue la continuación
   de esa orden, no una publicación improvisada.
2. Se mantuvo la política previa: `gh auth` es la única fuente de autenticación;
   `execution/publicar_github.py::entorno_git()` sigue retirando
   `GITHUB_TOKEN`/`GH_TOKEN` del entorno. No se duplicó la barrera anti-fuga ni
   se metió decisión de publicación en el chat.

## Actividades
- Diagnóstico:
  - `gh auth status` en la shell del usuario: OK, cuenta `cero97-ctrl`,
    token `gho_…` con scopes `repo`, `workflow`, `read:org`, `gist`,
    `admin:public_key`, pero con origen `(keyring)`.
  - `systemctl show telegram_gateway.service`: `User=cero`, `WorkingDirectory`
    en el repo, `Environment=` vacío; `/proc/<pid>/environ` sólo tiene
    `HOME`, `PATH`, `XDG_DATA_DIRS` (ni `DBUS_SESSION_BUS_ADDRESS` ni
    `XDG_RUNTIME_DIR`).
  - `env -i HOME=/home/cero PATH=… XDG_RUNTIME_DIR=/tmp/no-runtime
    DBUS_SESSION_BUS_ADDRESS=unix:path=/tmp/no-bus gh repo view …`
    reprodujo exactamente el `HTTP 401: Requires authentication` del bot.
    Causa raíz: el token de `gh` está en el keyring de la sesión gráfica y el
    servicio systemd no alcanza el bus de sesión en un arranque en frío.
  - `~/.config/gh/hosts.yml` no contenía `oauth_token`: sólo `user`,
    `git_protocol` y la entrada vacía del usuario.
  - El `GITHUB_TOKEN` de `.env` es distinto del token de `gh` y devuelve
    `401 Bad credentials` en `gh api user`: descartado como respaldo, como ya
    advertía el comentario de `entorno_git()`.
- Corrección (configuración de la máquina, no código del repo):
  - Respaldo de `hosts.yml` en `/tmp/opencode/gh_hosts_backup_20261128_201609.yml`
    (modo 0600, token sin mostrar en ningún log).
  - `gh auth login --hostname github.com --git-protocol ssh --with-token
    --insecure-storage` con el token leído de la sesión ya desbloqueada.
    Ahora `gh auth status` marca el origen
    `(/home/cero/.config/gh/hosts.yml)` y el archivo queda en modo 0600.
  - Verificado con entorno hostil (bus inexistente): `gh repo view` y
    `gh auth status` funcionan; los scopes siguen siendo los mismos.
- Repetición de la orden con el intérprete y el entorno limitado del servicio
  (`.venv/bin/python`, `env -i HOME/PATH/USER/LOGNAME/SHELL/XDG_DATA_DIRS`):
  - `/publicar s02` → dry-run OK, 4 archivos de alumno con los SHA conocidos
    (`fe6d8c8…`, `323ee39…`, `3b91f6b…`, `d35cb16…`).
  - `/confirmar s02 <token>` → `status: ok`, `publicado: true`,
    `pages_visible: true`, `visibilidad: public`.
- Verificación final:
  - `gh api repos/cero97-ctrl/cuestionarios-ciberseguridad-s02` →
    `private: false`, `has_pages: true`, `visibility: public`.
  - `curl …/?cb=<epoch>` → HTTP 200.
  - Contenido de la raíz pública: `.nojekyll`, `index.html` y los cuatro
    `*_alumno.html`; ningún `_docente`.
  - `grep -cE 'const CLAVE|\*\*Answer:\*\*|Modo docente'` sobre los cuatro
    HTML publicados → 0 en todos.
- Documentación: `directives/telegram_publicar_cuestionario.yaml` pasó de
  v3.1.0 a v3.2.0 con el nuevo edge case `gh_auth_tras_arranque_en_frio`.
- **Prueba real del usuario tras el fix** (desde el celular, fuera de OpenCode y
  tras arranque en frío): `/ping` → `/publicar s02` → `/confirmar s02 <token>`
  → publicado; después `/ocultar s02` → oculto. El usuario reportó «prueba
  exitosa». Verificación remota al cierre: `private: true`,
  `has_pages: false`, HTTP **404**, raíz con `.nojekyll`, `index.html` y los
  cuatro `*_alumno.html` con los mismos SHA; `raw.githubusercontent.com`
  responde 404 por repo privado, coherente con el estado pedido.

## Pendientes
- Si se vuelve a ejecutar `gh auth login` SIN `--insecure-storage`, el token
  regresa al keyring y el servicio vuelve a dar 401 en el próximo arranque en
  frío. Mantener el almacenamiento en archivo o repetir el procedimiento.
- La migración a otra PC debe replicar `~/.config/gh/hosts.yml` además de
  `.env` (ya está en la checklist de migración de AGENTS.md la copia de
  `~/.config/opencode/`; conviene añadir `hosts.yml` cuando se migre de verdad).
- Sitio oculto a petición del usuario al cierre de la prueba (`private`, Pages
  `false`, HTTP 404). El contenido publicado sigue intacto: `/ocultar` no hace
  push ni borra archivos.
- Los untracked ajenos de `cursos/LABORATORIO_I_FISICA/practicas/web/` siguen
  intactos y no se incluyeron en la confirmación.
