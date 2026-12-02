# AGENTS.md — ELECTRONICA

## 3-Layer Architecture (must follow for every new workflow)

| Layer | Where | What |
|---|---|---|
| **Directives** | `directives/*.yaml` | SOP — *what* to do |
| **Orchestration** | `flujo_*`, `mcp_*` (root) | Decision/validation logic; may serve MCP tools |
| **Execution** | `execution/*.py` | Deterministic script — *how* |

A new workflow must include all three layers; never write just an orchestrator without a directive and execution script.

### Determinism guardrail (alert before executing)

El usuario pidió explícitamente ser alertado cuando una de sus peticiones viole el espíritu determinista del proyecto. Si detectas una de estas violaciones, **DETENTE, alerta al usuario explicando el porqué y propone la alternativa conforme ANTES de ejecutar**:
- Elegir modelo/tier razonando en el chat → ejecutar `execution/enrutador.py` (la decisión es función pura del descriptor).
- Meter lógica de decisión/negocio dentro de prompts o del chat → esa lógica vive en `execution/*.py`.
- Crear un flujo repetible sin sus 3 capas (directiva + orquestador + script).
- Procesar/raspear datos inline en el chat en lugar de un script determinista reutilizable.
- Cambios que rompan reproducibilidad (mismo input → output distinto) o se salten la validación de entradas/salidas y el retry budget (máx 3).

Solo procedas con la petición original si el usuario la confirma tras la alerta (decisión consciente suya); registra la excepción en el log de sesión.

## Configuration

| File | Content |
|---|---|
| `.groq_api_key` | Groq API key. **LEGACY / solo con VPN:** el backend por defecto es `openrouter`. Desde VE sin VPN Groq devuelve 403 (`unsupported_country_region_territory`); la rama `groq` sigue en algunos scripts solo como opción legacy. No es "fallback provider" activo. |
| `.env` | `GOOGLE_API_KEY`, `OPENROUTER_API_KEY`, `OPENROUTER_MAX_TOKENS`, `GITHUB_TOKEN`, `TELEGRAM_BOT_TOKEN`, `HF_TOKEN` (+ otras claves de proveedor: `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GROQ_API_KEY`) |

`opencode.json` loads `instructions: [".agent/*.md"]` — those are your core operating instructions. **This file (`AGENTS.md`) is the authoritative instruction set**; `AGENTS_ES.md` is a Spanish translation that may lag — don't trust it where they differ.

## Know before you act

- **Entrenamiento de IA → SIEMPRE en Google Colab, con TensorFlow.** Esta máquina (Celeron N4020, 2 núcleos @1,1 GHz, 3,63 GB RAM, sin GPU) **no entrena modelos**: la regla es de política, no una medición ("si cabe, lo hago local"). Locales solo: inferencia, prototipos, validación. Antes de lanzar cualquier entrenamiento, ejecutar el canario `docs/COLAB/entorno_colab.ipynb` (Drive montado + TF + GPU computando de verdad). Contexto y evidencia: `Sessions/2026-09-26_capacidad_hardware_pc_ml.md`.
- **FreeCAD vía MCP → viable pero APLAZADO por RAM (no por software):** la arquitectura de `docs/FreeCAD/guia-mcp-freecad.md` es **agnóstica al LLM** (`LLM → cliente MCP → freecad-mcp → XML-RPC 127.0.0.1:9875 → add-on`): el modelo solo aporta el *tool-calling loop*, así que sirve cualquier cliente MCP, no "GPT-6 Astra". `freecad-mcp` (v0.1.25, MIT, 17 tools) existe y está vivo; FreeCAD está en flathub (1.1.4) y `uvx` ya está instalado. **Lo que falta es RAM para la GUI**: 3,63 GB totales y ~787 MB disponibles (medido 2026-10-05 con Chrome abierto) frente a los ~600 MB–1 GB de FreeCAD GUI + OCC; la ruta del artículo *exige* la GUI viva (`get_view` y `execute_code` corren en su hilo). Reanudar solo con hardware más robusto; mientras tanto la ruta **headless** (`freecadcmd`, sin GUI) es la compatible con las 3 capas y sustituye el loop visual por validación geométrica programática. Además: esa nota es un **resumen de un video** (NotebookLM, 13 referencias al mismo video, pasos Windows), no una especificación — la fuente real es la documentación de `neka-nat/freecad-mcp`. Detalle, rutas A/B y trampas de entorno (`elect_env` es Python 3.10 y `freecad-mcp` exige ≥3.12 → va por `uvx`; con flatpak hay que pasar `--freecadcmd`) en `directives/generate_freecad_script.yaml` y `Sessions/2026-10-05_freecad_mcp_proyecto_aplazado.md`.
- **Álgebra de veredictos compartida:** `execution/veredicto_algebra.py` es la única definición de «gana el peor estado, nunca un promedio» y la usan **las dos** auditorías (`flujo_auditar_repo.py` y `flujo_auditar_sistema.py`). No la dupliques en un tercer flujo: dos álgebras divergen en silencio, que es la forma más cara de equivocarse en un módulo cuya única razón de ser es la consistencia.
- **Auditoría de sistema (solo lectura):** `python3 flujo_auditar_sistema.py` mide RAM, intercambio, CPU, servicios y GPU, y emite veredicto + código de salida. Auditar y mantener están separados a propósito: si el que audita purga, un `fallo` y un borrado serían el mismo comando. Purgar sigue en `system_maintenance.yaml` (hoy `Status: planificado`, sin capa 3) y en `flujo_disco.py`. Dos trampas que el flujo ya contiene: un zram lleno es su estado de diseño y **no** es presión de memoria (verdictiza el swap en disco), y `LoadState` distingue *no instalado* de *caído* de *parado*.
- **Auditoría de higiene (compositor):** antes de dar por buena la higiene del repo, ejecutar `python3 flujo_auditar_repo.py`. Reutiliza los verificadores que ya existen (texto, estado, bitácoras, disco, barrera, test_texto, entornos) y añade 7 comprobaciones que nadie hacía (secretos, logs, directivas muertas, capa 3 ausente, peso del índice, untracked, PDF desfasado). **El veredicto es el peor estado, no un promedio**, y `no_verificado` impide el verde: si una dimensión no se pudo medir, la salida es 2. Es de solo lectura, así que corre sin miedo.
- **Interruptor de visibilidad desde Telegram:** `/estado electronica` (solo lectura), `/ocultar electronica` (un paso, no sube contenido), `/publicar electronica` (dry-run con barrera) + `/confirmar electronica <token>` (dos pasos, token HMAC de 900 s). SOP en `directives/visibilidad_repo_telegram.yaml`. **Publicar expone el HISTORIAL completo, no solo HEAD.** Medido 2026-12-02: `git log --all` conserva un `.env` con `GOOGLE_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY` y `GITHUB_TOKEN` reales, añadido en `6333d32`/`98730c8` y borrado en `acdb783`; esas credenciales están públicas desde entonces y hay que rotarlas, porque borrar el fichero no las saca de la historia (solo `filter-repo` lo hace). La barrera lo reporta como **aviso** y no como bloqueo (decisión del usuario 2026-12-02): si se volviera bloqueo, un `.env` histórico impediría publicar para siempre hasta reescribir la historia.
- **Session logs (continuity):** the `Sessions/` folder (repo root) records one `.md` per session, named by topic (`Sessions/<fecha>_<tema>.md`).
  - **At the start of each new session**, before investigating anything, check `Sessions/` for the most recent log matching the topic the user brings up (glob `Sessions/*<tema>*.md`, fallback to the newest file). Read it to recover what was decided/pending — avoid re-investigating from scratch and burning tokens.
  - **Then create** this session's own log in `Sessions/<fecha>_<tema>.md` via `python3 execution/bitacoras.py nueva --tema "<tema>"` (canonical template: Tema/Contexto/Decisiones (usuario)/Actividades/Pendientes; never overwrites), recording date, topic, activities, decisions and pending items, and commit it with the rest of the session's work.
  - **At session close**, run `python3 execution/bitacoras.py check` and fix any missing day-log or empty sections before finishing — the *semantic* context (why decisions were made, what was discarded, user intent) lives ONLY in these bitácoras; without them the next session re-investigates from scratch.
