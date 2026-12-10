import os
import sys
import yaml
import time
from dotenv import load_dotenv

from execution.telegram_api import get_updates, send_message, leer_offset, guardar_offset
from execution.mcp_client import call_mcp_tool
from execution.telegram_publicar import (
    Orden,
    cargar_vocabulario,
    despachar,
    ejecutar_orden,
    resumen_telegram,
)
from execution.publicar_github import estado_repo
from execution import reloj_sistema
from execution import ventana_visibilidad

# journald recibe el stdout por un pipe: sin esta línea Python acumula los
# print() en bloques (~8 KB) y el registro de cada mensaje/fallo llega tarde o
# nunca. Medido en la prueba real del 2026-12-02: el gateway procesó 4
# mensajes (ocultar, estado, publicar, confirmar) y journalctl no mostró
# ninguno. Con line buffering cada print sale al instante.
try:
    sys.stdout.reconfigure(line_buffering=True)
    sys.stderr.reconfigure(line_buffering=True)
except AttributeError:  # Python < 3.7 no tiene reconfigure
    pass

def _ocultar_repo(programada):
    """Oculta el repo por el MISMO camino que `/ocultar electronica`.

    No hay una segunda ruta de ocultamiento: se construye la orden ya validada y
    se pasa por `ejecutar_orden`, que a su vez ejecuta el orquestador
    `flujo_visibilidad_repo.py`. Si el comando manual funciona, esto funciona;
    si el manual se rompe, esto se rompe igual y se nota en los dos sitios.
    """
    clave = str(programada.get("clave") or "electronica")
    # El vocabulario se lee de la directiva en el momento del aviso (caché por
    # mtime): si `electronica` se renombrara o le cambiaran la etiqueta o el
    # repo, el cierre automático usa la versión vigente sin reiniciar el servicio.
    registro = cargar_vocabulario()["repos"].get(clave, {})
    orden = Orden(
        accion="ocultar",
        curso=clave,
        web_dir="",
        repo=str(programada.get("repo") or registro.get("repo", "")),
        etiqueta=str(programada.get("etiqueta") or registro.get("etiqueta", clave)),
        objeto="repo",
    )
    return ejecutar_orden(orden)


def ocultar_programadas(ahora=None, enviar=None, ruta=None, consultar=None, ocultar=None, chat_id=0, reloj=None):
    """Cierra el repo cuando la ventana del examen ya está encima.

    Se llama en cada ciclo del bucle de polling, igual que el recordatorio. La
    diferencia con un cron es que este bucle siempre está corriendo mientras el
    equipo está encendido: si estaba apagado a la hora, la primera pasada oculta
    en cuanto arranca (mientras la ventana siga abierta).

    `enviar`, `consultar`, `ocultar`, `ruta` y `reloj` existen para las pruebas;
    en producción son `send_message`, `estado_repo`, `_ocultar_repo`, el estado
    por defecto y `reloj_sistema.reloj_fiable`. El reloj importa: el 2026-12-07
    el RTC venía 5h53m adelantado y este bucle cerró S03 antes de tiempo con un
    «ahora» que aún no había llegado. Con la sonda, un reloj no confirmado
    aplaza el cierre en vez de dispararlo.
    """
    resumen = ventana_visibilidad.ocultar_si_toca(
        time.time() if ahora is None else ahora,
        ocultar=ocultar or _ocultar_repo,
        consultar=consultar or estado_repo,
        avisar=enviar or send_message,
        chat_id=int(chat_id),
        ruta=ruta,
        reloj_fiable=reloj or reloj_sistema.reloj_fiable,
    )
    if resumen.get("problema"):
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] programadas: {resumen['problema']}")
    if resumen["ocultados"] or resumen["fallos"] or resumen["caducadas"] or resumen["aplazadas"]:
        print(
            f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] ocultación automática: "
            f"{resumen['ocultados']} ocultado(s), {resumen['fallos']} fallo(s), "
            f"{resumen['caducadas']} caducada(s), {resumen['aplazadas']} aplazada(s) "
            f"(reloj {'fiable' if resumen['reloj_fiable'] else 'no confirmado'})"
        )
    return resumen


