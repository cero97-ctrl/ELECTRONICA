# 2026-11-29 — ocultar_s02_retardo_cache_pages

## Tema
El usuario percibió que `/ocultar s02` tardó más que en ocasiones anteriores.
Se midió el comando y la propagación por separado para distinguirlos.

## Contexto
- Ciclo previo del día: `/publicar s02` + `/confirmar s02` (push, 41 s),
  verificación final por OpenCode con headers `no-cache`, y después `/ocultar s02`.
- `directives/publicar_cuestionario.yaml` ya documentaba el caso «La URL sigue
  en 200 aunque el repo ya es privado» con una medición de 2026-11-11 (`age: 197`
  a los dos minutos).

## Decisiones (usuario)
1. No se cambió ningún flujo ni comando: el usuario solo reportó la percepción
   de lentitud. Se acumuló la evidencia en la directiva existente (self-annealing),
   sin inventar lógica nueva.

## Actividades
- `execution/estado_sesion.py check` → `veredicto_global: ok`. Bitácora nueva creada.
- Origen (fuente de verdad), `gh api repos/cero97-ctrl/cuestionarios-ciberseguridad-s02`:
  `private: true`, `has_pages: false`, `updated_at: 2026-11-29T12:19:31Z`.
  El interruptor funcionó.
- Tiempo real del comando, desde `.tmp/session_log_publicar-cuestionario-20261129-081928.jsonl`:
  inicio `12:19:28.428504Z`, fin `12:19:30.876889Z` → **2,45 s**, `push: false`,
  `exit_code: 0`. No fue más lento: fue de los más rápidos del día.
- Comparativa de corridas recientes (mismo archivo de sesión, las 12 últimas):
  - `ocultar` / dry-run: 0,2–3,1 s.
  - `publicar` con push: 24–41 s (`12:14:42→12:15:23`, `11:59:32→12:00:05`,
    `11:47:31→11:47:41`, `11:39:49→11:40:13`).
- CDN de Pages, `curl -sSI` a las `12:26:28Z`:
  - `index.html` (`/`): **HTTP 404**, `age: 0`, `x-cache: MISS` → ya oculto.
  - `rol_rojo_cuestionario_s2_alumno.html`: **HTTP 200**,
    `cache-control: max-age=600`, `age: 508`, `x-cache: HIT`.
  - Recheck a las `12:26:39Z`: `age: 519` (+11 en 11 s) → envejecimiento real,
    copia servida por el borde, no por el origen.
- La copia cacheada se pobló ~`12:18:00Z` (12:26:28 menos 508 s), es decir
  ~90 s ANTES del ocultar; coincide con la verificación final con headers
  `no-cache` previa al cambio. Correlación temporal, no causalidad demostrada:
  una petición `no-cache` fuerza revalidación y el borde puede volver a cachear
  la respuesta 200.
- Conclusión: el retraso fue del **CDN (TTL `max-age=600`, ~10 min)**, no del
  comando ni del repo. La URL del índice ya daba 404; las páginas concretas
  seguían sirviendo la copia vieja.
- `directives/publicar_cuestionario.yaml`: ampliado el caso límite existente con
  la medición de esta sesión (comando 2,45 s vs. `age: 519` a los ~7 min) y la
  consecuencia práctica de no verificar con `no-cache` justo antes de ocultar.

## Pendientes
- Ninguno. El usuario pidió una pausa; nos conectamos más tarde.
- No tocar `cursos/LABORATORIO_I_FISICA/practicas/web/` ni
  `publicar_lab1_practicas_web.sh` (trabajo ajeno, untracked).
- Al cerrar: `python3 execution/bitacoras.py check`.