- **State hygiene (freshness):** `run_state*.json` are *derived views* of the append-only `session_log_*.jsonl`; a view can outlive its run (orphan) and poison MCP responses. **At the start of each session** (or before resuming any multi-step flow), run `python3 execution/estado_sesion.py check`; purge confirmed orphans with `... clean` (never touches the immutable logs).
- **Before modifying any `.tex` file**, read `.agent/latex.md` (16 documented LaTeX pitfalls specific to this project)
- **Before modifying scripts that use LangChain or parse LLM JSON**, read `.agent/python.md` (PromptTemplate jinja2 mode, raw strings, trailing commas, balanced-brace JSON extraction)
- **`requirements.txt` contains only `psutil` and `PyYAML`** — real dependencies live in the conda environment; don't trust it as canonical
- **Conda env automático en shells de opencode:** `.opencode/plugins/conda-env.js` (plugin **OpenCode v2**: `Plugin.define({ id: "workspace.conda-env" })` + `ctx.shell.hook("create.before", …)` mutando `event.env`) antepone `elect_env` al PATH y fija `CONDA_PREFIX`/`CONDA_DEFAULT_ENV`/`VIRTUAL_ENV` en toda shell de este workspace — no re-activar ni usar `conda run`; si `CONDA_DEFAULT_ENV` desaparece, revisar ese plugin. El runtime v2 **provee** el módulo `@opencode/plugin`, así que no hace falta `node_modules` local (un `.opencode/package.json` con esa dep solo aporta tipos al editor). OpenCode v2 recarga plugins al guardar el archivo (`/reload` si no)
- **Node vía nvm en shells de opencode:** `.opencode/plugins/nvm-env.js` (plugin **OpenCode v2**: `Plugin.define({ id: "workspace.nvm-env" })` + `ctx.shell.hook("create.before", …)`) antepone `~/.nvm/versions/node/v22.23.1/bin` al PATH en toda shell de este workspace (las shells de opencode no cargan nvm y sin él resuelven `node` al v18 EOL del sistema, que queda intacto como reserva); fallback automático a la mayor versión instalada si la fijada desaparece; el único proyecto Node es `Proyectos/cloudflare-agent` (wrangler 3.x, engines >=16.13). OpenCode v2 recarga plugins al guardar el archivo (`/reload` si no)
- **No linter, type checker, formatter, or CI** is configured — don't waste time running them
- **Run everything from repo root** — imports use relative paths; `mcp_latex_server.py`, `mcp_sistema_server.py` and `execution/compile_latex.py` have `sys.path.append()` but root-level scripts don't need it. The newer MCP servers (`mcp_analizar_server.py`, `mcp_diagnostico_server.py`, `mcp_elaborar_server.py`, `mcp_evaluar_server.py`) resolve their own `project_root` via `os.path.dirname(os.path.abspath(__file__))` and load `.env` from there — they are path-agnostic and can run from anywhere
- **LLM backends desde VE (geo-bloqueo):** Groq y OpenAI directos devuelven 403 (`unsupported_country_region_territory`) — solo funcionan con VPN a nivel máquina. Los backends accesibles sin VPN son **OpenRouter** (texto, `OPENROUTER_API_KEY`) y **Gemini**. `rag_system.py` y `agent_eda.py` ya usan OpenRouter vía `get_chat_openai()` de `execution/llm_client.py`: `rag_system.py` con `google/gemini-2.5-flash`; `agent_eda.py` con `anthropic/claude-opus-5` (netlist) y `google/gemini-2.5-flash` (fallback). **Ningún script usa ya `openai/gpt-oss-20b`** (referencia obsoleta, migrada el 2026-08-15). Reglas: fijar siempre `max_tokens`/`max_output_tokens` (sin él OpenRouter pide 65536 y con saldo bajo devuelve 402; `OPENROUTER_MAX_TOKENS` en `.env`, default 2048, activo 8192); `qwen/qwen3.6-27b` devuelve su razonamiento como `content` (rompe extracción JSON) → no usarlo para salida estructurada
- **Enrutamiento multi-LLM (determinista):** NO elijas el modelo razonando en el chat — construye el descriptor (`--task` del vocabulario controlado, tokens medidos, criticidad, visión) y ejecuta el Enrutador (ver Commands); luego invoca el script con `--api-backend openrouter --modelo <id>`. Fuente única de IDs: `MODEL_TIERS` en `execution/llm_client.py` (flash=`google/gemini-2.5-flash`, deepseek=`deepseek/deepseek-v4.1-flash`, glm=`z-ai/glm-5.2`, opus=`anthropic/claude-opus-5`; Kimi K3 solo por `--modelo-explicito`). Fallback cost-aware ante 429/errores de servicio, máx 3 intentos. Telemetría: `.tmp/routing_log.jsonl`. Política completa: `.agent/enrutamiento.md`, `directives/enrutamiento_llm.yaml`, `docs/ARQUITECTURA_ENRUTAMIENTO_LLM/arquitectura_enrutamiento_llm.md`
- **Motor del asistente opencode (rotativo):** es SOLO la interfaz del orquestador, NO forma parte del routing y NUNCA consume `OPENROUTER_API_KEY`. Las cuotas Free se agotan rápido y el motor puede rotar sin previo aviso, indistintamente entre Free del gateway OpenCode Zen (`opencode/...`) o Free de OpenRouter — verificar el modelo vigente en `/models` en vez de asumirlo. **Facturación en `/models`:** los modelos vía Zen facturan a la cuenta Zen aparte (los Free = $0); los modelos vía proveedor OpenRouter descuentan el saldo de `OPENROUTER_API_KEY`. Los créditos solo se consumen cuando un script de `execution/` llama a `openrouter_chat` (NOTA: `enrutador.py` NO consume — decide 100% local); matriz completa de qué consume y qué no: `.agent/enrutamiento.md` → "Qué consume créditos OpenRouter y qué no". Cambiar el motor no requiere tocar el router

## Integración con Frameworks de Modelos Plugin-based (Cordis, DeepSeek Harness)

Visión general de cómo la arquitectura "todo es plugin" de frameworks como DeepSeek Harness (dsh) y su núcleo Cordis influye en nuestra selección y configuración de modelos dentro de ELECTRONICA:

### 1. Filosofía del Framework Cordis
- **Principio**: "Every part of the product is a plugin" — incluido el adaptador de modelo, el registro de herramientas, el registro de sesiones y el propio bucle del agente.
- **Nucleo sin privilegio**: No hay un núcleo centralizado al que "enganchar"; cualquier componente puede ser reemplazado o recompuesto mediante plugins.
- **Carga layerada**: Bundles → Perfil → Parche en home → Parches de línea de comandos, permitiendo composiciones complejas sin modificar el código base.

### 2. Aplicación a la Selección de Modelos en ELECTRONICA
Aunque nuestro proyecto utiliza un enrutador determinista en `execution/enrutador.py` (no un framework Cordis completo), los principios inspiran nuestras mejores prácticas:

| Concepto Cordis | Aplicación en ELECTRONICA |
|---|---|
| **Modelos como plugins intercambiables** | El enrutador decide el modelo basado en descriptores estructurados (`--task`, `--tokens`, `--critico`), no en criterios probabilísticos en el chat. |
| **Capas de configuración** | Análogo a: default por agente → providers múltiples → selección por sesión. Nuestro `execution/enrutador.py` cubre las capas 1 y 2; la capa 3 es posible mediante ajustes temporales en sesión. |
| **Desacoplamiento de lógica** | Al igual que Cordis separa el agent-loop como un plugin más, nuestro enrutador separa la decisión de modelo de la ejecución del flujo. |
| **Ecosistema de proveedores** | Igual que dsh soporta `llm-deepseek` y `llm-pi-ai` providers, nuestro sistema soporta tiers `flash`, `deepseek`, `glm`, `opus` con fallback cost-aware determinista. |

