# 2026-12-15 — podado_directivas_cuestionarios_web

## Tema
podado_directivas_cuestionarios_web

## Contexto
- Retomamos el riesgo señalado el 14: las directivas crecen y `evaluacion_web.yaml`
  había pasado de ~360 a 414 líneas. Medido hoy, no era la más larga
  (`visibilidad_repo_telegram.yaml` 560, `disenar_curso.yaml` 555,
  `entregar_respuestas_worker.yaml` 503, `acta_cuestionario.yaml` 446).
- El problema no es el tamaño en sí, sino dos efectos: el coste de leer el YAML
  completo para encontrar dos párrafos, y el *drift* interno (el 14 tuvimos que
  corregir un `contract.aviso` que todavía prohibía consultar repositorios
  mientras el HTML decía lo contrario).
- El usuario levantó **solo para esto** la pausa acordada el 14 (esperar a la HP
  EliteDesk 805 G6). No se instala nada ni se toca configuración de la PC nueva.

## Decisiones (usuario)
1. Levantar la pausa únicamente para arreglar el crecimiento de las directivas.
2. Podar antes de partir: conservar **un YAML canónico por flujo** (sus claves
   son el contrato), mover el contexto histórico a `Sessions/` y dejar punteros.
3. Partir en varios SOP solo si una sección llega a ser reutilizable por
   separado **y** el canónico supera ~600 líneas. No es el caso hoy.
4. No tocar las directivas leídas en caliente por código
   (`visibilidad_repo_telegram.yaml`, `telegram_publicar_cuestionario.yaml`)
   sin actualizar sus tests. Las podadas hoy no son parseadas por ningún script.
5. Aprovechar el podado para corregir un desfase real: `publicar_cuestionario.yaml`
   seguía diciendo «código 5 si no» para `--web-dir` aunque el código ya acepta
   una subcarpeta directa como `web/archivo_noviembre`.
6. Fijar la estrategia de lectura por secciones en `.agent/AGENT_FRAMEWORK.md`
   para que se cargue sola en cada sesión: el usuario pidió que se recuerde
   «siempre», y lo fiable no es la conversación sino lo que lee `opencode.json`
   vía `instructions: [".agent/*.md"]`.

## Actividades
- `directives/evaluacion_web.yaml` v1.3: **414 → 308 líneas** (−106, 26 %).
  Se conservaron las 7 claves de `steps`, los 19 casos límite, `goal`,
  `required_inputs`, `contract`, `expected_outputs` y `security`. Se podaron:
  justificación del CDN MathJax, el bloque «Antes de empezar», detalle del
  borrador, el paso de barajado y seis casos límite largos.
- `directives/publicar_cuestionario.yaml`: **256 → 209 líneas** (−47, 18 %).
  Se conservaron 5 pasos y 14 casos límite. Se podaron el motivo de la API REST
  frente a `gh repo edit`, la rutina horaria del día del examen y las mediciones
  de caché. Se corrigió `--web-dir`: admite `web/`, `web/SEMANA_NN` y cualquier
  **una** subcarpeta directa; código 5 solo si sale de `cursos/<CURSO>/
  evaluaciones/web/` o si hay más de un nivel. La barrera real sigue siendo
  `_validar_payload` + `git check-ignore`.
- Se eliminó el último ejemplo contrario a la política vigente: el `aviso:`
  decía «NO consulten sus repositorios GitHub para responder el cuestionario».
  Ahora solo figura el texto aprobado del 2026-12-14.
- `.agent/AGENT_FRAMEWORK.md`: regla durable «podar antes de partir», umbral
  ~600 líneas y aviso sobre directivas leídas en caliente (2 líneas nuevas).
- `.agent/AGENT_FRAMEWORK.md` (segundo pase): regla durable de lectura por
  secciones — `grep -n '^[a-z_]*:'` para el índice, `sed -n 'A,Bp'` (o `read`
  con `offset`/`limit`) para el rango, y repetir el `grep` tras cada edición.
  Se verificó que `opencode.json:3` carga `.agent/*.md`, así que la instrucción
  entra en contexto al arrancar cualquier sesión nueva.
