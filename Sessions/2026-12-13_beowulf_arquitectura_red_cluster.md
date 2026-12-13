# 2026-12-13 — beowulf_arquitectura_red_cluster

## Tema
Análisis de la arquitectura de red del clúster Beowulf: inventario de las fuentes existentes, contradicciones entre ellas y hallazgos técnicos verificables, con **dos opciones de red para procesamiento en paralelo dejadas en evaluación** —heterogénea real (Ryzen) y homogénea X99 (Xeon)— a la espera de decidir cuál se implementa.

## Contexto

Sesión de solo análisis documental, sin tocar hardware ni generar PDF. El disparador es `docs/COMPUTO_PARALELO/beowulf.md` (registro exportado de un panel externo, "Studio"), que describe un clúster **X99 homogéneo** (1× Xeon E5-2690 v4, 256 GB DDR4 ECC, Qwen4-35B) y que **no coincide** con el clúster ya documentado en el repo.

Al revisar `Sessions/` antes de investigar no había ninguna bitácora previa del tema (glob `*beowulf*`, `*cluster*`, `*paralelo*` sin resultados), así que el análisis se hizo desde las fuentes primarias.

### Fuentes encontradas (cinco, no una)

| Fuente | Qué describe |
|---|---|
| `docs/COMPUTO_PARALELO/diseno_cluster.tex/.pdf` | Clúster heterogéneo real: laptop maestra + Ryzen 5 5500 + Dell R610 (2×E5620, 96 GB) + ASUS i7-3770. 18 núcleos, 613 GFLOPS, 1 GbE, $963.68 (precios 13/08/2026) |
| `docs/COMPUTO_PARALELO/beowulf.md` | Clúster X99 homogéneo + servidor Qwen4-35B + RAG/Qdrant/Open WebUI. ~$770 |
| `docs/SERVIDOR_POWEREDGE_R610/configuracion_definitiva.tex` (jun 2026) | R610 como servidor de inferencia único, headless, llama.cpp sin AVX, Llama-3-8B Q4, IP `192.168.1.100` |
| `docs/PC_ASUS/especificaciones_pc_ASUS.tex` (jun 2026) | BIOS: i7-3770, 8 GB DDR3, **79 °C en reposo**, SSD 240 GB |
| `docs/PC_PARA_IA/` (PC_IA.tex, B650, HP_ELITEDESK_VEREDICTO) | El Ryzen 5 5500 como workstation de IA ($809), no como nodo |

### Contradicciones detectadas (el motivo real de la sesión)

1. **Nodo maestro:** laptop "16 GB LPDDR4" (`.tex`) vs Xeon E5-2690 v4/256 GB (`beowulf.md`) vs la máquina real donde corre este repo, medida hoy: **Celeron N4020, 2 núcleos, 3,6 GB RAM**. Tres versiones del mismo nodo.
2. **Dos clústeres incompatibles, no dos versiones:** 18 núcleos heterogéneos (SSE4.2 / AVX / AVX2+FMA) frente a 14 núcleos homogéneos; presupuestos $963 vs ~$770; estrategias de software distintas.
3. **Tres esquemas de red:** `.1.10–.13` (cluster), `.1.100` (R610), y la realidad `192.168.0.4/24` por Wi-Fi. `192.168.1.0/24` es la subred por defecto de casi cualquier router doméstico: no es una red dedicada.

### Aclaración sobre la carta institucional

`docs/CARTAS/manuel_centeno.tex:398` describe el clúster Beowulf como fase evolutiva del ecosistema. En el análisis inicial se leyó como un **compromiso institucional ya adquirido** y así se le dijo al usuario. **Corrección del usuario (2026-12-13): la carta no recibió respuesta, por lo que no representa obstáculo alguno.** Queda anotado para no volver a tratarla como restricción.

### Estado del entorno verificado hoy

- `python3 execution/estado_sesion.py check` → `veredicto_global: ok`, sin huérfanos que purgar.
- `mpirun`, `mpicc` y `clush` **no están instalados** en el workspace: la pila completa de los documentos no existe todavía en ningún equipo.
- `pdflatex` sí está disponible.

## Decisiones (usuario)

1. **Dos opciones de red en evaluación, no una vigente** (decisión revisada el mismo día, ver decisión 7):
   - **Opción A — heterogénea real ("la red con el Ryzen")**: Ryzen 5 5500 + Dell R610 + ASUS i7-3770, maestro ligero. Es el hardware que ya existe.
   - **Opción B — homogénea X99 ("la red con el Xeon")**: 1× Xeon E5-2690 v4, 256 GB DDR4 ECC, placa X99. Es lo que describe `beowulf.md`.
   La elección queda **aplazada**; ninguna se declara vigente ni se descarta.