### 3. Criterios de Selección Extendidos (Integración Profunda)

La tabla seguente combina la política existente con inspiración de DeepSeek Harness:

| Criterio | Política ELECTRONICA | Inspiración Cordis/Harness |
|---|---|---|
| **Volumen de tokens >50K** | `deepseek` (contexto masivo) | Deepseek tier por su contexto nativo de 1M tokens |
| **Tarea crítica (exámenes, producción)** | `opus` | Análogo premium; cambio de modelo sin fork del proyecto |
| **Rutina (parsing, formateo)** | `flash` | Mantener; bajo costo, rápido |
| **JSON estructurado** | Algoritmo `_find_balanced_json` | Igual; el framework Cordis facilitaría plugins de parseo JSON por modelo |
| **Geolocalización (restricciones VE)** | OpenRouter / Gemini | Al igual que dsh evitaGroq/OpenAI sin VPN, nuestro sistema respeta esta restricción |

### 4. Flujo de Trabajo Mejorado
Inspirado en la progresión de dsh, nuestro flujo recomendado es:

1. **Definir descriptor** (`--task`, `--tokens N`, `--critico` true/false)
2. **Ejecutar enrutador** (`python3 execution/enrutador.py <descriptor>`) → JSON `{tier, model, fallback}`
3. **Invocar script** con `--api-backend openrouter --modelo <id>`
4. **Registrar telemetría** en `.tmp/routing_log.jsonl` para afinar umbrales

### 5. Próximas Mejoras para ELECTRONICA
Considerar para futuras iteraciones:
- **Extender `directives/enrutamiento_llm.yaml`** con sección de proveedores adicionales (análogo a `llm-pi-ai.providers` de dsh)
- **Documentar patrón de adaptadores de modelo** en `.agent/python.md` para añadir nuevos proveedores siguiendo el patrón de `execution/llm_client.py`
- **Evaluar arquitectura multi-provider** para simplificar flujos que actualmente requieren cambio manual de modelo
- **Añadir soporte para `--modelo-explicito`** en enrutador para casos de prueba comparativa de tiers

*Nota: Esta sección se inspira en la documentación oficial de DeepSeek Harness (dshdocs.com, deepseekdocs.com) y la filosofía Cordis. No implica adoption completa de dsh, sino selección de principios aplicables a nuestra arquitectura determinista existente.*

## Comparativa: ELECTRONICA vs DeepSeek Harness

A continuación se presenta una tabla comparativa entre nuestro proyecto ELECTRONICA y el framework DeepSeek Harness (dsh), basada en su arquitectura, capacidades y filosofía de diseño:

| Aspecto | ELECTRONICA | DeepSeek Harness (dsh) |
|---|---|---|
| **Propósito Principal** | Espacio de trabajo multidisciplinario: programación, EDA, LaTeX, IoT, blockchain, RAG, sistemas | Framework de agentes de IA de código abierto |
| **Arquitectura Core** | 3 capas deterministas: Directivas → Orquestación → Ejecución scripts Python | Cordis plugin framework con filosofía "todo es plugin" |
| **Selección de Modelo** | Determinística vía `execution/enrutador.py` con descriptores estructurados (`--task`, `--tokens`, `--critico`) | Híbrida: `agent-default-model` por agente + selección en sesión UI; multi-provider via `llm-pi-ai` |
| **Filosofía de Plugins** | Scripts deterministas en `execution/` con responsabilidades únicas; plugins implícitos en directivas YAML | Explicito: "Everything is a plugin" - adaptadores de modelo, bucle de agente, registro de sesiones, herramientas, UI son todos plugins reemplazables |
| **Núcleo Privilegiado** | No aplica (arquitectura layered fija) | Ningún núcleo centralizado; cualquier componente puede ser reemplazado mediante plugins |
| **Carga de Configuración** | Directivas YAML únicas por flujo; `opencode.json` carga `.agent/*.md` | Layered: Bundles → Perfil → Parche home → Parches CLI; plugins npm instalables |
| **Interfaz de Usuario** | Línea de comandos (CLI) centrada; some flujos con servidores MCP FastMCP | UI web local (`http://127.0.0.1:3080`) + modo headless CLI; transición fluida entre ambos |
| **Gestión de Sesiones** | `.tmp/run_state_<run_id>.json` por corrida; logs en `Sessions/` markdown | **Trayectoria (Trajectory)**: append-only event log en `~/.dsh/sessions` con prompts, razonamiento, llamadas a herramientas y resultados; resume/fork/resume soportado nativamente |
| **Modelos Soportados** | Tiers definidos: flash (gemini-2.5-flash), deepseek (deepseek-v4.1-flash), glm (z-ai/glm-5.2), opus (claude-opus-5) | Cualquier modelo OpenAI-compatible via adaptadores; proveedores oficiales (`deepseek-official`), compatibles (`llm-pi-ai`), custom gateways |
| **Ruteo de Decisiones** | 100% determinista en código; mismo descriptor → mismo tier/siempre | Configurable: default por agente overridable en sesión; multi-model en un mismo session posible |
| **Consumo de Créditos** | Matriz documentada: orquestación gratis; scripts `execution/` consumen vía `openrouter_chat` | No especificado en documentación básica; dependería de proveedores configurados |
| **Estado Actual** | Producción estable; workflows definidos y documentados | Developer Preview (`0.1.0-rc.x`, aug 2026); cambios breaking possible |
| **Ecosistema** | Directivas propias + scripts Python especializados | +367 plugins npm (agosto 2026); 1,179+ en directorio; MCP bridges, visión, OCR, memory trackers, Git helpers |
| **Geolocalización** | Restricciones VE: OpenRouter/Gemini; Groq/OpenAI requieren VPN | No especificado explícitamente en docs consultadas |
| **JSON Estructurado** | Algoritmo `_find_balanced_json` para parseo robusto | No especificado; arquitectura plugin facilitaría implementación |
| **Long-term Vision** | Mejorar arquitectura determinista existente; añadir capacidades plugin inspiradas en estándares del sector | Madurar framework Cordis; estabilizar API; crecer ecosistema plugins |

### Puntos en Común

1. **Arquitectura basada en plugins/extensibilidad**: Ambos diseños priorizan la capacidad de extender y reemplazar componentes sin reescribir el núcleo.
2. **Separación de preocupaciones**: Lógica de negocio vs. ejecución técnica.
3. **Enfoque en determinismo**: ELECTRONICA lo hace explícito en el enrutador; DeepSeek Harness lo permite mediante arquitectura plugin pero en preview.
4. **Integración con LLM**: Ambos trabajan con modelos de lenguaje (ya sea vía OpenRouter, APIs directas o adaptadores).
5. **Documentación orientada al flujo de trabajo**: Importancia de SOP y documentación del flujo.

### Diferencias Clave

1. **Madurez**: ELECTRONICA es un proyecto consolidado con workflows definidos; DeepSeek Harness es preview (lanzado aug 2026).
2. **Enfoque de modelo**: ELECTRONICA tiene tiers deterministas codificados; DeepSeek Harness soporta cualquier modelo OpenAI-compatible mediante plugins.
3. **Interfaz**: ELECTRONICA es CLI-first; DeepSeek Harness tiene UI web como interfaz principal con CLI headless opción.
4. **Gestión de sesiones**: DeepSeek Harness tiene sistema de trayectoria advance; ELECTRONICA usa state JSON por flujo.
5. **Ecosistema de terceros**: DeepSeek Harness tiene ecosistema de plugins npm activo; ELECTRONICA tiene directivas YAML y scripts Python propios.