def avisar_ventanas_vencidas(ahora=None, enviar=None, ruta=None, consultar=None):
    """Manda el recordatorio de las ventanas cumplidas y las descarta.

    Se llama en cada ciclo del bucle de polling, haya o no mensajes nuevos. Si
    el envío falla, la ventana NO se descarta y se reintenta en el siguiente
    ciclo: un recordatorio perdido deja el repo privado sin que nadie se entere,
    que es exactamente lo que esta función existe para evitar. Un duplicado tras
    un corte entre el envío y el borrado es aceptable a cambio de eso.

    Antes de enviar se relee la visibilidad: si el repo ya está público (alguien
    lo cambió desde la web de GitHub, que el bot no ve), el aviso sobra y se
    descarta la ventana en vez de pedir que se haga algo ya hecho. Si la lectura
    falla se envía igual: callar por no poder verificar es el fallo caro.

    `ruta` permite apuntar a un estado de prueba y `consultar` inyectar la
    lectura de visibilidad; en producción son `ventana_visibilidad.RUTA_POR_DEFECTO`
    y `estado_repo`.
    """
    avisar = enviar or send_message
    ver = consultar or estado_repo
    estado = ventana_visibilidad.cargar(ruta)
    if estado.get("_problema"):
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] ventanas: {estado['_problema']}")
    enviadas = 0
    for ventana in ventana_visibilidad.vencidas(
        estado, time.time() if ahora is None else ahora
    ):
        try:
            actual = ver(ventana.get("repo", ""))
        except Exception:  # noqa: BLE001 — no poder leer no impide avisar
            actual = None
        if isinstance(actual, dict) and actual.get("visibilidad") == "public":
            ventana_visibilidad.descartar(ventana.get("clave"), ruta)
            print(
                f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] "
                f"ventana {ventana.get('clave')} descartada: el repo ya es público"
            )
            continue
        try:
            avisar(
                ventana.get("chat_id"),
                ventana_visibilidad.mensaje_recordatorio(ventana),
                parse_mode=None,
            )
        except Exception as exc:  # noqa: BLE001 — un aviso no puede tumbar el bot
            print(
                f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] "
                f"no pude avisar de la ventana {ventana.get('clave')}: {exc}"
            )
            continue
        if ventana_visibilidad.descartar(ventana.get("clave"), ruta):
            enviadas += 1
            print(
                f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] "
                f"recordatorio enviado: {ventana.get('clave')}"
            )
    return enviadas


_CACHE_CONFIG: dict = {"huella": None, "config": None, "error": ""}


def load_config(ruta: str | None = None, *, forzar: bool = False) -> dict:
    """Lee la directiva del gateway; la relee si cambió (mtime, tamaño).

    Desde v1.4.0 (2026-12-10) la configuración NO queda congelada al arrancar:
    la lista blanca (`allowed_chat_ids`), el mapa MCP y la ventana de
    confirmación se releen en cada ciclo del bucle, y un `stat()` barato basta
    cuando el YAML no cambió. `chat_id_operador()` lo prometía desde su
    docstring («si la lista blanca cambia (otro celular), el cierre automático
    tiene que avisar al nuevo»), pero `main()` la llamaba una sola vez.

    Si el YAML se vuelve ilegible a mitad de ejecución se conserva la última
    versión buena y `config_error()` explica el motivo (el bucle lo registra
    una vez por cambio). La primera lectura sigue lanzando: sin versión buena
    no hay con qué operar. `forzar` y `ruta` existen para las pruebas.
    """
    directive_path = ruta or os.path.join("directives", "telegram_gateway.yaml")
    try:
        estado = os.stat(directive_path)
        huella = (directive_path, estado.st_mtime_ns, estado.st_size)
    except OSError as exc:
        if _CACHE_CONFIG["config"] is None:
            raise
        _CACHE_CONFIG["error"] = f"no se pudo leer la directiva: {exc}"
        return _CACHE_CONFIG["config"]
    if not forzar and huella == _CACHE_CONFIG["huella"]:
        return _CACHE_CONFIG["config"]
    try:
        with open(directive_path, "r", encoding="utf-8") as f:
            datos = yaml.safe_load(f)
        if not isinstance(datos, dict) or "configuration" not in datos:
            raise ValueError("la directiva no declara la sección `configuration`")
    except (OSError, yaml.YAMLError, ValueError) as exc:
        if _CACHE_CONFIG["config"] is None:
            raise
        _CACHE_CONFIG["error"] = f"directiva inválida, uso la última buena: {exc}"
        return _CACHE_CONFIG["config"]
    _CACHE_CONFIG.update(huella=huella, config=datos, error="")
    return datos