2. **Objetivo = productivo**: servir LLM/RAG a la universidad (disponibilidad, usuarios, API estable), no solo didáctico. Aplica al proyecto, no a una opción concreta.
3. **`beowulf.md` se conserva y se versiona en el repo como anexo de esta bitácora** (decisión revisada el mismo día, ver decisión 8). Su contenido no se corrige ni se reescribe: es registro histórico de lo conversado en el panel Studio.
4. **Entregable de esta sesión = análisis + bitácora, sin PDF todavía.** El documento maestro se escribe cuando la arquitectura esté decidida, para que no nazca obsoleto.
5. **La carta institucional sin respuesta no bloquea nada** (aclaración explícita del usuario).
6. Se confirma el diseño A–F propuesto (ver Actividades). Ese diseño describe **cómo se montaría la opción A**; no se aplica a la opción B.
7. **Revisión de la decisión 1 (misma sesión, 2026-12-13):** lo que se había fijado como "diseño vigente" pasa a ser **una de dos opciones** de red para procesamiento en paralelo. El usuario decide mantener **A (Ryzen heterogénea)** y **B (Xeon X99 homogénea)** como alternativas y **elegir más adelante** cuál se implementa. Se descarta explícitamente la lectura anterior de "A vigente / B a fase 2".
8. **Revisión de la decisión 3 (misma sesión, 2026-12-13):** `beowulf.md` **sí se versiona** en el repo, como anexo de esta bitácora, para que no se pierda si el panel Studio desaparece. Sigue sin corregirse: versionarlo no es validarlo. Ubicación: `docs/COMPUTO_PARALELO/beowulf.md` (docs = entregables/documentación; `Sessions/` queda para bitácoras).
9. **El conjunto de opciones NO es cerrado.** El usuario anticipa que a futuro pueden aparecer **más opciones (C, D, …) de topología** para la red de procesamiento en paralelo. La comparación A/B de esta bitácora es un punto de partida, no una lista exhaustiva, y no debe leerse como "solo hay dos caminos".

## Actividades

### 1. Lectura y contraste de las cinco fuentes
Se leyeron `diseno_cluster.tex` (562 líneas), `beowulf.md`, `configuracion_definitiva.tex` y `especificaciones_pc_ASUS.tex`, y se localizó la mención del clúster en la carta. Se comprobó que no existía bitácora previa del tema.

### 2. Hallazgos técnicos verificables (no opinión)

Sobre `beowulf.md`:
- El comando usa `qwen4_35b_q4.gguf` (**Q4**) pero el razonamiento de 10–11 tok/s es en **FP16**: son dos hipótesis distintas. FP16 de 35B ≈ 70 GB; con ~3B activos → 6 GB/token → techo 12,8 tok/s. En Q4 serían ~3 GB → ~25 tok/s. Hay que fijar **una**.
- `-march=native` compilando en el maestro y ejecutando en workers de otra microarquitectura ⇒ **SIGILL**. Es la misma trampa que ya documenta el doc del R610.
- `--mlock` sin `LimitMEMLOCK=infinity` en la unit systemd: el servicio arranca y falla en silencio.
- NFS con `intr`: ignorado por el kernel desde 2.6.25 y no aplica en NFSv4. Para `/home` lo correcto es `hard`, no `soft`. Falta `nfs-common`, UID/GID idénticos.
- Presupuesto incoherente: 8×32 GB DDR4 ECC a ~$300 mientras el otro documento paga **$430 por 2×32 GB no-ECC** (escasez DRAM 2026). Factor ~5.

Sobre `diseno_cluster.tex`:
- **FLOPS subcontados 2×**: usa 16/8/4 FLOP/ciclo cuando Zen 3 AVX2+FMA = 32, Ivy Bridge AVX = 16, Westmere SSE4.2 = 8. La aritmética interna es correcta; la convención no está declarada. Con la fórmula estándar el clúster da **≈1226 GFLOPS**, no 613.
- `\num{8}` **millones** de parámetros para Llama-3 8B → son 8 000 millones (error factual).
- "450 veces más rápido": 51,2 GB/s ÷ 125 MB/s = **410×** (con 112 MB/s reales, 457×). Fijar cuál se usa.
- Maestro al switch por "RJ45 / **Wi-Fi**": contradice "red dedicada" y mete jitter en el nodo que orquesta.
- Falta andamiaje: `/etc/hosts` o DNS local, NTP, MTU/jumbo, puertos de OpenMPI, governor/tuned, compilación por microarquitectura.