**Nota**: Esta comparativa extrae principios de la filosofía "todo es plugin" de DeepSeek Harness y Cordis, aplicándolos a nuestro contexto determinista. No implica adopción de dsh, sino identificación de patrones aplicables a mejoras futuras en ELECTRONICA.

## Commands

**Tests:** `python test_generator.py` (EDA JSON, zero external deps) · `python3 execution/test_barrera_disco.py` (barrera anti-borrado del flujo de disco; debe dar 0 fallos) · `python3 execution/test_monitor_saldo.py` (saldo desde `/api/v1/credits`, sin constantes fijas, alerta solo bajo umbral; 13 aserciones, sin red) · `python3 execution/test_auditar_repo.py` (álgebra de veredicto e interpretes de la auditoría; 175 aserciones) · `python3 execution/test_auditar_sistema.py` (umbrales en el borde, zram ≠ presión, servicios en tres estados, capa 3 sin veredictos; 102 aserciones) · `python3 execution/test_evaluar_rubrica.py` (nota determinista: escala, rúbrica como fuente de verdad, fixture verificable; 182 aserciones) · `python3 execution/test_verificar_texto.py` (detector de prosa) · `python3 execution/test_inspeccionar_entrega.py` (el JSON del modelo no es un esquema: 41 aserciones) · `python3 execution/test_generar_material_curso.py` (descriptor de curso: validación que falla antes de compilar, rúbrica como dato, LaTeX crudo sin Unicode, que un curso de física no herede el vocabulario de ciberseguridad, que la matemática en la prosa sobreviva al escape, y que los tres `curso.yaml` reales no lleven enunciados, más la cobertura exacta de la evaluación teórica por grupo; 124 aserciones) · `python3 execution/test_ocr_pdf_escaneado.py` (funciones puras del OCR de escaneos: rangos de páginas, loteo, marcas de la respuesta, aceptabilidad de una página y retry budget máx 3; sin red; 34 aserciones) · `python3 execution/test_generar_practicas_desde_ocr.py` (OCR → 8 prácticas: cabeceras irregulares con/sin tilde y en negrita, cinco secciones por práctica, marcadores `[FIGURA]` inline, `[ILEGIBLE]` y `[TABLA:]` convertidos sin fugas, leyenda `TABLA N` centrada al pie, display math `\[...\]` preservado, validador consciente de display math, rangos, determinismo y numeración/inyección `pNN_fNN` con el manifest de TikZ; sin red ni compilación; 87 aserciones) · `python3 execution/test_generar_figuras_tikz.py` (funciones puras del generador de figuras: extracción de descriptores con la numeración canónica, parseo de bloques `<<<FIGURA:id>>>` con IDs ausentes/repetidos/inesperados, rechazo de claves inventadas y entornos desbalanceados, armado del prompt por lote y caché atómica/reanudable del manifest; sin red ni compilación; 30 aserciones) · `python3 execution/test_md_a_html.py` (conversor Markdown→HTML de cuestionarios: clave cruzada contra la fuente, bloqueo al primer clic, módulo de datos obligatorio, botón de entrega solo con `entrega_url`, que la variante alumno no lleve la clave, y las justificaciones de evidencia (marcador, `justificacion_items` validado contra las preguntas, cruce fuente/respuestas y textarea con mínimo), y el borrador local del examen remoto (aviso de material solo con `entrega_url`, huella del cuestionario que invalida un borrador tras re-barajar, caducidad 24 h y registro de entrega sin respuestas), y `justificacion_evidencia` (ítems exentos del detector de copias, sin cambiar la huella); 179 aserciones) · `python3 execution/test_publicar_cuestionario.py` (barrera anti-fuga al publicar en GitHub Pages: solo `*_alumno.html`, rechazo de `const CLAVE`/`**Answer:**`/`Modo docente`, índice sin docente, payload byte a byte reproducible, interruptor de visibilidad por API REST; 36 aserciones) · `python3 execution/test_desplegar_worker.py` (resolución del token de resultados del Worker: `GITHUB_TOKEN_RESULTADOS_<ENTORNO>` gana al genérico, un token propio en blanco no cuenta, el `GITHUB_TOKEN` general nunca se usa, y `main()` pasa `args.env` — un token del curso equivocado despliega en verde y solo falla en la primera entrega; 13 aserciones, sin red) · `python3 execution/test_publicar_material_sara.py` (barrera de publicación del sitio de Sara: origen único `SARA/`, sin symlinks ni recursos externos ni enlaces rotos, absolutos o que escapen de la raíz, la fuente YAML no viaja, payload determinista y sitio real sin el nombre de Sara; 29 aserciones) · `python3 execution/test_descargar_resultados.py` (acta de entregas: normalización idéntica a la del Worker, nota recalculada con la clave vigente, cédula/grupo de la ruta contra los del contenido, cobertura frente a la nómina, justificaciones (falta/copiada), la exención de los ítems de `justificacion_evidencia`, columnas del LaTeX coherentes y el token de lectura derivado del repo (`...-lab2` → `_LAB2`, regla compartida con el despliegue); 109 aserciones, sin red) · `python3 execution/test_fusionar_actas.py` (fusión de actas regular+recuperación: unión por cédula normalizada con la regla del Worker, conflicto de cédula = código 3, cabeceras distintas se rechazan, salida solo en rutas ignoradas por git y la invariante `filas == regular + recuperación`; 23 aserciones) · `python3 execution/test_acta_semana.py` (acta consolidada por semana: unión por cédula normalizada, cédula repetida = código 3, orden estable, faltantes desde la nómina y no desde las entregas, fecha del último envío, 7 columnas por fila del LaTeX y que la caja «A revisar a mano» traiga el motivo de cada fila y que el pie no remita a una caja inexistente; sin red ni pdflatex; 54 aserciones) · `python3 execution/test_dividir_cuestionario.py` (divisor del canónico en fuente + respuestas: la fuente nunca lleva `**Answer:**`/`**Hint:**`, el hermano conserva el canónico íntegro, la ida y vuelta reproduce la clave, normaliza la puntuación de ancho completo que rompe `verificar_texto.py`, un canónico roto falla antes de escribir, que `justificacion_items`, `justificacion_evidencia` y la instrucción sobrevivan a la división; 59 aserciones) · `python3 execution/test_barajar_cuestionario.py` (barajado determinista: misma semilla → mismo texto, nunca cambia enunciado/multiconjunto de opciones/texto de la respuesta/justificación, remapea las viñetas `- X ✓`, y detecta claves degeneradas; 38 aserciones) · `python3 execution/test_visibilidad_repo.py` (barrera pura del interruptor de visibilidad: bloquea con secreto trackeado o medición no verificada, avisa sin bloquear por secretos latentes/cédulas/histórico, recorta la muestra y nunca devuelve el valor de un secreto; 48 aserciones, sin red) · `python3 execution/test_flujo_visibilidad_repo.py` (capa 2 del interruptor: validación de la directiva, lista blanca de repos case-insensitive y sin prefijos, resolución sin inventar owner/repo, y que el YAML y `telegram_publicar.REPOS` declaren lo mismo; 32 aserciones, sin red) · `python3 execution/test_telegram_publicar.py` (parser de Telegram: vocabulario cerrado, token HMAC que no cruza de `s02`/`s03` a `electronica`, `/estado` solo para repos, argv sin shell y resúmenes que no ofrecen token cuando la barrera bloquea; 47 pruebas, sin red) · `cd Proyectos/cuestionarios-worker && npm test` (lógica pura del Worker: validación, calificación, ruta y contenido del archivo archivado, ventana horaria, nómina de inscritos, justificaciones y cuerpo de 16 KiB; 32 pruebas `node --test`)