def config_error() -> str:
    """Motivo por el que la config en memoria no es la del disco; "" si está sana."""
    return _CACHE_CONFIG["error"]


def chat_id_operador(config):
    """Chat al que se mandan los avisos automáticos: el primero de la lista blanca.

    Se resuelve en el momento del aviso y no se guarda: si la lista blanca
    cambia (otro celular), el cierre automático tiene que avisar al nuevo.
    Desde v1.4.0 el bucle relee la directiva en cada ciclo, así que esto ya es
    cierto y no sólo una promesa en el docstring. `0` si la lista está vacía:
    el aviso se pierde, pero nada revienta.
    """
    ids = (
        (config.get("configuration", {}).get("security", {}) or {}).get(
            "allowed_chat_ids"
        )
        or []
    )
    try:
        return int(ids[0])
    except (IndexError, TypeError, ValueError):
        return 0

def process_message(message, config, idempotencia=""):
    chat_id = message["chat"]["id"]
    text = message.get("text", "")
    username = message["chat"].get("username", "Unknown")
    
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] Message from {username} (ID: {chat_id}): {text}")
    
    # 1. Security Check
    allowed_ids = config["configuration"]["security"]["allowed_chat_ids"]
    if not allowed_ids:
        send_message(chat_id, f"⚠️ Tu Chat ID es: `{chat_id}`. Aún no hay usuarios autorizados. Por favor, añade este ID a la lista `allowed_chat_ids` en `directives/telegram_gateway.yaml`.")
        return
        
    if chat_id not in allowed_ids:
        print(f"Acceso denegado para el chat_id {chat_id}")
        # Logged, but no response as per directive "Log rejected attempts but do not reply to them"
        return
        
    # 2. Command Parsing (Simple mapping)
    text = text.strip()
    if text == "/start" or text == "/help":
        # El vocabulario se lee de la directiva en cada /help (caché por mtime):
        # añadir un curso o un repo al YAML lo muestra aquí sin reiniciar nada.
        vocabulario = cargar_vocabulario()
        cursos = "|".join(vocabulario["cursos"]) or "(sin cursos)"
        repos = "|".join(vocabulario["repos"]) or "(sin repos)"
        help_text = (
            "🤖 *Telegram Gateway MCP*\n\n"
            "Comandos disponibles:\n"
            "`/ping` - Prueba de conectividad\n"
            "`/diagnostico` - Ejecuta el servidor de diagnóstico\n"
            "`/latex <código>` - Compila código LaTeX\n"
            f"`/publicar {cursos}` - Prepara los cuestionarios (dry-run)\n"
            f"`/confirmar {cursos} <token>` - Publica tras revisar el dry-run\n"
            f"`/ocultar {cursos}` - Deja la página en 404 sin borrar contenido\n"
            f"`/publicar {repos}` - Dry-run de visibilidad del repo (con barrera)\n"
            f"`/confirmar {repos} <token>` - Pasa el repo a público\n"
            f"`/ocultar {repos}` - Pasa el repo a privado (un solo paso)\n"
            f"`/ocultar {repos} <minutos>` - Lo oculta y me avisa al vencer\n"
            f"`/estado {repos}` - Visibilidad actual y último push\n"
            "*(Otros comandos en desarrollo)*"
        )
        send_message(chat_id, help_text)
        return
        
    if text == "/ping":
        send_message(chat_id, "🏓 Pong! El Gateway está activo y escuchando.")
        return

    # 2b. Modo directo (comando fijo). Publicar exige doble confirmación;
    # /ocultar es un interruptor de un solo paso que no sube contenido.
    # El gateway NO interpreta lenguaje natural ni depende de una sesión abierta:
    # valida el comando y ejecuta el publicador oficial desde el propio servicio.
    # La decisión vive en execution/telegram_publicar.py, no en el chat ni en un
    # prompt; la barrera anti-fuga sigue en execution/publicar_cuestionario.py y
    # la del interruptor de visibilidad en execution/visibilidad_repo.py.
    if text.startswith(("/publicar ", "/confirmar ", "/ocultar ", "/estado ")):
        secreto = os.getenv("TELEGRAM_PUBLISH_SECRET") or os.getenv("TELEGRAM_BOT_TOKEN") or ""
        orden, resultado = despachar(chat_id, text, config, secreto)
        print(
            f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] update {idempotencia or '-'} "
            f"-> {orden.accion or 'rechazada'} code={resultado.get('code')}"
        )
        send_message(chat_id, resumen_telegram(orden, resultado), parse_mode=None)
        return
        
    # 3. Routing to MCP Servers
    mcp_servers = config["configuration"]["mcp_servers"]
    
    if text.startswith("/diagnostico"):
        send_message(chat_id, "Iniciando diagnóstico local...")
        server_script = mcp_servers.get("diagnostico")
        if server_script:
            result = call_mcp_tool(server_script, "generar_diagnostico_sistema", {})
            if len(result) > 4000:
                result = result[:4000] + "\n...[truncado]"
            # El resultado ya puede traer markdown, así que lo enviamos tal cual, 
            # pero sin parse_mode si queremos evitar errores, o lo dejamos así
            # ya que el servidor diagnostico envía json que puede chocar con markdown normal.
            # Vamos a quitar el envoltorio extra y usar parse_mode=None para evitar fallos.
            send_message(chat_id, f"📝 Resultado del Diagnóstico:\n\n{result}", parse_mode=None)
        return
        
    if text.startswith("/latex"):
        codigo = text.replace("/latex", "", 1).strip()
        if not codigo:
            send_message(chat_id, "⚠️ Debes proveer código LaTeX. Ejemplo: `/latex \\documentclass...`")
            return
            
        send_message(chat_id, "Compilando LaTeX localmente...")
        server_script = mcp_servers.get("latex")
        if server_script:
            result = call_mcp_tool(server_script, "compilar_latex", {"codigo_latex": codigo})
            if len(result) > 4000:
                result = result[:4000] + "\n...[truncado]"
            send_message(chat_id, f"📝 Resultado de Compilación:\n\n{result}", parse_mode=None)
        return

        
    send_message(chat_id, "❌ Comando no reconocido. Usa /help para ver las opciones.")