- Verificación: ambos YAML parsean con `yaml.safe_load`; conteo de pasos/casos
  idéntico al original; `grep` de las dos frases obsoletas → 0 resultados;
  `execution/estado_sesion.py check` → `veredicto_global: ok`.

### Contexto histórico movido aquí (los punteros de los YAML apuntan a esta bitácora)
- **MathJax:** CDN de `cdn.jsdelivr.net`, única URL externa; auto-hospedar ~1,5 MB
  de fuentes se descartó por peso y porque obligaba a tocar el publicador. El
  alumno ya necesita red para entregar al Worker.
- **Borrador:** verificado el 2026-11-14 con Chrome headless en cuatro fases
  (responder/guardar, recargar/restaurar, retomar/enviar, recargar tras enviar),
  más caducidad y huella distinta; no sobrevive en incógnito ni otro perfil.
- **Barajado:** clave `A A A A A A A A A A` detectada en S02 y S03 (Rojo, Azul y
  Legal); con 10 preguntas y 4 opciones el reparto más plano es 3-3-2-2, de ahí
  `--max-repeticiones 3`.
- **Aviso:** la redacción anterior («NO consultes los repositorios», bitácora
  2026-11-27) fue sustituida el 2026-12-14 por «Sí puedes consultar tus
  repositorios para ubicar tu evidencia, pero no se permite copiar y pegar…».
- **Rotación semestral:** los 7 lotes y sus repos están en
  `Sessions/2026-12-14_rotacion_semestral_cuestionarios_web_antipegado.md`.
- **Día del examen (2026-11-15):** `private → public` tardó 43 s en repo sin 404
  previo y 50 s con el 404 cacheado; rutina medida: 10:40 `public`, +60 s `curl`
  de las 4 URLs, 11:35 `private` (contenido deja de servirse al expirar
  `max-age`, hasta ~10 min).
- **Caché del borde:** 2026-11-11, una página seguía 200 con `age: 197` dos
  minutos después de ocultar; 2026-11-29, `/ocultar` terminó en 2,45 s con repo
  `private: true`/`has_pages: false` y página en 200 con `age: 519` (~7 min),
  mientras el índice daba 404 inmediato (`age: 0`, `x-cache: MISS`). Una
  verificación final con `Cache-Control: no-cache` reinicia el TTL: verificar
  con `gh api`, no con la URL.
- **`gh api` con cuerpo vacío:** 2026-11-29 devolvió `unexpected end of JSON
  input`; reintentar el mismo comando hasta 3 veces, verificar estado parcial
  (`{private,has_pages}`). El `HTTP 401 ... graphql` de arranque en frío NO se
  reintenta.
- **Historial público:** borrar un archivo no lo oculta; el blob sigue
  alcanzable por su SHA. Solo sirve la visibilidad del repo (o reescribir
  historia, caro y sin efecto sobre clones ya hechos).

## Pendientes
- ~~Mantener el hábito de lectura por secciones~~ **Hecho 2026-12-15**: la
  regla quedó fijada en `.agent/AGENT_FRAMEWORK.md`, que se carga en cada sesión.
  Queda aplicarla: índice con `grep -n '^[a-z_]*:'`, rango con `sed -n 'A,Bp'`,
  y repetir el `grep` tras cada edición.
- No partir `evaluacion_web.yaml` ni `publicar_cuestionario.yaml` hasta superar
  ~600 líneas y encontrar una sección reutilizable por separado.
- No podar ni partir `visibilidad_repo_telegram.yaml` ni
  `telegram_publicar_cuestionario.yaml` sin correr antes
  `execution/test_telegram_publicar.py` y `execution/test_flujo_visibilidad_repo.py`.
- Sigue vigente el checklist de rotación semestral en
  `directives/evaluacion_web.yaml` → `rotacion_semestral`; no regenerar ni
  publicar nada hasta que el usuario lo pida.
- Sin cambios en la HP EliteDesk 805 G6, sin instalar Graphify/Obsidian y sin
  crear el índice `ast` + SQLite: eso queda para cuando llegue la máquina.