**Auditoría de higiene:** `python3 flujo_auditar_repo.py [--dimension N] [--json] [--rapido]` — 14 dimensiones (7 nuevas + 7 reutilizadas); el veredicto global es el **peor** estado, no un promedio. Salida: `0` limpio/con avisos · `1` con fallos · `2` sin verificar (nunca verde, y **reservado** para eso: un flag mal escrito devuelve `3`, no `2`) · `3` uso incorrecto. `--dimension` es repetible; `--solo A,B` es su alias de lista. `--rapido` omite texto/barrera/test_texto y **no equivale a la pasada completa**. Es de **solo lectura**: no borra, no toca el índice de git ni reescribe historia; escribe solo sus tres salidas en `.tmp/`.

**Coste medido (2026-10-05, Celeron N4020 2 núcleos, carga ~6 de `opencode`+Chrome):** pasada completa **140,2 s**, `--rapido` **120,3 s** — `--rapido` ahorra solo **19,9 s (14 %)**, porque **`disco` (~90 s, 64 % del total) nunca se omite**: el flag ya no compra tiempo, solo calla tres dimensiones. Reparto: disco 89,7 · entornos 13,1 · directivas 11,1 · texto 9,6 · secretos 5,6 · test_texto 4,0 · pdf_stale 3,1 · barrera 2,7 · estado_sesion 0,2 · logs 0,09 · peso_git 0,11 · bitácoras 0,10 · untracked 0,03 · capas 0,04.
> Las cifras de la doc anterior (43,5 s → 24,6 s, `--rapido` omitiendo el 36,6 %) **quedan obsoletas**: son de 2026-09-27, con un repo mucho más pequeño (750 ficheros escaneados, 68 bitácoras, 455 logs) y sin carga. No comparen timings entre sesiones sin mirar condiciones y tamaño del repo: el desglose por dimensión es la cifra comparable, no el total.
>
> **`logs` bajó de 66,3 s a 0,17 s** (≈390×) al dejar de lanzar un intérprete por log: pedía `sesion_log.py integrity --run <id>` en subproceso, y con 453 logs eso eran 453 arranques (0,14 s cada uno). Ahora el compositor importa `execution/sesion_log.py` **por ruta** desde `__file__` y llama a `verificar_cadena(ruta)` en el mismo proceso; la regla de la cadena sigue viviendo **una sola vez**, en `sesion_log.py`, y el CLI `integrity` es solo su envoltura (`execution/auditar_repo.py:comprobar_logs_append_only`).

**Investigación web:** `python3 flujo_research_topic.py --tema "<tema>" [--output DIR] [--max-results N] [--max-pages N] [--modelo <tier|ID>] [--no-llm] [--dry-run] [--no-alert]` (busca en DuckDuckGo sin API key vía `execution/web_search.py` — curl_cffi impersona TLS, `requests` plano recibe 202/decoy —, raspa las fuentes con `execution/scrape_single_site.py` y sintetiza el informe markdown en `docs/INVESTIGACIONES/<slug>.md` con `execution/process_search_results.py`; el modelo lo decide `execution/enrutador.py --task destilacion` (regla pura), `--no-llm` evita créditos OpenRouter y degrada a corpus bruto). Dependencias nuevas del entorno: `curl_cffi`, `beautifulsoup4` (esta última también la necesitaba `scrape_single_site.py`, que fallaba al importar). SOP: `directives/research_topic.yaml`

**RAG:** `python rag_system.py` (chat), `python rag_system.py --update` (rebuild vectors) — LLM vía OpenRouter (`google/gemini-2.5-flash`, `OPENROUTER_API_KEY`)

**Inspección de entregas escaneadas:** `python3 execution/inspeccionar_entrega.py --pdf <entrega.pdf> [--dpi 150] [--json]` (inventario visual de una entrega escaneada: ¿trae enunciado o son solo respuestas?; NO evalúa. Necesario porque un escaneo no tiene texto y `evaluar_examen.py` no tiene campo para el enunciado aparte: si la entrega no lo trae, el modelo corrige a ciegas y eso no se ve leyendo el PDF. SOP en `directives/inspeccionar_entrega.yaml`)

**LaTeX repair:** `python fix_latex.py <file.tex>` (extracts math commands from `\text{}`)

**Saldo OpenRouter:** `python execution/monitor_saldo_openrouter.py` (chequeo puntual), `--watch [--interval N]` (bucle en background, log en `.tmp/saldo_openrouter.log`; alerta audible cerca del auto top-up de $5, que OpenRouter dispara cuando el saldo baja de $3)

**Enrutador LLM:** `python3 execution/enrutador.py --task <tipo> [--tokens N | --archivos f1 f2] [--critico] [--vision] [--modelo-explicito <id>]` → JSON `{tier, model, fallback}`; decisión determinista (tipos de tarea válidos y reglas en `.agent/enrutamiento.md`)

