# 2026-12-06 — cuestionario_s03_nomina_por_rol_y_vigilancias

## Tema
Cierre de la preparación del control S03 de Ciberseguridad (lunes 2026-12-07,
10:40–11:40 hora de Caracas): reparto de la nómina por rol y dos vigilancias
automáticas antes y después del examen.

## Contexto
- La revisión de preparación se hizo sobre datos medidos, no supuestos: 4 Workers
  `s3*` sanos y con la ventana cerrada, token de resultados válido, gateway
  `active`, ocultación de `electronica` programada para las 10:30, HTML local y
  remoto idénticos byte a byte y hashes de clave desplegados correctos.
- Hallazgo que motivó la sesión: los cuatro Workers se habían desplegado con la
  **misma nómina de 11 cédulas**. El «único intento» que garantiza el Worker es
  por cédula **y por cuestionario**, de modo que una cédula podía entregar en
  cualquiera de los cuatro. Como tres de las cuatro claves salieron
  concentradas en «A» (Rojo/Azul/Legal = `AAAAAAAAAA`), marcar todo «A» en una
  de esas variantes daba 10/10 sin estudiar.
- `alumnos_*.csv` está en `.gitignore:81`, así que la nómina con nombres y
  cédulas no se publica; solo viaja como secreto `CEDULAS` de cada Worker.

## Decisiones (usuario)
1. **No barajar las opciones hoy.** El contenido no se toca a 24 h del examen;
   la clave todo-A se corrige en S04, que se generará ya barajada.
2. **Aprobar las dos vigilancias nuevas:** sonda de ventana a las 10:41 y aviso
   de cierre a las 11:45.
3. **Aprobar el script determinista** para repartir la nómina (reutilizable en
   S04) en lugar de escribir las listas a mano, y dar el reparto: grupo 1 rojo
   (Parejo, Díaz), grupo 2 azul (Zapata, López, Delgado), grupo 3 púrpura
   (Caballero, Velásquez, Márquez), grupo 4 legal (Caña, Rodríguez, Alfonzo).
4. **Cambio de decisión (mismo día, horas después): barajar HOY.** La decisión 1
   se revisó al confirmar que **S02 también salió todo-A en las cuatro
   variantes**: no era un riesgo teórico de S03 sino un patrón ya presentado la
   semana anterior, y los alumnos lo habían notado. El usuario pidió barajar hoy
   y en los próximos cuestionarios. Se ejecutó con la regla de que la clave no
   concentre más de 3 respuestas en una letra (con 10 preguntas y 4 opciones,
   3-3-2-2 es el reparto más plano posible).

## Actividades
- **Capa 3 — `execution/dividir_nomina_por_rol.py`** (+
  `test_dividir_nomina_por_rol.py`, **42 aserciones**): recibe la nómina oficial
  y un CSV `cedula,rol`, y escribe `alumnos_<rol>.csv` conservando las líneas
  originales y el orden de la nómina. Todo o nada: cédula sin rol, rol
  desconocido, cédula repetida, cédula ajena a la nómina o rol vacío → código 3
  sin escribir nada. La regla de cédula se reutiliza de
  `execution/notas_definitivas.py` (la misma del Worker y del acta).
- **Reparto como dato:** `cursos/CYBERSEGURIDAD/evaluaciones/alumnos_roles_s3.csv`
  (gitignored). Resultado medido: **2 / 3 / 3 / 3 = 11**, sin repetidos y sin
  nadie sin rol.
- **Redespliegue de los 4 Workers** con su nómina (`--nomina alumnos_<rol>.csv`),
  sin tocar fuente ni clave. Verificación medida por `/salud`: `inscritas` =
  **2 / 3 / 3 / 3**. Los hashes de clave siguen en `7364424d` (rojo, azul, legal)
  y `8909ddbc` (púrpura). La ocultación automática quedó reprogramada a
  2026-12-07 10:30 (misma hora, sin cambios).
- **Capa 3 — `execution/verificar_ventana_examen.py`** (+ test, **46
  aserciones**): sonda que envía una entrega **completa con cédula ficticia**
  `V-00000000`. Se necesita el cuerpo completo porque la ventana se valida antes
  de `validarEntrega`, pero la nómina se valida después: un cuerpo vacío se
  quedaría en «entrega inválida» y parecería sano sin haber probado nada.
  Esperado: 403 «cédula no inscrita» = ventana abierta y nómina aplicada. Hoy
  devuelve **código 2** («fuera de la ventana»), que es lo correcto antes del
  examen. El cuerpo se validó además contra el `validarEntrega` real del Worker
  (los 4 pasan y llegan a la nómina). Códigos: 0 ok · 2 ventana cerrada · 3 una
  cédula ajena pudo entregar · 4 el despliegue no coincide · 5 la sonda no llegó
  a la nómina · 6 el aviso de Telegram no se pudo enviar.
- **Capa 3 — `execution/aviso_cierre_examen.py`** (+ test, **30 aserciones**):
  mide visibilidad del repo del workspace y del paquete, y el estado de las
  páginas; compone el recordatorio de los tres pasos en orden (`/ocultar s03` →
  `/publicar electronica` → `/confirmar electronica <token>`) y marca como
  anomalía que `ELECTRONICA` siga en `public` (el cierre automático no ocurrió).
  Un 404 en las páginas **no** es anomalía: es el estado de después del cierre.