Sobre `SERVIDOR_POWEREDGE_R610`:
- `make LLAMA_AVX=0 …`: el Makefile de llama.cpp ya no existe, hoy es CMake (`-DGGML_AVX=OFF`).
- "hasta 192 GB" vs "96 GB instalada" en el `.tex`: capacidad vs instalado, hay que decir cuál es.

### 3. Diseño arquitectónico de la **opción A** (A–F, confirmado como propuesta para esa opción)

- **A. El maestro no puede ser la laptop** (portátil de consumo por Wi-Fi que suspende = peor SPOF). Reparto: **R610 = maestro + NFS + Qdrant + ingestión RAG**; **Ryzen 5 5500 = inferencia + cómputo** (Westmere no tiene AVX: 3–4× menos por FLOP); **ASUS = worker solo tras el mantenimiento térmico** (79 °C en reposo es una avería en curso); **laptop = consola de administración, no nodo**. Esto invierte lo que asumía `configuracion_definitiva.tex` (junio, cuando el Ryzen no existía).
- **B. No repartir el modelo entre nodos.** Con 1 GbE (~112 MB/s reales), partir un 30B añade ~4–8 tok/s de pérdida y un modo de fallo donde un nodo caído tumba el servicio. Se reparte el **servicio**, no el modelo: inferencia completa en el Ryzen, embeddings/ingestión/Qdrant en el R610, NFS para documentos. El RPC de llama.cpp queda como **experimento didáctico medible**, no como ruta de producción.
- **C. La arquitectura del modelo pesa más que el clúster.** En 6 núcleos Zen 3: denso 32B Q4 ≈ 2–3 tok/s (inservible interactivo); MoE ~30B-A3B Q4 ≈ 10 tok/s (usable). La premisa de `beowulf.md` (MoE/A3B para que la CPU sea viable) era **correcta** aunque su aritmética estuviera en FP16.
- **D. La RAM es la única línea del presupuesto que decide el diseño.** 30B Q4 ≈ 18 GB. **2×16 GB (32 GB)** sirve modelo + KV + pocos usuarios; **2×32 GB (64 GB, $430)** compra concurrencia. La MSI B550M tiene 4 ranuras: recomendación = **2×16 GB en fase 1** y medir antes de ampliar.
- **E. Requisitos no funcionales ausentes en ambos documentos:** auth + TLS delante de la API (8080 nunca expuesto; `--api-key` es el mínimo, no la solución); aislamiento del R610 (hardware de 2010 con firmware iDRAC de otra era: no colgarlo de la red universitaria abierta; switch dedicado + una sola puerta vía proxy o Tailscale); energía y ruido 24/7 (dos Westmere ~150–200 W); NTP (el repo ya tiene la cicatriz del RTC adelantado); **Slurm todavía no** (para servir LLM basta systemd + proxy, sin controlador como SPOF; Slurm entra en la fase didáctica/de lotes).
- **F. Entregable de hoy:** solo la bitácora, con las decisiones y lo no verificado marcado como tal.

### 4. Alertas de política registradas

- **Determinismo:** se hizo un sondeo inline (`lscpu`, `free -h`, `ip addr`) para anclar el análisis. Es lectura puntual de contexto, **no** una medición del clúster, y no debe repetirse: cuando se mida de verdad, la medición va a `execution/` (existen `flujo_diagnostico.py` y `flujo_auditar_sistema.py`, ambos de solo lectura) y el informe consume su JSON. Si "medir clúster → emitir informe" se vuelve flujo repetible, exige sus tres capas; un `.tex` a mano es un entregable, no un flujo.
- **Estilo LaTeX:** `diseno_cluster.tex` **duplica a mano** las 345 líneas del preámbulo de `execution/estilo_infografia.py` (líneas 1–345), violando la convención "never duplicate preambles". El documento consolidado debe nacer importando `PREAMBULO_INFOGRAFIA`.
- **Higiene git:** hay untracked intencionales (`cursos/LABORATORIO_I_FISICA/practicas/web/`, `publicar_lab1_practicas_web.sh`), así que **no** se usó `update_repo.sh`; el commit se hizo con `git add <ruta>` selectivo.

### 5. Las dos opciones, lado a lado (para decidir más adelante)

El usuario pide tratar **A (Ryzen)** y **B (Xeon X99)** como dos opciones de red para procesamiento en paralelo, sin declarar ninguna vigente. Comparación registrada para la decisión futura:

| Criterio | **A — Heterogénea real (Ryzen)** | **B — Homogénea X99 (Xeon)** |
|---|---|---|
| Hardware | Ya existe en el laboratorio | Todo por adquirir |
| Nodo de inferencia | Ryzen 5 5500 (Zen 3, AVX2+FMA) | Xeon E5-2690 v4 (Broadwell, AVX2+FMA) |
| Núcleos / hilos | 18 / 36 heterogéneos (SSE4.2, AVX, AVX2) | 14 / 28 homogéneos |
| RAM para modelo | 64 GB DDR4 (Ryzen) + 96 GB DDR3 ECC (R610) | 256 GB DDR4 ECC en un solo nodo |
| Costo incremental | ~$963 (R610 y ASUS ya son del lab) | ~$770 declarados, **no fiables** (ver hallazgo de precios de RAM) |
| Ventaja principal | Existe; enseña heterogeneidad real (el SIGILL de `-march=native` es material didáctico) | Un solo binario, sin heterogeneidad; 256 GB permiten MoE de 70B |
| Riesgo principal | Tres microarquitecturas ⇒ compilar por nodo o `x86-64-v2`; R610 de 2010 sin AVX | Compra íntegra con la escasez DRAM 2026; un solo nodo = sin tolerancia a fallos |
| Qué la decidiría | Servir LLM/RAG **ya**, con lo que hay | Necesitar modelos que no caben en 64 GB y haber presupuesto verificado |

**Hallazgo que desacopla la decisión de la compra:** la **capa de red es idéntica en A y B** (switch dedicado, subred propia, `/etc/hosts`, SSH con llaves, NFS, NTP). La elección pendiente afecta solo a **qué nodo de cómputo/RAM entra**, no a la topología ni a los servicios. Por tanto se puede montar y medir la red sin comprometer la compra, y decidir A/B después con benchmarks en mano.

## Pendientes
- **Elegir entre opción A (Ryzen heterogénea) y opción B (Xeon X99)** cuando estén los benchmarks y el presupuesto verificado. Es la decisión central abierta del proyecto.
- **Preparar el terreno para opciones C, D, …:** cuando aparezcan, la comparación **se muda a `docs/COMPUTO_PARALELO/` como matriz de decisión** (documento vivo) en vez de seguir ampliando esta bitácora — una bitácora registra una sesión, no es el documento de decisión. **Aviso de ejes:** A y B solo difieren en el **nodo** (hardware); ambas son topología **estrella conmutada 1 GbE**. Si las C/D son topologías distintas (malla, anillo, toro, fat-tree, spine-leaf), son un **eje ortogonal** y la matriz necesita dos columnas de criterio separadas: hardware del nodo y topología de interconexión (banda bisección, diámetro, coste de puertos/cableado, y si la carga es all-to-all MPI o paralela independiente).
- **Verificar el inventario real** antes de escribir cifras: RAM real del maestro (3,6 GB medidos vs "16 GB LPDDR4" del `.tex`); R610 **96 vs 192 GB** instaladas; arquitectura y existencia real del GGUF del modelo (`qwen4_35b_q4.gguf` no es un repo oficial conocido; confirmar si es Qwen3-30B-A3B o equivalente y su licencia).
- **Precios fechados y con fuente** para la RAM (la escasez DRAM 2026 es el 45 % del presupuesto) y decisión 2×16 vs 2×32.
- **Benchmarks que hoy no existen:** `osu_latency` y `osu_bw` para latencia/ancho de banda reales de interconexión (el "15 ms/token" del `.tex` es una suposición), y HPL/HPCG o equivalente para GFLOPS medidos por nodo.
- **Red dedicada real:** subred aislada (p. ej. `10.10.10.0/24`) sin gateway, `/etc/hosts` en los cuatro equipos, MTU 9000 si el TP-Link TL-SG108 lo soporta, NTP en todos los nodos.
- **Mantenimiento térmico del ASUS** (pasta + limpieza) antes de que entre en producción; hasta entonces queda fuera del reparto.
- **Decisión de software explícita:** MPI puro (didáctico) vs Slurm (lotes/docencia); y para el LLM, verificar si `ik_llama.cpp` soporta RPC antes de citarlo como opción.
- **Documento maestro consolidado** (LaTeX, importando `PREAMBULO_INFOGRAFIA`): **las dos opciones comparadas**, con inventario medido por nodo, presupuesto fechado y lo no verificado marcado. No se escribe hasta cerrar los pendientes de verificación.
- **Fase 3 (solo si se repite):** directiva + orquestador + script + diagrama ISO 5807 con `execution/generar_diagrama_flujo.py`.
- Sin corregir: `beowulf.md` (se versiona como anexo, decisión 8) y la carta institucional (decisión 5).