### Orchestrator flows
```
flujo_evaluar_examen.py    --pdf <file.pdf> [--rubrica <yaml>] [--tipo examen|laboratorio]
flujo_analizar_imagen.py   "glob|file1,file2" [--prompt "..."]
flujo_elaborar_examen.py   --tema "Semana 4: Condensadores" --output examenes/
flujo_elaborar_ejercicios.py --tema "Semana 8: BJT" --path ejercicios/BJT
flujo_disenar_curso.py     --curso cursos/<NOMBRE>/curso.yaml [--salida DIR] [--solo silabo,plan_semanal,guia,practicas,controles,teoricas,final,rubrica,laboratorio,readme] [--banco YAML] [--variante N] [--permitir-comprometida] [--grupo N] [--sin-compilar] [--json] [--no-alert]   (genera todo el material del curso desde el descriptor YAML: sílabo, plan semanal, guía, prácticas, controles, evaluaciones teóricas por grupo, evaluación final, rúbrica, laboratorio y README; validación que falla antes de compilar, LaTeX crudo validado con _validar_matematica y enunciados inyectados desde el banco privado con `--variante`; SOP en directives/disenar_curso.yaml v1.3)
flujo_asignar_tareas.py    --curso cursos/<NOMBRE>/curso.yaml --fase N [--salida DIR] [--sin-compilar] [--json] [--no-alert]   (asigna las tareas de una fase del curso por grupo de forma determinista desde el descriptor; SOP en directives/asignar_tareas_curso.yaml)
flujo_instrucciones_semana.py --curso cursos/<NOMBRE>/curso.yaml --semana N [--grupo N | --cierre] [--salida DIR] [--sin-compilar] [--json] [--no-alert]   (instrucciones paso a paso de una semana para todo el curso: antes de la sesión, objetivo, contenidos, procedimiento, rol de cada grupo, entrega, rúbrica y checklist; sale en docs/semana_NN.{tex,pdf}; con --grupo N emite el ejemplo de trabajo de ese grupo en docs/grupo_N_NN.{tex,pdf} desde semana.ejemplos; con --cierre emite el ejemplo único e individual de la semana de cierre (entrada ejemplos con grupo: 0) en docs/cierre_NN.{tex,pdf}, mutuamente excluyente con --grupo; SOP en directives/instrucciones_semana_curso.yaml)
flujo_registrar_resultado.py --curso cursos/<NOMBRE>/curso.yaml --semana N --grupo N --nota N [--documento informe.pdf] [--no-fiable] [--observaciones "..."] [--fecha ISO] [--reemplazar] [--salida DIR] [--json] [--no-alert]   (archiva la entrega corregida en <curso>/evaluaciones/resultados/semana_NN/grupo_N/ y anota la fila en actas.csv; el rol sale de la rotación del descriptor, la nota se valida 0..10 y semana+grupo duplicado se rechaza salvo --reemplazar; la carpeta es local: .gitignore excluye resultados/** salvo el README; SOP en directives/registrar_resultado_curso.yaml)
flujo_libro_a_skill.py      --pdf <libro.pdf> [--tema ...] [--nombre <name>] [--dry-run]
flujo_repo_a_skill.py       --repo <url-github|ruta-local> [--tema ...] [--nombre <name>] [--dry-run] [--incluir glob...] [--excluir glob...]
flujo_imagen_a_kicad.py    circuito.png
flujo_diagnostico.py
flujo_curar_dataset.py     [--min-quality 0.7] [--split 80-10-10] [--dry-run] [--no-alert]
flujo_empaquetar_dataset.py [--format parquet|jsonl] [--license <lic>] [--pack] [--no-alert]
flujo_publicar_hf.py        <dataset> [--repo <id>] [--private] [--dry-run] [--no-alert]
flujo_ruview_rescue.py      (UDP listener :5005 — datos CSI/acelerómetro; config en directives/ruview_rescue.yaml)
flujo_telegram.py           (Telegram gateway polling — config en directives/telegram_gateway.yaml)
flujo_consultar_docs.py     <tech> [--topic ...] [--url ...] [--max-chars N]
flujo_ocr_pdf.py            --pdf <escaneo.pdf> [--salida DIR] [--paginas 1-56] [--lote 4] [--ancho 1400] [--modelo gemini-2.5-flash] [--check] [--dry-run] [--forzar] [--sin-reanudar] [--no-alert]   (transcribe un PDF sin capa de texto con visión de Gemini, en lotes y con caché reanudable por página; --check y --dry-run no llaman a la API; cuota free de Gemini, no créditos OpenRouter; SOP en directives/ocr_pdf_escaneado.yaml)
flujo_ocr_a_practicas.py    [--ocr MD] [--salida DIR] [--practicas 1-8] [--sin-compilar] [--check] [--dry-run] [--no-alert]   (convierte el markdown del OCR de practicas.pdf en las 8 prácticas LaTeX/PDF de Lab II: mismo markdown → mismos .tex (mismo hash); el markdown es fuente de verdad del contenido por decisión del usuario 2026-11-21, superior a los .tex derivados de curso.yaml para P1-P8; [FIGURA]/[ILEGIBLE] → cajas, display math \[...\] preservado, 0 líneas `!` en el log; sin red ni coste de API; SOP en directives/ocr_a_practicas.yaml, diagrama en docs/AGENTE_IA/ocr_a_practicas_flujo.pdf)
flujo_dibujar_figuras_tikz.py [--ocr MD] [--salida-figuras DIR] [--salida-practicas DIR] [--practicas 1-8] [--modelo-explicito ID] [--limite N] [--forzar] [--check] [--dry-run] [--no-alert]   (dibuja las 34 [FIGURA] del OCR en TikZ/circuitikz y regenera P1-P8 con los dibujos inyectados: el modelo lo decide execution/enrutador.py --task diseño --archivos OCR --critico, no el chat; cada bloque se compila aislado y solo entra al manifest si da 0 líneas `!`; caché reanudable en .tmp/figuras_tikz/figuras.json —con manifest presente NO hay llamadas a la API; SÍ consume créditos OpenRouter la primera vez; SOP en directives/dibujar_figuras_tikz.yaml, diagrama en docs/AGENTE_IA/dibujar_figuras_tikz_flujo.pdf)
flujo_research_topic.py     --tema "<tema>" [--output DIR] [--max-results N] [--max-pages N] [--modelo <tier|ID>] [--no-llm] [--no-alert]   (investiga un tema en la web y guarda el informe en docs/INVESTIGACIONES/; buscador determinista DDG vía curl_cffi + síntesis LLM con tier por enrutador; SOP en directives/research_topic.yaml)
flujo_sync_faq_flujo.py     [--watch] [--force] [--no-llm] [--critico] (auto-sincroniza faq_higiene_estado_sesion.md → flujo.{tex,pdf} por hash; SOP en directives/sync_faq_a_flujo.yaml)
flujo_motor_fallback.py      [check|switch|estado|watch|pasivo] [--modelo <vigente>] [--confirmaciones N] [--auto-restart/--no-relaunch] [--pasivo]   (failover del motor: sonda determinista de la cuota free en execution/verificar_cuota_motor.py, conmutación atómica vía execution/aplicar_switch_modelo.py switch, auto-restore al recuperar; SOP en directives/motor_fallback.yaml)
flujo_disco.py               [--tier seguro|recargable|pesado|todos] [--umbral 90] [--only ids] [--check] [--dry-run] [--yes] [--watch --interval N] [--profundo] [--no-alert]   (mantenimiento de disco: medir → decidir por regla pura → purgar solo la whitelist de execution/catalogo_disco.py → verificar; sin `--yes` NUNCA borra, sin sudo, sin autoescalar de tier; SOP en directives/mantenimiento_disco.yaml)
flujo_auditar_sistema.py     [--dimension NOMBRE] [--solo A,B] [--json] [--umbrales]   (auditoría de RAM, CPU, servicios y GPU: emite VEREDICTO y código de salida, que es lo que `flujo_diagnostico.py` no hacía; 5 dimensiones con umbrales explícitos e impresos en el informe; zram lleno NO es presión (verdictiza el swap en disco) y `not-found`/`failed`/`inactive` son tres estados distintos; solo lectura, sin sudo, no purga; SOP en directives/auditar_sistema.yaml, diagrama en docs/AGENTE_IA/auditar_sistema_flujo.pdf)
flujo_auditar_repo.py        [--dimension NOMBRE] [--solo A,B] [--json] [--rapido]   (auditoría de higiene integral: 14 dimensiones, 7 nuevas + 7 reutilizadas, y el veredicto global es el PEOR estado, nunca un promedio; `--rapido` omite texto/barrera/test_texto y no equivale a la pasada completa; solo lectura, escribe únicamente en `.tmp/`; SOP en directives/auditar_repo.yaml, diagrama en docs/AGENTE_IA/auditar_repo_flujo.pdf)
flujo_visibilidad_repo.py   --accion estado|preparar|publicar|ocultar [--repo owner/nombre] [--directiva YAML] [--check] [--json] [--no-alert]   (interruptor de visibilidad public↔private del repo, accionable desde Telegram con `/estado|/publicar|/confirmar|/ocultar electronica`: `ocultar` es un paso y no sube contenido, `publicar` exige dry-run con barrera determinista —secretos trackeados, cédulas, histórico— y token HMAC de 900 s; el veredicto es la función pura `execution/visibilidad_repo.py::evaluar_barrera` y el cambio lo hace `execution/publicar_github.py::cambiar_visibilidad`, con relectura para verificar; solo cambia visibilidad si la acción lo pide; SOP en directives/visibilidad_repo_telegram.yaml, diagrama en docs/AGENTE_IA/visibilidad_repo_flujo.pdf)
flujo_evaluacion_web.py     --fuente <cuestionario.md> [--salida DIR] [--variantes alumno,docente] [--respuestas MD] [--check] [--json]   (convierte un cuestionario Markdown en HTML autocontenido sin CDN: variante alumno sin clave, con datos obligatorios y bloqueo al primer clic; variante docente con clave y corrección; la clave sale del archivo hermano `_respuestas.md` validado contra la fuente; SOP en directives/evaluacion_web.yaml)
flujo_publicar_cuestionario.py [--web-dir DIR] [--repo owner/nombre] [--push] [--visibilidad public|private] [--dry-run] [--json]   (publica SOLO `*_alumno.html` en un repo público aparte servido por GitHub Pages, con índice propio y barrera anti-fuga de la clave; `--visibilidad private` deja la URL en 404 hasta el día del examen —Pages no sirve repos privados— y `public` la devuelve re-habilitando Pages; SOP en directives/publicar_cuestionario.yaml)
flujo_publicar_material_sara.py [--origen SARA] [--repo owner/nombre] [--push] [--visibilidad public|private] [--dry-run] [--json]   (publica el sitio generado en `SARA/` en un repo público aparte servido por GitHub Pages: solo `.html`, con todos los `href` verificados contra el payload, sin symlinks ni recursos externos ni la fuente YAML privada, y con marca neutra sin el nombre de Sara; la mecánica git/Pages —commit fijo, push --force, visibilidad por API REST— vive una sola vez en `execution/publicar_github.py`, que también usa el publicador de cuestionarios; SOP en directives/publicar_material_sara.yaml)
flujo_desplegar_worker_cuestionarios.py [--fuente MD] [--env <grupo>] [--nomina CSV] [--inicio ISO] [--fin ISO] [--min-justificacion N] [--check] [--actualizar-fuente] [--json]   (despliega en Cloudflare el Worker que recibe las entregas, las califica con la clave del lado del servidor y las archiva en un repo privado; fija CLAVE_JSON/GITHUB_TOKEN/CEDULAS/ITEMS_JUSTIFICACION/VENTANA_INICIO/VENTANA_FIN/MIN_JUSTIFICACION como secretos —la nómina va como secreto porque wrangler.jsonc es público— y escribe `entrega_url:` en la fuente; un Worker por grupo vía `env.<grupo>` de wrangler —base = ROL ROJO; `--env azul`, `--env purpura` y `--env legal`— y el flujo se niega a desplegar si el `CUESTIONARIO_ID` del entorno no es el de la fuente; SOP en directives/entregar_respuestas_worker.yaml)
flujo_acta_cuestionario.py  [--fuente MD] [--lista nomina.csv] [--repo owner/nombre] [--sin-pdf] [--json] · o bien --consolidar --semana N [--listas-dir .tmp] [--salida-dir DIR] [--curso NOMBRE]   (descarga las entregas del repo privado y arma el acta CSV+PDF: nota recalculada con la clave vigente, quién no entregó y filas `revisar`; solo escribe en rutas ignoradas por git; con `--consolidar` une los `acta_*.csv` de la semana en un único `SEMANA_NN/acta_semana_NN.{tex,pdf}` con tabla de 7 columnas y faltantes de toda la semana; SOP en directives/acta_cuestionario.yaml)
flujo_fusionar_actas.py     --acta <regular.csv> --recuperacion <recup.csv> [--recuperacion ...] [--lista nomina.tsv] [--salida .tmp/acta_fusionada.csv] [--json] [--no-alert]   (une el acta del examen regular con las de recuperación por cédula normalizada con la regla del Worker, añade la columna `origen`, falla con código 3 si una cédula está en las dos actas, y verifica `filas == regular + recuperación`; SOP en directives/fusionar_actas.yaml)
```

