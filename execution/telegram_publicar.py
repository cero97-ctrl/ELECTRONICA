#!/usr/bin/env python3
"""Capa 3: resuelve y ejecuta las órdenes de publicación recibidas por Telegram.

El gateway (capa 2) NO interpreta lenguaje natural: recibe un comando fijo y
llama a `despachar()` de este módulo. Aquí vive toda la lógica de decisión, con
un vocabulario cerrado y funciones puras verificables sin red.

Dos clases de objeto, un solo parser y un solo token:

    /publicar|/confirmar|/ocultar <curso>   -> publica u oculta un cuestionario
    /publicar|/confirmar|/ocultar electronica -> interruptor del repo principal
    /estado electronica                     -> solo lectura, visibilidad actual

Publicar es siempre de dos pasos: `/publicar <clave>` sólo prepara y muestra el
payload o la barrera; `/confirmar <clave>` ejecuta. Un token de confirmación
ligado al dry-run evita que un `/confirmar` aislado haga algo que nadie revisó.
`/ocultar <clave>` es de un solo paso: cambia la visibilidad a `private` sin
subir contenido. Es un interruptor de emergencia; no hay payload que revisar.

Para el repositorio, `/publicar electronica` no sube nada: corre la barrera
determinista de `execution/visibilidad_repo.py` (secretos, cédulas, histórico) y
sólo con el token se pasa a `public`. La barrera se repite al confirmar: entre
el dry-run y el `/confirmar` pueden haber commiteado un secreto.

`ejecutar_orden()` es el único punto con efectos externos: delega en
`flujo_publicar_cuestionario.py` o en `flujo_visibilidad_repo.py` (capa 2) y, en
última instancia, en `execution/publicar_github.py` (mecánica de GitHub). Esta
capa no reimplementa la barrera anti-fuga ni el interruptor de visibilidad; sólo
valida la orden y reporta el resultado.

Desde 2026-11-28 el modo operativo es **directo**: el propio servicio de
Telegram ejecuta la orden, sin requerir una sesión de OpenCode abierta. Las
funciones del puente (`reenviar_a_sesion`, `mensaje_puente`) se conservan como
compatibilidad/opción, pero el gateway ya no las usa y sólo aceptan cursos: el
interruptor del repo no es accesible por el puente legado.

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

import ventana_visibilidad as W  # noqa: E402

PYTHON = sys.executable
FLUJO_PUBLICAR = RAIZ / "flujo_publicar_cuestionario.py"
FLUJO_VISIBILIDAD = RAIZ / "flujo_visibilidad_repo.py"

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
    # Laboratorio II: un repo de Pages por semana, igual que ciberseguridad. El
    # sufijo `_s02` distingue la clave del bot del `lab2` del Worker, que es otro
    # vocabulario (entorno de wrangler) y no debe confundirse con éste.
    "lab2_s02": {
        "web_dir": "cursos/LABORATORIO_II_FISICA/evaluaciones/web/SEMANA_02",
        "repo": "cero97-ctrl/cuestionarios-lab2-s02",
        "etiqueta": "Lab II de Física SEMANA_02 (3 roles)",
    },
}

# Repositorios cuyo interruptor de visibilidad se puede accionar desde Telegram.
# Sólo el principal, por decisión del usuario (2026-12-02). Añadir uno aquí
# exige añadirlo también en directives/visibilidad_repo_telegram.yaml: la capa 1
# es el dato y la capa 2 lo valida; el test de vocabulario cruzado detecta la
# divergencia. Nunca se acepta un owner/repo escrito en el mensaje.
REPOS: dict[str, dict[str, str]] = {
    "electronica": {
        "repo": "cero97-ctrl/ELECTRONICA",
        "etiqueta": "Repositorio ELECTRONICA (workspace)",
    },
}

# Una sola definición del vocabulario para mensajes y para el puente legado:
# añadir un curso aquí lo habilita en los tres sitios a la vez.
CURSOS_ADMITIDOS = ", ".join(CURSOS)
REPOS_ADMITIDOS = ", ".join(REPOS)
DESTINOS_ADMITIDOS = ", ".join([*CURSOS, *REPOS])
_CURSOS_REGEX = "(?:" + "|".join(re.escape(curso) for curso in CURSOS) + ")"


@dataclass(frozen=True)
class Orden:
    """Orden ya validada, lista para ejecutar."""

    accion: str  # "preparar" | "confirmar" | "ocultar" | "estado"
    curso: str  # clave del registro (un curso o un repo)
    web_dir: str
    repo: str
    etiqueta: str
    token: str = ""
    codigo: int = 0
    motivo: str = ""
    objeto: str = "cuestionario"  # "cuestionario" | "repo"
    #: Minutos de la ventana con recordatorio (`/ocultar <repo> 60`). 0 = sin
    #: recordatorio, que es el comportamiento histórico de un solo paso.
    minutos: int = 0
    #: Chat que pidió la ventana. El recordatorio vuelve a él; guardarlo evita
    #: que el aviso dependa de la lista blanca del momento (que puede cambiar).
    chat_id: int = 0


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


def _verificar_token(
    chat_id: int, clave: str, token: str, config: dict, ahora: float, secreto: str
) -> bool:
    """True si el token corresponde a un `/publicar` de la misma clave y chat.

    El nonce se genera con `int(time.time())`, es decir, un segundo arbitrario.
    Buscar sólo en saltos de 30 s hacía que un token válido se rechazara salvo
    que la diferencia de segundos fuera múltiplo de 30 (fallo real 2026-11-28).
    Son <=901 HMAC baratos; la ventana se respeta exactamente.
    """
    try:
        ventana = int(config["configuration"]["telegram"].get("confirm_window_seconds", 900))
    except (KeyError, TypeError, ValueError):
        ventana = 900
    for delta in range(0, ventana + 1):
        esperado = _token_esperado(chat_id, clave, str(int(ahora) - delta), secreto)
        if hmac.compare_digest(token, esperado):
            return True
    return False


def _preparar_repo(
    comando: str,
    clave: str,
    partes: list[str],
    chat_id: int,
    config: dict,
    secreto: str,
    ahora: float,
) -> Orden:
    """Órdenes del interruptor de visibilidad del repositorio.

    `/ocultar` y `/estado` son de un paso (el primero no sube contenido y el
    segundo no cambia nada). `/publicar` emite token; `/confirmar` lo exige.
    """
    datos = REPOS[clave]
    base = {
        "curso": clave,
        "web_dir": "",
        "repo": datos["repo"],
        "etiqueta": datos["etiqueta"],
        "objeto": "repo",
        "chat_id": int(chat_id),
    }
    if comando in ("/publicar", "/ocultar", "/estado"):
        if comando == "/ocultar":
            # `/ocultar <repo> [minutos]`: los minutos programan el recordatorio
            # de re-publicar. Sin minutos se mantiene el interruptor de un paso.
            if len(partes) == 3:
                minutos, motivo = W.minutos_de(partes[2])
                if motivo:
                    return Orden("", "", "", "", "", codigo=2, motivo=motivo)
                return Orden(accion="ocultar", minutos=minutos, **base)
            if len(partes) != 2:
                return Orden(
                    "", "", "", "", "",
                    codigo=2,
                    motivo=(
                        f"uso: {comando} {clave} [minutos] "
                        f"({W.MIN_MINUTOS}-{W.MAX_MINUTOS})"
                    ),
                )
            return Orden(accion="ocultar", **base)
        if len(partes) != 2:
            return Orden(
                "", "", "", "", "",
                codigo=2,
                motivo=f"uso: {comando} {clave} (sin argumentos adicionales)",
            )
        if comando == "/estado":
            return Orden(accion="estado", **base)
        nonce = str(int(ahora))
        return Orden(
            accion="preparar",
            token=_token_esperado(chat_id, clave, nonce, secreto),
            **base,
        )

    # /confirmar: exige exactamente el token del dry-run y dentro de la ventana.
    if len(partes) != 3:
        return Orden("", "", "", "", "", codigo=2, motivo=f"uso: /confirmar {clave} <token>")
    if not _verificar_token(chat_id, clave, partes[2], config, ahora, secreto):
        return Orden(
            "", "", "", "", "",
            codigo=2,
            motivo=f"token ausente, incorrecto o caducado; vuelve a /publicar {clave}",
        )
    return Orden(accion="confirmar", token=partes[2], **base)


def preparar(
    chat_id: int, texto: str, config: dict, secreto: str, ahora: float | None = None
) -> Orden:
    """Parsea un comando fijo y devuelve una orden validada o un error.

    Formatos aceptados (sin argumentos extra, sin texto libre):
        /publicar <clave>              /confirmar <clave> <token>
        /ocultar <clave>               /estado <clave>

    `<clave>` es un curso (`s02`, `s03`) o un repositorio con interruptor
    (`electronica`). `/estado` sólo aplica a repositorios.
    """
    ahora = time.time() if ahora is None else ahora
    if not _chat_autorizado(chat_id, config):
        return Orden("", "", "", "", "", codigo=3, motivo="chat no autorizado")

    partes = (texto or "").strip().split()
    if len(partes) < 2 or partes[0] not in ("/publicar", "/confirmar", "/ocultar", "/estado"):
        return Orden(
            "", "", "", "", "",
            codigo=2,
            motivo=(
                f"comando no reconocido; usa /publicar {DESTINOS_ADMITIDOS}, "
                f"/confirmar <clave> <token>, /ocultar {DESTINOS_ADMITIDOS} "
                f"o /estado {REPOS_ADMITIDOS}"
            ),
        )
    comando, clave = partes[0], partes[1]
    if clave in REPOS:
        return _preparar_repo(comando, clave, partes, chat_id, config, secreto, ahora)

    datos = CURSOS.get(clave)
    if datos is None:
        return Orden(
            "", "", "", "", "",
            codigo=2,
            motivo=f"destino {clave!r} no permitido; disponibles: {DESTINOS_ADMITIDOS}",
        )
    if comando == "/estado":
        return Orden(
            "", "", "", "", "",
            codigo=2,
            motivo=(
                f"uso: /estado {REPOS_ADMITIDOS} "
                f"(los cuestionarios se revisan con /publicar {clave})"
            ),
        )

    if comando == "/publicar":
        if len(partes) != 2:
            return Orden(
                "", "", "", "", "",
                codigo=2,
                motivo=f"uso: /publicar {clave} (sin argumentos adicionales)",
            )
        nonce = str(int(ahora))
        return Orden(
            "preparar",
            clave,
            datos["web_dir"],
            datos["repo"],
            datos["etiqueta"],
            token=_token_esperado(chat_id, clave, nonce, secreto),
        )

    # /ocultar: un solo paso, sin token. Sólo cambia visibilidad; NO hace push
    # ni toca el contenido, así que no hay dry-run que revisar.
    if comando == "/ocultar":
        if len(partes) == 3:
            # La ventana con recordatorio está implementada sobre el
            # interruptor de repositorios (`flujo_visibilidad_repo.py`). Los
            # cuestionarios se ocultan por otra ruta, así que aceptar el número
            # aquí sería un recordatorio que nunca se programa: se rechaza
            # diciéndolo, en vez de ignorarlo en silencio.
            return Orden(
                "", "", "", "", "",
                codigo=2,
                motivo=(
                    f"la ventana con recordatorio sólo aplica a {REPOS_ADMITIDOS}; "
                    f"/ocultar {clave} es de un solo paso (sin minutos)"
                ),
            )
        if len(partes) != 2:
            return Orden(
                "", "", "", "", "",
                codigo=2,
                motivo=f"uso: /ocultar {clave} (sin argumentos adicionales)",
            )
        return Orden(
            "ocultar", clave, datos["web_dir"], datos["repo"], datos["etiqueta"]
        )

    # /confirmar: exige exactamente el token del dry-run y dentro de la ventana.
    if len(partes) != 3:
        return Orden(
            "", "", "", "", "",
            codigo=2,
            motivo=f"uso: /confirmar {clave} <token>",
        )
    if not _verificar_token(chat_id, clave, partes[2], config, ahora, secreto):
        return Orden(
            "", "", "", "", "",
            codigo=2,
            motivo=f"token ausente, incorrecto o caducado; vuelve a /publicar {clave}",
        )
    return Orden(
        "confirmar", clave, datos["web_dir"], datos["repo"], datos["etiqueta"], token=partes[2]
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


def comando_visibilidad(orden: Orden) -> list[str]:
    """argv del orquestador del interruptor de visibilidad (sin shell)."""
    accion = {
        "preparar": "preparar",
        "confirmar": "publicar",
        "ocultar": "ocultar",
        "estado": "estado",
    }[orden.accion]
    return [
        PYTHON,
        str(FLUJO_VISIBILIDAD),
        "--repo",
        orden.repo,
        "--accion",
        accion,
        "--json",
        "--no-alert",
    ]


def _ejecutar(argv: list[str], orden: Orden, timeout: int) -> dict:
    """Corre el orquestador y normaliza su salida JSON a un dict."""
    try:
        proc = subprocess.run(
            argv, cwd=RAIZ, capture_output=True, text=True, timeout=timeout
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


def ejecutar_orden(orden: Orden, timeout: int = 900) -> dict:
    """Ejecuta la orden ya validada y devuelve un dict serializable.

    Es el único punto con efectos externos. Además del cambio de visibilidad,
    mantiene la ventana de ocultación: la abre si el `/ocultar` traía minutos y
    la cancela si un `/confirmar` deja el repo público (si no, re-publicar a mano
    antes del plazo produciría un recordatorio falso).
    """
    if orden.codigo:
        return {"status": "error", "code": orden.codigo, "message": orden.motivo}
    if orden.objeto != "repo":
        return _ejecutar(comando_publicar(orden), orden, timeout)

    resultado = _ejecutar(comando_visibilidad(orden), orden, timeout)
    if resultado.get("code") != 0:
        return resultado

    if orden.accion == "ocultar" and orden.minutos:
        # `None` si no se pudo persistir: el resumen lo dice en vez de prometer
        # un aviso que no existe.
        resultado["ventana"] = W.registrar(
            clave=orden.curso,
            repo=orden.repo,
            etiqueta=orden.etiqueta,
            chat_id=orden.chat_id,
            minutos=orden.minutos,
            ahora=time.time(),
        )
    elif W.debe_cancelar(orden.accion, resultado):
        W.descartar(orden.curso)
    elif orden.accion == "estado":
        # `/estado` es la pregunta «¿cuánto queda?» durante la ventana de
        # exámenes. Se adjunta la ventana anotada (si hay) para que el resumen
        # pueda decir cuántos minutos faltan sin volver a leer el disco, y la
        # ocultación programada (si la hay) para que se pueda verificar desde el
        # celular que el cierre automático está armado.
        estado = W.cargar()
        ventana = W.ventana_de(estado, orden.curso)
        if ventana is not None:
            ventana["restante"] = W.minutos_restantes(ventana, time.time())
            resultado["ventana"] = ventana
        programada = W.programada_de(estado, orden.curso)
        if programada is not None:
            resultado["programada"] = programada
    return resultado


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


def _resumen_repo(orden: Orden, resultado: dict) -> str:
    """Mensaje del interruptor de visibilidad: corto y sin datos personales."""
    code = resultado.get("code", 1)
    if orden.accion == "estado":
        if code != 0:
            return f"❌ No pude leer el estado: {resultado.get('message', 'error')}"
        lineas = [
            f"ℹ️ {orden.etiqueta}",
            f"Repo: {orden.repo}",
            f"Visibilidad: {resultado.get('visibilidad', '?')}",
            f"Último push: {resultado.get('ultimo_push') or 'desconocido'}",
        ]
        ventana = resultado.get("ventana")
        programada = resultado.get("programada")
        if isinstance(programada, dict):
            lineas.append(W.mensaje_programada(programada))
        if isinstance(ventana, dict):
            clave = ventana.get("clave") or orden.curso
            restante = int(ventana.get("restante", 0))
            if restante > 0:
                lineas.append(
                    f"Recordatorio: quedan {restante} min; al vencer te aviso "
                    f"por aquí (/confirmar lo cancela)"
                )
            else:
                # Vencida y aún anotada: el aviso sale en el próximo ciclo del
                # bucle, o ya salió y sólo falta re-publicar.
                lineas.append(
                    f"Ventana cumplida: toca /publicar {clave} y "
                    f"/confirmar {clave} <token>"
                )
        return "\n".join(lineas)
    if orden.accion == "preparar":
        barrera = resultado.get("barrera") or {}
        if code != 0 or (barrera and not barrera.get("permitido")):
            motivos = " ".join(
                barrera.get("motivos") or [resultado.get("message", "error")]
            )
            return (
                f"🚫 Bloqueado — {orden.etiqueta}\n"
                f"{motivos}\n"
                "No se emite token: corrígelo y vuelve a /publicar electronica."
            )
        if resultado.get("cambios") is False:
            visibilidad = resultado.get("visibilidad_actual", "public")
            lineas = [
                f"ℹ️ {orden.etiqueta} ya está "
                f"{'público' if visibilidad == 'public' else 'privado'}; nada que hacer."
            ]
            barrera = resultado.get("barrera") or {}
            hallazgos = list(barrera.get("motivos") or []) + list(barrera.get("avisos") or [])
            if hallazgos:
                # El dry-run es también la pregunta «¿es seguro que esto siga
                # público?». Si no se muestran los hallazgos, la barrera existe
                # pero nadie la lee, que es como no tenerla.
                lineas.append("Exposición actual del repo:")
                lineas.extend(f"• {hallazgo}" for hallazgo in hallazgos)
            return "\n".join(lineas)
        avisos = " | ".join(barrera.get("avisos") or []) or "sin avisos"
        return (
            f"✅ Dry-run listo — {orden.etiqueta}\n"
            f"Visibilidad actual: {resultado.get('visibilidad_actual', 'private')}\n"
            f"Barrera: {barrera.get('resumen', 'sin hallazgos')}\n"
            f"Avisos: {avisos}\n"
            f"Para publicar: /confirmar {orden.curso} {orden.token}"
        )
    if orden.accion == "ocultar":
        if code != 0:
            return f"❌ No pude ocultar el repo: {resultado.get('message', 'error')}"
        lineas = [
            f"✅ Oculto — {orden.etiqueta}",
            f"Repo: {orden.repo} · visibilidad: private",
            "La URL responde 404. No se subió contenido.",
        ]
        if orden.minutos:
            ventana = resultado.get("ventana")
            if isinstance(ventana, dict):
                lineas.append(
                    f"⏰ Recordatorio programado: {orden.minutos} min "
                    f"(vence {W.instante(ventana.get('vence', 0))}). Te aviso por aquí."
                )
            else:
                # Prometer un aviso que no se pudo guardar sería peor que no
                # ofrecerlo: el repo quedaría privado y nadie avisaría.
                lineas.append(
                    "⚠️ No pude guardar el recordatorio; acuérdate de "
                    f"/publicar {orden.curso} al terminar."
                )
        return "\n".join(lineas)
    # confirmar -> publicar
    if code != 0:
        barrera = resultado.get("barrera") or {}
        if barrera and not barrera.get("permitido", True):
            return (
                f"🚫 Bloqueado — {orden.etiqueta}\n"
                + " ".join(barrera.get("motivos") or [])
            )
        return f"❌ Falló el cambio a público: {resultado.get('message', 'error')}"
    if resultado.get("cambios") is False:
        return f"ℹ️ {orden.etiqueta} ya estaba público; no hubo que cambiar nada."
    return (
        f"✅ Público — {orden.etiqueta}\n"
        f"Repo: {orden.repo} · visibilidad: {resultado.get('visibilidad', 'public')}\n"
        f"URL: https://github.com/{orden.repo}"
    )


def resumen_telegram(orden: Orden, resultado: dict) -> str:
    """Texto corto para Telegram; nunca incluye la clave ni rutas privadas."""
    if orden.codigo:
        return f"❌ {orden.motivo}"
    if orden.objeto == "repo":
        return _resumen_repo(orden, resultado)
    if resultado.get("code", 1) != 0:
        return f"❌ Falló la publicación: {resultado.get('message', 'error')}"
    if orden.accion == "preparar":
        archivos = resultado.get("archivos", [])
        nombres = ", ".join(item.get("archivo", "?") for item in archivos)
        return (
            f"✅ Dry-run listo — {orden.etiqueta}\n"
            f"Archivos (solo alumno): {nombres or 'ninguno'}\n"
            f"Para publicar: /confirmar {orden.curso} {orden.token}"
        )
    if orden.accion == "ocultar":
        return (
            f"✅ Oculto — {orden.etiqueta}\n"
            f"Repo: {orden.repo} · visibilidad: private\n"
            "La URL responde 404. No se subió contenido."
        )
    visibilidad = resultado.get("visibilidad", "?")
    return (
        f"✅ Publicado — {orden.etiqueta}\n"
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