- **Automatizaciones** (todas `America/Caracas`):
  - 06:30 — recordatorio de presentación (ya existía).
  - 10:20 — pre-examen: gateway, 4 HTML en 200, 4 `/salud` con
    `inscritas` = 2/3/3/3, y `ocultar_en` = 10:30.
  - 10:32 — confirma que `electronica` quedó `private`.
  - **10:41** — sonda de ventana (shell, sin modelo) + resumen por Telegram.
  - **11:45** — aviso de cierre medido (shell, sin modelo) + Telegram.
  - Las de 10:20 y 10:32 se recrearon para corregir la expectativa obsoleta
    (`inscritas=11`) y para apuntar a la sesión actual.
  - El canal de Telegram se probó con un envío real: **OK**.

### Barajado de la clave (decisión 4, ejecutada el mismo día)
- **Capa 3 — `execution/barajar_cuestionario.py` ampliado.** Dos cambios, ambos
  deterministas y probados (el test pasó de **38 a 64 aserciones**):
  - `--fuente`: baraja la fuente del alumno con **la misma permutación** que el
    canónico. Era imprescindible: `md_a_html._cruzar()` compara las opciones
    como pares `(letra, texto)` **en orden**, así que mover solo el archivo de
    respuestas habría dejado la clave apuntando a otra opción y el Worker
    calificando al revés. La fuente conserva su front matter byte a byte
    (`aviso`, `grupo`, `semana`, `presentacion` y `entrega_url`, que `dividir`
    no repone).
  - `--max-repeticiones N`: busca de forma determinista (`semilla`, `semilla#2`,
    `semilla#3`…) la primera que deja la letra más repetida en ≤ N preguntas.
    Con 10 preguntas y 4 opciones se pidió **N=3**; la semilla elegida se
    informa y se guarda en el informe, así que el resultado es reproducible.
- **Antes de escribir** se valida la pareja con `_cruzar` (la misma barrera del
  despliegue) y con `md_a_html.cargar_clave` sobre copias temporales. Si algo no
  cuadra, no se escribe nada.
- **Respaldo previo** de las 8 fuentes y los 8 HTML en
  `.tmp/barajar_s03_antes_20261206_110550/` (los `cursos/*/evaluaciones/` están
  gitignored: git no es red de seguridad aquí).
- **Claves medidas después del barajado:**
  | Rol | Antes | Después | Semilla |
  |---|---|---|---|
  | Rojo | `A A A A A A A A A A` | `A B A D B C C C D D` | base (1.º intento) |
  | Azul | `A A A A A A A A A A` | `A C B C D B D A A D` | `#7` |
  | Púrpura | `B B B C A B B A A B` | `A B D C A A C D D B` | `#2` |
  | Legal | `A A A A A A A A A A` | `C A D A B C A D C D` | `#7` |
  Ninguna letra concentra más de 3/10: marcar todo «A» da 3/10 como máximo.
- **Contenido intacto:** 10 enunciados iguales en los 4 roles, multiconjunto de
  opciones idéntico (comparado contra el respaldo, incluido el HTML), sin
  `**Answer:**` en ninguna fuente y `justificacion_items` 1..10 conservado.
- **HTML regenerado** (8 archivos + índice) con `flujo_evaluacion_web.py`; la
  clave del `docente` coincide con la nueva y el `alumno` no la lleva.
- **4 Workers redesplegados** con `--env s3|s3_azul|s3_purpura|s3_legal` y
  **sin** `--nomina`/`--inicio`/`--fin` (esos secretos no se tocan: el flujo solo
  escribe los que recibe). `clave_sha256` reportado por el despliegue =
  recalculado localmente, los cuatro: `a6ec6fc9`, `4b75253e`, `37763fad`,
  `d16849d8`. `/salud` sigue midiendo **2 / 3 / 3 / 3** y la ventana cerrada.
- **Política dejada en la capa 1**: `directives/evaluacion_web.yaml` v1.1 gana el
  paso 1 (barajar la pareja, obligatorio antes de generar el HTML) y un edge case
  para «clave concentrada en una letra», para que la próxima semana no dependa de
  recordar esta sesión.
- **Contenido nuevo subido YA al repo privado** (`--push --visibilidad private`),
  porque el remoto dejó de ser idéntico al cambiar el orden de las opciones.
  Verificado con la API: los 4 HTML remotos coinciden byte a byte (sha256) con
  los locales; el repo sigue `private`, `has_pages:false` y las 4 URLs en 404.
  Así mañana el único paso es encender Pages, sin `--push`.

## Pendientes
- **Crítico para mañana (manual, por diseño):** `cero97-ctrl/cuestionarios-ciberseguridad-s03`
  está `private` con `has_pages:false`; las 4 URLs dan **404**. Devolverlo a
  público entre **09:50 y 10:00** (Pages necesita tiempo de build):
  `python3 flujo_publicar_cuestionario.py --web-dir cursos/CYBERSEGURIDAD/evaluaciones/web/SEMANA_03 --repo cero97-ctrl/cuestionarios-ciberseguridad-s03 --visibilidad public --json`
  **Sin `--push`**: el contenido barajado ya se subió hoy y está verificado
  byte a byte contra el remoto. Verificar 200 en los 4 HTML.
- 10:41 y 11:45: vigilancias automáticas (ya creadas).
- Después del examen: `flujo_acta_cuestionario.py --consolidar --semana 3` y
  `flujo_registrar_nota_definitiva.py`.
- S04: generar **ya barajado** reutilizando `execution/barajar_cuestionario.py
  --fuente <fuente> --canonico <respuestas> --max-repeticiones 3` sobre cada
  pareja (mismo barajado de la fuente y de la clave) y
  `dividir_nomina_por_rol.py` con el reparto de esa semana.
- Si un alumno cambia de grupo el día del examen, su Worker lo rechaza (403)
  hasta redesplegar la nómina (un minuto).