### MCP servers (`mcp_*_server.py`, FastMCP)
```
mcp_analizar_server.py     Circuit Vision Server   → flujo_analizar_imagen (directives/analizar_imagen_mcp.yaml)
mcp_diagnostico_server.py  System Diagnostic      → flujo_diagnostico     (directives/diagnostico_mcp.yaml)
mcp_elaborar_server.py     Examen Elaborator      → flujo_elaborar_examen (directives/elaborar_examen_mcp.yaml)
mcp_evaluar_server.py      Examen Evaluator       → flujo_evaluar_examen  (directives/evaluar_examen_mcp.yaml)
mcp_latex_server.py        LaTeX Compiler         → compile_latex.py      (directives/latex_mcp_server.yaml)
mcp_sistema_server.py      System Control         → system_control.py     (directives/sistema_mcp.yaml)
mcp_docs_server.py         Docs Reference Server  → flujo_consultar_docs  (directives/consultar_docs_mcp.yaml)
```

### System services
```
sudo ./manage_bot.sh       — Telegram gateway (telegram_gateway.service)
sudo ./manage_waydroid.sh  — Waydroid Android container
```

## Output conventions

- Intermediate JSON lives in `.tmp/` (e.g., `.tmp/analisis_*.json`)
- `.tmp/run_state_<run_id>.json` tracks multi-step flow progress (step, exit code, timestamp). The `run_id` is in the FILENAME, so two concurrent runs never fight over one file; the definition of the name, the atomic write and the `run_id` validation live once in `execution/run_state.py` (never reimplement them per flow). An orchestrator (an MCP server) pins the `run_id` of the run it launches via `ELECTRONICA_RUN_ID`
- Datasets de entrenamiento LLM: raw capture en `datasets/*.jsonl` (`execution/data_capture.py`, pasivo, gitignored); curado/particionado en `datasets/curated/` (`execution/curar_datasets.py` o `flujo_curar_dataset.py`); paquetes HF (Parquet+LICENSE+README) en `datasets/paquetes/` (`execution/empaquetar_dataset.py` o `flujo_empaquetar_dataset.py`); publicación HF Hub (`execution/publicar_hf.py` o `flujo_publicar_hf.py`, requiere `HF_TOKEN` en `.env`)
- LaTeX deliverables go to `docs/` or `cursos/` under their topic directories
- LaTeX build artifacts go to `.tmp/latex_build/` (auto-cleaned by `compile_latex.py`)
- **Mantenimiento de disco (barrera anti-borrado):** lo único que el flujo puede borrar está en la whitelist `CATALOGO` de `execution/catalogo_disco.py`; `validar_destino()` es la función que decide, con 4 barreras (raíz permitida, no protegido, sin symlink, dentro del catálogo) que se revalidan **por entrada**, no solo por target. Antes de añadir o editar un target, correr `python3 execution/test_barrera_disco.py` (debe dar 0 fallos). Estructural: `.git`, `Sessions`, `docs`, `cursos`, `Proyectos`, `directives`, `execution`, `chroma_db`, `datasets`, `.env*`, `db_state.json`, `~/.platformio`, `~/.npm-global` (contiene `platformio-mcp`), `~/.config/opencode` y `~/.local/share/opencode/opencode.db*` son intocables; `~/.local/share/Trash` sí es purgable solo tras la guarda de antigüedad. Nunca `sudo`, nunca autoescalar de tier.
- **Diagramas de flujo (convención):** todo flujo grande del repo (flujo_*, mcp_* con sus 3 capas: directiva + orquestador + script) entregado al usuario debe incluir un diagrama de flujo ISO 5807 estilo infográfico en `docs/<tema>/<proceso>_flujo.{tex,pdf}`, generado de forma determinista con `execution/generar_diagrama_flujo.py` a partir de un descriptor JSON (`--descriptor .tmp/descriptor_<proceso>.json --output docs/<tema>/<proceso>_flujo`). El descriptor modela nodos (terminador/proceso/decisión/almacenamiento/entrada-salida/documento/nota) y conexiones con col/fila (tronco en col 0, ramas a la derecha). **Convención de render (patrón `docs/AGENTE_IA/faq_higiene_estado_sesion_flujo.tex`):** cada símbolo muestra SOLO su etiqueta (T/P/D/E/A/N + número, = id del nodo) y las conexiones llevan rótulos cortos Siempre Sí/No; el significado completo vive en la tabla *Leyenda de etiquetas* (Etiqueta | Significado) bajo cada diagrama. SOP: `directives/diagrama_flujo.yaml`. Proceso enorme → dividir en secciones del descriptor (una por página).

## Git quirks

