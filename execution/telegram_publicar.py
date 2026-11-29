#!/usr/bin/env python3
"""Capa 3: resuelve y ejecuta las órdenes de publicación recibidas por Telegram.

El gateway (capa 2) NO interpreta lenguaje natural: recibe un comando fijo y
llama a `despachar()` de este módulo. Aquí vive toda la lógica de decisión, con
un vocabulario cerrado y funciones puras verificables sin red:

    preparar(chat_id, token, "/publicar s03")  -> orden de dry-run
    preparar(chat_id, token, "/confirmar s03") -> orden de push
    preparar(chat_id, token, "/ocultar s03")   -> orden de visibilidad private

Publicar es siempre de dos pasos: `/publicar <curso>` sólo prepara y muestra el
payload; `/confirmar <curso>` lo publica. Un token de confirmación ligado al
dry-run evita que un `/confirmar` aislado publique algo que nadie revisó.
`/ocultar <curso>` es de un solo paso: cambia la visibilidad a `private` sin
subir contenido. Es un interruptor de emergencia; no hay payload que revisar.

`ejecutar_orden()` es el único punto con efectos externos: delega en
`flujo_publicar_cuestionario.py` (capa 2 de publicación) y, en última instancia,
en `execution/publicar_cuestionario.py` (barrera anti-fuga). Esta capa no
reimplementa esa barrera; sólo valida la orden y reporta el resultado.

Desde 2026-11-28 el modo operativo es **directo**: el propio servicio de
Telegram ejecuta la orden, sin requerir una sesión de OpenCode abierta. Las
funciones del puente (`reenviar_a_sesion`, `mensaje_puente`) se conservan como
compatibilidad/opción, pero el gateway ya no las usa.

Códigos de salida (CLI): 0 ok · 2 comando/token inválido · 3 chat no autorizado ·
4 fallo del publicador.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

PYTHON = sys.executable
FLUJO_PUBLICAR = RAIZ / "flujo_publicar_cuestionario.py"

# Vocabulario cerrado. No se aceptan rutas ni nombres de repo desde Telegram.
CURSOS: dict[str, dict[str, str]] = {
    "s02": {
        "web_dir": "cursos/CYBERSEGURIDAD/evaluaciones/web/SEMANA_02",
        "repo": "cero97-ctrl/cuestionarios-ciberseguridad-s02",
        "etiqueta": "Ciberseguridad SEMANA_02 (4 roles)",
    },
    "s03": {
        "web_dir": "cursos/CYBERSEGURIDAD/evaluaciones/web/SEMANA_03",
        "repo": "cero97-ctrl/cuestionarios-ciberseguridad-s03",
        "etiqueta": "Ciberseguridad SEMANA_03 (4 roles)",
    },
}

# Una sola definición del vocabulario para mensajes y para el puente legado:
# añadir un curso aquí lo habilita en los tres sitios a la vez.
CURSOS_ADMITIDOS = ", ".join(CURSOS)
_CURSOS_REGEX = "(?:" + "|".join(re.escape(curso) for curso in CURSOS) + ")"


@dataclass(frozen=True)
class Orden:
    """Orden ya validada, lista para ejecutar."""

    accion: str  # "preparar" | "confirmar" | "ocultar"
    curso: str
    web_dir: str
    repo: str
    etiqueta: str
    token: str = ""
    codigo: int = 0
    motivo: str = ""


def _chat_autorizado(chat_id: int, config: dict) -> bool:
    """El chat debe estar en la lista blanca de la directiva del gateway."""
    try:
        permitidos = config["configuration"]["security"]["allowed_chat_ids"]
    except (KeyError, TypeError):
        return False
    return chat_id in {int(item) for item in permitidos}


def _token_esperado(chat_id: int, curso: str, nonce: str, secreto: str) -> str:
    """Token determinista: HMAC del par (chat, curso, nonce) con un secreto local.

    El nonce es un número de época en segundos, así que el token caduca con la
    ventana definida en `preparar()`. No se guarda estado: el mismo triple
    (chat, curso, nonce) con el mismo secreto da siempre el mismo token.
    """
    mensaje = f"{chat_id}|{curso}|{nonce}".encode("utf-8")
    return hmac.new(secreto.encode("utf-8"), mensaje, hashlib.sha256).hexdigest()[:16]


def preparar(
    chat_id: int, texto: str, config: dict, secreto: str, ahora: float | None = None
) -> Orden:
    """Parsea un comando fijo y devuelve una orden validada o un error.

    Formatos aceptados (sin argumentos extra, sin texto libre):
        /publicar <curso>
        /confirmar <curso> <token>
        /ocultar <curso>

    El `<curso>` es una clave de CURSOS; hoy `s02` y `s03`.
    """
    ahora = time.time() if ahora is None else ahora
    if not _chat_autorizado(chat_id, config):
        return Orden("", "", "", "", "", codigo=3, motivo="chat no autorizado")

    partes = (texto or "").strip().split()
    if len(partes) < 2 or partes[0] not in ("/publicar", "/confirmar", "/ocultar"):
        return Orden(
            "", "", "", "", "",
            codigo=2,
            motivo=(
                f"comando no reconocido; usa /publicar {CURSOS_ADMITIDOS}, "
                f"/confirmar <curso> <token> o /ocultar {CURSOS_ADMITIDOS}"
            ),
        )
    comando, curso = partes[0], partes[1]
    datos = CURSOS.get(curso)
    if datos is None:
        return Orden(
            "", "", "", "", "",
            codigo=2,
            motivo=f"curso {curso!r} no permitido; disponibles: {', '.join(CURSOS)}",
        )

    if comando == "/publicar":
        if len(partes) != 2:
            return Orden(
                "", "", "", "", "",
                codigo=2,
                motivo=f"uso: /publicar {curso} (sin argumentos adicionales)",
            )
        nonce = str(int(ahora))
        return Orden(
            "preparar",
            curso,
            datos["web_dir"],
            datos["repo"],
            datos["etiqueta"],
            token=_token_esperado(chat_id, curso, nonce, secreto),
        )

    # /ocultar: un solo paso, sin token. Sólo cambia visibilidad; NO hace push
    # ni toca el contenido, así que no hay dry-run que revisar.
    if comando == "/ocultar":
        if len(partes) != 2:
            return Orden(
                "", "", "", "", "",
                codigo=2,
                motivo=f"uso: /ocultar {curso} (sin argumentos adicionales)",
            )
        return Orden(
            "ocultar", curso, datos["web_dir"], datos["repo"], datos["etiqueta"]
        )

    # /confirmar: exige exactamente el token del dry-run y dentro de la ventana.
    if len(partes) != 3:
        return Orden(
            "", "", "", "", "",
            codigo=2,
            motivo=f"uso: /confirmar {curso} <token>",
        )
    token = partes[2]
    try:
        ventana = int(config["configuration"]["telegram"].get("confirm_window_seconds", 900))
    except (KeyError, TypeError, ValueError):
        ventana = 900
    # El nonce se genera con `int(time.time())`, es decir, un segundo arbitrario.
    # Buscar sólo en saltos de 30 s hacía que un token válido se rechazara salvo
    # que la diferencia de segundos fuera múltiplo de 30 (fallo real 2026-11-28).
    # Son <=901 HMAC baratos; la ventana se respeta exactamente.
    for delta in range(0, ventana + 1):
        esperado = _token_esperado(chat_id, curso, str(int(ahora) - delta), secreto)
        if hmac.compare_digest(token, esperado):
            return Orden(
                "confirmar",
                curso,
                datos["web_dir"],
                datos["repo"],
                datos["etiqueta"],
                token=token,
            )
    return Orden(
        "", "", "", "", "",
        codigo=2,
        motivo=f"token ausente, incorrecto o caducado; vuelve a /publicar {curso}",
    )


def comando_publicar(orden: Orden) -> list[str]:
    """Construye el argv del orquestador de publicación (sin shell, sin injection)."""
    base = [
        PYTHON,
        str(FLUJO_PUBLICAR),
        "--web-dir",
        orden.web_dir,
        "--repo",
        orden.repo,
        "--json",
        "--no-alert",
    ]
    if orden.accion == "preparar":
        return base + ["--dry-run"]
    if orden.accion == "ocultar":
        # Sin --push: sólo cambia la visibilidad. Nunca se sube contenido.
        return base + ["--visibilidad", "private"]
    return base + ["--push", "--visibilidad", "public"]


def ejecutar_orden(orden: Orden, timeout: int = 900) -> dict:
    """Ejecuta la orden ya validada y devuelve un dict serializable."""
    if orden.codigo:
        return {"status": "error", "code": orden.codigo, "message": orden.motivo}
    cmd = comando_publicar(orden)
    try:
        proc = subprocess.run(
            cmd, cwd=RAIZ, capture_output=True, text=True, timeout=timeout
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return {"status": "error", "code": 4, "message": f"no se pudo ejecutar: {exc}"}
    try:
        datos = json.loads(proc.stdout)
    except json.JSONDecodeError:
        datos = {
            "status": "error",
            "code": 4,
            "message": (proc.stdout or proc.stderr or "sin salida")[-800:],
        }
    datos.setdefault("code", proc.returncode)
    datos["accion"] = orden.accion
    datos["curso"] = orden.curso
    datos["etiqueta"] = orden.etiqueta
    return datos


def despachar(
    chat_id: int,
    texto: str,
    config: dict,
    secreto: str,
    ahora: float | None = None,
    *,
    ejecutar=None,
) -> tuple[Orden, dict]:
    """Valida y ejecuta una orden en un solo punto (modo directo del gateway).

    Es la única función que debe llamar el orquestador de Telegram: concentra
    el parser y el efecto externo para que el gateway siga siendo delgado.
    `ejecutar` permite inyectar un executor falso en las pruebas (sin red).
    """
    orden = preparar(chat_id, texto, config, secreto, ahora=ahora)
    if orden.codigo:
        return orden, {
            "status": "error",
            "code": orden.codigo,
            "message": orden.motivo,
        }
    return orden, (ejecutar or ejecutar_orden)(orden)


def ruta_opencode() -> str:
    """Resuelve el binario del CLI sin depender del PATH del servicio systemd."""
    hallado = shutil.which("opencode")
    if hallado:
        return hallado
    candidato = Path.home() / ".opencode" / "bin" / "opencode"
    if candidato.exists():
        return str(candidato)
    raise FileNotFoundError("no se encontró el CLI de opencode")


def reenviar_a_sesion(
    texto: str,
    session_id: str,
    idempotencia: str,
    *,
    binario: str | None = None,
    timeout: int = 60,
    enviar=None,
) -> dict:
    """Deposita un comando fijo en la sesión de OpenCode del orquestador.

    LEGADO / opcional desde el cambio a modo directo (2026-11-28): el gateway
    ya no la llama. Se conserva para quien quiera volver al puente.

    No interpreta el texto: lo valida contra el mismo vocabulario que
    `preparar()` antes de enviarlo. Usa `POST /api/session/{id}/prompt` vía el
    CLI `opencode api` (descubre servicio y auth) y un `id` de idempotencia
    derivado del update_id de Telegram, así que un reintento no duplica la orden.

    `enviar` permite inyectar un transporte falso en las pruebas (sin red).
    """
    if not re.fullmatch(r"ses_[A-Za-z0-9]+", session_id):
        return {"status": "error", "code": 2, "message": "session_id inválido"}
    # Barrera: sólo se reenvían los dos comandos canónicos, nunca texto libre.
    if not (
        re.fullmatch(rf"/publicar {_CURSOS_REGEX}", texto)
        or re.fullmatch(rf"/confirmar {_CURSOS_REGEX} [0-9a-f]{{16}}", texto)
        or re.fullmatch(rf"/ocultar {_CURSOS_REGEX}", texto)
    ):
        return {
            "status": "error",
            "code": 2,
            "message": (
                f"solo se reenvían /publicar {CURSOS_ADMITIDOS}, "
                f"/confirmar <curso> <token> o /ocultar {CURSOS_ADMITIDOS}"
            ),
        }
    payload = {
        # Session.Message.ID exige el prefijo msg_ (OpenAPI de v2.4.2).
        "id": f"msg_telegram_{idempotencia}",
        "text": texto,
        "delivery": "queue",
    }
    if enviar is not None:
        return enviar(session_id, payload)
    cmd = [
        binario or os.getenv("OPENCODE_BIN") or ruta_opencode(),
        "api",
        "post",
        f"/api/session/{session_id}/prompt",
        "--data",
        json.dumps(payload, ensure_ascii=False),
    ]
    try:
        proc = subprocess.run(cmd, cwd=RAIZ, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return {"status": "error", "code": 4, "message": f"no se pudo reenviar: {exc}"}
    if proc.returncode != 0:
        return {
            "status": "error",
            "code": 4,
            "message": (proc.stderr or proc.stdout or "sin salida")[-800:],
        }
    try:
        respuesta = json.loads(proc.stdout)
    except json.JSONDecodeError:
        respuesta = {"respuesta": proc.stdout.strip()[:400]}
    respuesta["status"] = "ok"
    respuesta["code"] = 0
    respuesta["session_id"] = session_id
    respuesta["texto"] = texto
    return respuesta


def mensaje_puente(orden: Orden, reenvio: dict) -> str:
    """Confirmación del puente LEGADO (modo directo usa `resumen_telegram`)."""
    if orden.codigo:
        return f"❌ {orden.motivo}"
    if reenvio.get("code", 1) != 0:
        return f"❌ No pude entregar la orden a la sesión: {reenvio.get('message', 'error')}"
    if orden.accion == "preparar":
        return (
            "✅ Orden enviada a tu sesión de OpenCode: `/publicar s02`.\n"
            f"Token de confirmación: `{orden.token}` (válido 15 min).\n"
            "La respuesta del dry-run la verás en OpenCode. "
            f"Para publicar: `/confirmar s02 {orden.token}`"
        )
    if orden.accion == "ocultar":
        return (
            "✅ Orden enviada a tu sesión de OpenCode: `/ocultar s02`.\n"
            "La ejecución y su resultado los verás en OpenCode."
        )
    return (
        "✅ Orden de confirmación enviada a tu sesión de OpenCode: "
        f"`/confirmar s02 {orden.token}`.\n"
        "La ejecución y su resultado los verás en OpenCode."
    )


def resumen_telegram(orden: Orden, resultado: dict) -> str:
    """Texto corto para Telegram; nunca incluye la clave ni rutas privadas."""
    if orden.codigo:
        return f"❌ {orden.motivo}"
    if resultado.get("code", 1) != 0:
        return f"❌ Falló la publicación: {resultado.get('message', 'error')}"
    if orden.accion == "preparar":
        archivos = resultado.get("archivos", [])
        nombres = ", ".join(item.get("archivo", "?") for item in archivos)
        return (
            f"✅ *Dry-run listo* — {orden.etiqueta}\n"
            f"Archivos (solo alumno): {nombres or 'ninguno'}\n"
            f"Para publicar: `/confirmar {orden.curso} {orden.token}`"
        )
    if orden.accion == "ocultar":
        return (
            f"✅ *Oculto* — {orden.etiqueta}\n"
            f"Repo: {orden.repo} · visibilidad: private\n"
            "La URL responde 404. No se subió contenido."
        )
    visibilidad = resultado.get("visibilidad", "?")
    return (
        f"✅ *Publicado* — {orden.etiqueta}\n"
        f"Repo: {orden.repo} · visibilidad: {visibilidad}\n"
        f"URL: {resultado.get('url', '?')}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chat-id", type=int, required=True)
    parser.add_argument("--texto", required=True, help="Comando fijo de Telegram.")
    parser.add_argument(
        "--config", default="directives/telegram_gateway.yaml", help="Directiva YAML."
    )
    args = parser.parse_args()

    import yaml
    from dotenv import load_dotenv

    load_dotenv()
    config = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    secreto = os.getenv("TELEGRAM_PUBLISH_SECRET") or os.getenv("TELEGRAM_BOT_TOKEN") or ""
    ahora = datetime.now(timezone.utc).timestamp()

    orden, resultado = despachar(
        args.chat_id, args.texto, config, secreto, ahora=ahora
    )
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    return int(resultado.get("code", 1))


if __name__ == "__main__":
    sys.exit(main())