def main():
    print("Iniciando Telegram Gateway Orquestador...")
    config = load_config()
    error_config_visto = config_error()
    if error_config_visto:
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] config: {error_config_visto}")

    # Persistimos el offset: un reinicio no debe reprocesar un /confirmar viejo.
    offset = leer_offset()
    if offset is not None:
        print(f"Reanudando desde update_id {offset}")

    print(f"Escuchando mensajes (Long Polling timeout: {config['configuration']['telegram']['poll_timeout']}s)...")
    try:
        while True:
            # Config en caliente: la directiva del gateway se relee en cada
            # ciclo (un `stat()` si no cambió), así que allowed_chat_ids, el
            # mapa MCP y la ventana de confirmación surten efecto sin reiniciar
            # el servicio. poll_timeout se toma del config vigente también.
            config = load_config()
            error_config = config_error()
            if error_config != error_config_visto:
                print(
                    f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] "
                    f"config: {error_config or 'recargada, directa sana'}"
                )
                error_config_visto = error_config
            timeout = config["configuration"]["telegram"]["poll_timeout"]
            updates = get_updates(offset=offset, timeout=timeout)
            if updates and "result" in updates:
                for update in updates["result"]:
                    # Update offset to acknowledge receipt (y persístelo antes
                    # de procesar: si el proceso muere a mitad, no se repite).
                    offset = update["update_id"] + 1
                    guardar_offset(offset)
                    
                    if "message" in update:
                        process_message(
                            update["message"],
                            config,
                            idempotencia=str(update["update_id"]),
                        )

            # Ventanas de ocultación: el recordatorio de re-publicar se comprueba
            # en cada ciclo, no sólo cuando llega un mensaje. Un fallo aquí no
            # puede apagar el gateway: se registra y se reintenta al siguiente.
            try:
                avisar_ventanas_vencidas()
            except Exception as exc:  # noqa: BLE001
                print(
                    f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] "
                    f"fallo al revisar ventanas: {exc}"
                )

            # Ocultación automática: la ventana del examen se conoce desde el
            # despliegue del Worker, así que el cierre no depende de que nadie
            # escriba un comando desde el celular. Va después del recordatorio
            # para que, si ambos coinciden, el orden de los mensajes sea el
            # esperado (primero «venció», después «oculté»).
            try:
                ocultar_programadas(chat_id=chat_id_operador(config))
            except Exception as exc:  # noqa: BLE001
                print(
                    f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] "
                    f"fallo al ocultar programadas: {exc}"
                )

            time.sleep(1) # Pequeña pausa para no saturar la CPU en caso de errores continuos
    except KeyboardInterrupt:
        print("\nApagando Telegram Gateway...")

if __name__ == "__main__":
    main()