- `chroma_db/` excluded (exceeds GitHub 100 MB) — `git rm -r --cached chroma_db/` if accidentally tracked
- `examen*` pinned in `.gitignore` — exam PDFs/`.tex` starting with `examen` are never committed; likewise raw datasets (`datasets/`) and router telemetry (`.tmp/routing_log.jsonl`)
- **Exámenes de curso fuera del repo:** `cursos/*/evaluaciones/*.{tex,pdf}` están en `.gitignore` — el repo es **público** y un alumno con el enlace vería el control antes de rendirlo. La rúbrica (`rubrica_practica.yaml`) y `resultados/README.md` sí se publican (criterio, no prueba; los binarios se regeneran con `flujo_disenar_curso.py`). Se purgaron del historial con `git filter-repo --invert-paths --path-glob 'cursos/*/evaluaciones/*.pdf' --path-glob 'cursos/*/evaluaciones/*.tex'` (2026-11-08), lo que reescribió todos los commits desde `2ed963bd` (ciberseguridad 10 semanas) y obligó a `push --force`; quien ya hubiera clonado conserva los PDF
- **Enunciados de los controles: banco privado (v1.2).** El descriptor es público, así que `controles[].preguntas[]` solo declara la posición (`puntaje` y, opcionalmente, `tema`); los textos viven en `cursos/*/evaluaciones/banco_preguntas.yaml`, **ignorado por git**, y se inyectan al generar con `--variante N`. Sin `--variante`, el generador exige una única variante `utilizable`; `borrador` nunca se aplica y `comprometida` (la 1 de cada curso, publicada antes de la migración) exige `--permitir-comprometida`. Un `enunciado` en el `curso.yaml` es una fuga: `validar()` devuelve código 3. Migrador idempotente: `python3 execution/migrar_preguntas_a_banco.py --curso <yaml> [--dry-run]`; verifica que el descriptor migrado + la variante recomponen los controles originales antes de escribir. Detalle del esquema en `directives/disenar_curso.yaml` → `banco_preguntas`
- **Evaluación teórica por grupo (v1.3):** si el descriptor declara `evaluacion.teorica_semanas`, el artefacto `teoricas` emite **una prueba por semana y por grupo** sobre el trabajo que ese grupo reportó en su repositorio (30 min, individual con el repo abierto, 4 preguntas que suman la escala). El calendario es público; los enunciados viven en la sección `teoricas` del mismo banco privado, con cobertura **exacta** (semanas × grupos, un faltante o un sobrante = código 6) y cada par debe tener `semanas[].ejemplos` con `entregable`. El rol se deriva de la misma rotación que `grupo_<N>_<semana>` y la rúbrica (`evaluaciones/rubrica_teorica.yaml`, pesos que suman 10) **sí es pública** porque es criterio, no prueba; la consume `evaluar_examen.py`. `--grupo N` emite solo las de ese grupo. Detalle en `directives/disenar_curso.yaml` → `evaluacion_teorica_grupo`
- `db_state.json` is tracked (not auto-generated in the CI sense, but it's the RAG state file — be careful modifying)
- Repo update flow: `./update_repo.sh [-m "msg"] [--push] [--dry-run]` (commit+pull+push, per `directives/git_update.yaml`) or `./git-update.sh` (shortcut: WIP commit + pull + push)
- **`update_repo.sh` hace `pull --rebase` ANTES del commit**, así que con cambios sin marcar falla con `no se puede pull con rebase: Tienes cambios sin marcar` y no llega a commitear. Con el árbol limpio no hay problema; si hay trabajo pendiente, verificar primero la divergencia (`git fetch && git rev-list --left-right --count origin/master...HEAD`) y, si es `0	0`, ejecutar `./update_repo.sh -m "..." --no-pull --push`. No saltarse la comprobación: `--no-pull` sin haber mirado la divergencia es cómo se empuja encima de otro commit

## Migración de entorno (a otra PC)

Clonar el repo NO basta para migrar el entorno de trabajo. Hay piezas críticas que viven
**fuera del repo** (en `~/.config/opencode/`, `~/.claude/`, home del usuario) y se deben
replicar manualmente en la PC destino:

| Pieza | Ubicación | ¿En el repo? | Qué es |
| :--- | :--- | :--- | :--- |
| **Skills globales** | `~/.config/opencode/skills/<name>/` | No | p. ej. `computacion_cientifica`; reutilizables en cualquier proyecto |
| **Skills externos** | `~/.claude/skills/`, `~/.agents/skills/` | No | auto-cargados (cloudflare, agents-sdk, etc.) |
| **Config global opencode** | `~/.config/opencode/opencode.json(c)`, plugins/agentes globales | No | `default_agent`, permisos, MCP globales |
| **`.env` (claves API)** | `.env` (raíz del repo) | No (gitignored a propósito) | `OPENROUTER_API_KEY`, `GOOGLE_API_KEY`, etc. |
| **Auth de `gh` (publicación GitHub)** | `~/.config/gh/hosts.yml` (modo 0600) | No | token de `cero97-ctrl` guardado con `gh auth login --insecure-storage`: el servicio systemd publica sin depender del keyring de la sesión gráfica (fallo real 2026-11-28, ver `Sessions/2026-11-28_telegram_publicar_gh_auth_401.md`). No rehacer el login sin `--insecure-storage` |
| `.groq_api_key` | raíz del repo | No (gitignored) | clave Groq — **opcional**: solo para la rama legacy `--api-backend groq`, que exige VPN. No es necesaria para ningún flujo por defecto |
| **Project skills/plugins/agentes** | `.opencode/skills/`, `.opencode/plugin(s)/`, `.opencode/agent(s)/` | **Sí** | viajan con el repo |
| **Deps de los plugins locales** | `.opencode/package.json` + `package-lock.json` (conservados); `.opencode/node_modules/` (borrado) | No (gitignored) | **Opcional en v2**: el runtime provee `@opencode/plugin` (verificado con `node_modules` ausente: el plugin carga igual). Se conservan `package.json`/`lock` para reinstalar con `npm install` si se quieren tipos en el editor; el pin debe coincidir con `opencode --version`. `node_modules` se borró (434 MB) por innecesario |
| Directivas, flujos, scripts | `directives/`, `flujo_*`, `execution/` | **Sí** | viajan con el repo |

**Checklist de migración (además de `git clone`):**
1. Copiar `~/.config/opencode/` completa (skills globales + config + plugins globales).
2. Copiar `~/.claude/skills/` (y `~/.agents/skills/` si existe) — skills externos auto-cargados.
3. Recrear `.env` en el repo destino (nunca viaja por git). `.groq_api_key` es **opcional** y solo aplica si se va a usar la rama legacy `groq` (que exige VPN).
4. Reproducir la auth de `gh` en `~/.config/gh/hosts.yml` con `gh auth login --hostname github.com --git-protocol ssh --with-token --insecure-storage` (modo 0600). Sin esto, el gateway de Telegram publica bien desde una sesión gráfica pero falla con HTTP 401 tras un arranque en frío.
5. Entorno conda `elect_env` + `node` vía nvm (ver plugins `.opencode/plugins/conda-env.js` y `nvm-env.js`).
6. **Opcional:** `.opencode/package.json` con `@opencode/plugin` en la versión del runtime + `npm install` dentro de `.opencode/` si se quieren tipos/autocompletado en el editor. **No es requisito de funcionamiento en v2**: el runtime provee ese módulo (probado con `node_modules` ausente).
7. Dependencias del proyecto (ver AGENTS.md "Know before you act": `requirements.txt` es mínimo).

> Pendiente: implementar un script de respaldo/exportación de estos elementos cuando se vaya a
> migrar de verdad (acordado 2026-08-27).

## LaTeX conventions

- `\usepackage[spanish,es-noshorthands]{babel}`, `circuitikz`, `siunitx`, `amsmath`
- **ALL generated LaTeX uses the infographic style** from `execution/estilo_infografia.py`:
  - Generators import `PREAMBULO_INFOGRAFIA` (never duplicate preambles) and concatenate it with their document-specific `fancyhead`/colors before `\begin{document}`
  - Already integrated: `generar_informe.py`, `generar_informe_imagen.py`, `generar_examen_latex.py`, `generar_ejercicios_latex.py`, `flujo_diagnostico.py`
  - If you create a **new** LaTeX generator, import `PREAMBULO_INFOGRAFIA` and use `\bandaTitulo{...}{...}` for the opening banner, `tarjetaDato`/`tarjetaIcono`/`caja*` tcolorbox styles, `\section` colored rules, and FontAwesome icons (`\faIcon{...}`)
  - Same infographic look: sourcesanspro, `bandaAzul` banner, section rules via `titlesec`
  - `execution/estilo_infografia.py` must be imported additively and read `.agent/latex.md` before editing
- EDA JSON to EasyEDA: `LIB~...` strings in `shape[]`, sub-elements split by `#@$`, pins by `^^`
