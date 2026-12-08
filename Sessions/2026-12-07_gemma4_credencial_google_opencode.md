# 2026-12-07 — gemma4_credencial_google_opencode

## Tema
Intentar cargar `google/gemma-4-26b-a4b-it` como motor del asistente en OpenCode y
diagnosticar el error que impedía usarlo.

## Contexto
- El usuario reporta que al elegir «gemma 4 26B A4B» en `/models` aparece un mensaje
  de error y el modelo no responde.
- Antecedentes documentados: el motor del asistente es solo la interfaz del orquestador,
  NO forma parte del routing y **nunca** debe consumir `OPENROUTER_API_KEY`
  (`AGENTS.md`, bullet «Motor del asistente opencode (rotativo)»).

## Decisiones (usuario)
1. **No hacer nada que vaya en contra de la política** de que el motor del asistente no
   use la clave de OpenRouter. Por eso se descarta `openrouter/google/gemma-4-26b-a4b-it:free`
   como alternativa (consumiría `OPENROUTER_API_KEY`).
2. Autorizó el cambio a agente Build para ejecutar el arreglo de credenciales.
3. **Seguir con los Free de Zen (`opencode/…`) como motor** en este workspace; no habilitar
   facturación de Google por ahora.
4. No se abre OpenCode desde lanzador gráfico a corto plazo → **no** se hace
   `opencode auth login google` para durabilidad (se queda la `GOOGLE_API_KEY` del entorno).
5. Registrar en `AGENTS.md` que Gemma 4 no es viable como motor por el TPM del Free Tier
   (hecho). Commit **al cierre de sesión**, no antes.

## Actividades
1. **Diagnóstico del error original.** Reproducido con
   `opencode run -m google/gemma-4-26b-a4b-it "Responde solo: OK"` →
   `HTTP 400 … "API key not valid" / reason: API_KEY_INVALID`.
2. **Causa raíz.** `opencode auth list` mostraba dos credenciales de Google:
   una `API key` *stored* en `~/.local/share/opencode/auth.json` (39 chars, **inválida**)
   y `GOOGLE_API_KEY` *environment* (53 chars, `AQ.Ab8…`, **válida**, exportada por
   `.bashrc:162` leyendo el `.env` del repo). La credencial almacenada tiene precedencia
   sobre la de entorno, así que OpenCode enviaba una clave muerta a
   `generativelanguage.googleapis.com`.
3. **Alcance.** El fallo afectaba a **todos** los modelos `google/*` del selector, no solo
   a Gemma.
4. **Arreglo aplicado (sin tocar OpenRouter).**
   `opencode auth logout google "API key"` → `Removed account from Google`.
   Tras el cambio, `opencode auth list` deja solo `Google  GOOGLE_API_KEY  environment`.
   Se eligió el logout (no `auth login`) para no pasar el secreto por la línea de comandos.
5. **Verificación del arreglo.** Sin `--standalone`, el servicio en marcha ya no devuelve
   400 (falla por rate limit, no por credencial) → el cambio de credencial es efectivo
   también en el servidor en segundo plano vivo.
6. **Segundo límite, independiente del primero.** Con la credencial buena, Gemini Free Tier
   responde:
   `Rate limit exceeded for model gemma-4-26b (limit: 16000 input tokens per minute on Free Tier)`.
   Medido el mismo techo en `gemma-4-31b-it`.
7. **Medición del payload de instrucciones del workspace:** `AGENTS.md` (69 042 B) +
   `.agent/*.md` (119 953 B) = **187 566 caracteres ≈ 48–52k tokens**, más las 72 tools del
   MCP `platformio`. Un solo request excede los 16 000 tok/min del Free Tier → el modelo
   no puede correr dentro de ELECTRONICA por más que se reintente (no es 503 transitorio).
8. **Control en directorio limpio.** En `/tmp/opencode/limpio` (sin `AGENTS.md`,
   sin `.agent/`, sin MCP) `google/gemma-4-26b-a4b-it` respondió **`OK`**. Confirma que el
   modelo y la credencial funcionan; el bloqueo es el tamaño del contexto del workspace.
9. **Verificación directa de la API** con la clave del `.env`:
   `GET /v1beta/models` → 200 (expone `gemma-4-26b-a4b-it` y `gemma-4-31b-it`);
   `generateContent` → 200 (con un 503 «high demand» esporádico en el primer intento).

## Pendientes
- **Resuelto por decisión del usuario:** se sigue con los Free de Zen; **no** se habilita
  facturación (Tier 1) en la clave de Google y Gemma 4 queda descartado como motor aquí.
- **Diferido (no ahora):** `opencode auth login google` con la clave `AQ.Ab8…` del `.env`
  para no depender del `.bashrc`. El usuario no prevé abrir OpenCode desde el lanzador
  gráfico, así que hoy la `GOOGLE_API_KEY` del entorno basta. Sin unidad systemd de
  OpenCode, el servicio hereda el entorno de la terminal que lo lanzó.
- **Commit al cierre de sesión** de `AGENTS.md` + esta bitácora (decisión del usuario:
  no commitear antes).
- La credencial inválida quedó eliminada; **no** se rotó ninguna clave ni se tocó
  `OPENROUTER_API_KEY`.
