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
4 fallo del publicador · 5 directiva de vocabulario inservible.

Desde 2026-12-10 el vocabulario NO es una constante de este módulo: se lee de
`directives/telegram_publicar_cuestionario.yaml` (`allowed_courses`) y de
`directives/visibilidad_repo_telegram.yaml` (`repositorios`) en cada orden, con
caché por (mtime, tamaño). Antes, añadir un curso exigía reiniciar el servicio
porque el `import` congela el diccionario en memoria; ahora editar la directiva
basta y el siguiente comando ya ve la clave. Si el YAML está roto se conserva la
última versión buena y el aviso viaja en la respuesta (ver `cargar_vocabulario`).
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
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import ventana_visibilidad as W  # noqa: E402

PYTHON = sys.executable
FLUJO_PUBLICAR = RAIZ / "flujo_publicar_cuestionario.py"
FLUJO_VISIBILIDAD = RAIZ / "flujo_visibilidad_repo.py"

# ---------------------------------------------------------------------------
# Vocabulario: la DIRECTIVA es el dato, este módulo sólo lo interpreta.
#
# Hasta v3.4.0 el vocabulario eran las constantes `CURSOS`/`REPOS` y la
# directiva un espejo que un test comparaba. Como el gateway es un proceso de
# vida larga, añadir un curso obligaba a reiniciar el servicio: el `import`
# ocurre una vez y el diccionario queda congelado en memoria (y el regex de
# `reenviar_a_sesion` compilado con las claves viejas). Desde v3.5.0 el mapa se
# lee de las directivas con caché por (mtime, tamaño). No hay una segunda copia
# del vocabulario en Python: si algo no está en el YAML, no existe.
# ---------------------------------------------------------------------------

DIRECTIVA_CUESTIONARIOS = RAIZ / "directives" / "telegram_publicar_cuestionario.yaml"
DIRECTIVA_REPOS = RAIZ / "directives" / "visibilidad_repo_telegram.yaml"

_CLAVE_VALIDA = re.compile(r"[a-z0-9_]+")
_REPO_VALIDO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")

_VACIO: dict = {"cursos": {}, "repos": {}, "error": ""}
_CACHE: dict = {"huella": None, "vocabulario": _VACIO}


class VocabularioError(ValueError):
    """La directiva no se puede interpretar; la orden debe rechazarse."""


def _validar_destino(
    clave, datos, *, etiquetas: tuple[str, ...], exige_web_dir: bool
) -> dict:
    """Normaliza y valida un destino del vocabulario (curso o repo)."""
    if not isinstance(clave, str) or not _CLAVE_VALIDA.fullmatch(clave):
        raise VocabularioError(
            f"clave {clave!r} inválida: sólo minúsculas, dígitos y guion bajo"
        )
    if not isinstance(datos, dict):
        raise VocabularioError(
            f"{clave}: se esperaba un mapa, llegó {type(datos).__name__}"
        )
    repo = str(datos.get("repo") or "").strip()
    if not _REPO_VALIDO.fullmatch(repo):
        raise VocabularioError(f"{clave}: `repo` debe ser owner/nombre, llegó {repo!r}")
    etiqueta = ""
    for campo in etiquetas:
        etiqueta = str(datos.get(campo) or "").strip()
        if etiqueta:
            break
    destino = {"repo": repo, "etiqueta": etiqueta or clave}
    if exige_web_dir:
        web_dir = str(datos.get("web_dir") or "").strip()
        if not web_dir:
            raise VocabularioError(f"{clave}: falta `web_dir`")
        ruta = Path(web_dir)
        if ruta.is_absolute() or ".." in ruta.parts:
            raise VocabularioError(
                f"{clave}: `web_dir` debe ser relativo y sin `..`, llegó {web_dir!r}"
            )
        destino["web_dir"] = web_dir
    return destino


def validar_cursos(cursos_raw) -> dict:
    """Valida la sección `allowed_courses` de la directiva de cuestionarios."""
    if not isinstance(cursos_raw, dict) or not cursos_raw:
        raise VocabularioError(
            "la directiva de cuestionarios no declara `allowed_courses` o está vacía"
        )
    return {
        clave: _validar_destino(
            clave, datos, etiquetas=("label", "etiqueta"), exige_web_dir=True
        )
        for clave, datos in cursos_raw.items()
    }


def validar_repositorios(repos_raw) -> dict:
    """Valida la sección `repositorios` de la directiva de visibilidad."""
    if not isinstance(repos_raw, dict) or not repos_raw:
        raise VocabularioError(
            "la directiva de visibilidad no declara `repositorios` o está vacía"
        )
    return {
        clave: _validar_destino(
            clave, datos, etiquetas=("etiqueta", "label"), exige_web_dir=False
        )
        for clave, datos in repos_raw.items()
    }


def vocabulario_de(datos_cuestionarios, datos_repos) -> dict:
    """Construye `{cursos, repos, error}` desde dos directivas ya parseadas.

    Función pura (sin E/S ni caché): es la que fijan las pruebas. Los cursos
    declaran `web_dir`, `repo` y una etiqueta (`label` en la directiva); los
    repositorios `repo` y `etiqueta`.
    """
    cursos = validar_cursos((datos_cuestionarios or {}).get("allowed_courses"))
    repos = validar_repositorios((datos_repos or {}).get("repositorios"))
    repetidas = sorted(set(cursos) & set(repos))
    if repetidas:
        raise VocabularioError(
            f"la misma clave está en cursos y repositorios: {repetidas} "
            "(un mensaje no podría decidir a cuál se refiere)"
        )
    return {"cursos": cursos, "repos": repos, "error": ""}


def _huella(rutas: tuple) -> tuple:
    """(ruta, mtime_ns, tamaño) de cada directiva: la clave de la caché."""
    huella = []
    for ruta in rutas:
        estado = Path(ruta).stat()
        huella.append((str(ruta), estado.st_mtime_ns, estado.st_size))
    return tuple(huella)


def cargar_vocabulario(*, rutas=None, forzar: bool = False) -> dict:
    """Lee el vocabulario de las directivas: `{cursos, repos, error}`.

    Relee cuando cambia la (mtime, tamaño) de algún fichero, así que editar el
    YAML surte efecto en la siguiente orden sin reiniciar el servicio. Nunca
    lanza: si el fichero no se puede interpretar devuelve la **última versión
    buena** con `error` explicando el fallo, porque quedarse mudo antes de un
    examen es peor que operar con el vocabulario anterior. Sin ninguna versión
    buena no hay destinos y `preparar()` rechaza con código 5.

    `rutas` y `forzar` existen para las pruebas: permiten apuntar a un
    directorio temporal sin tocar la caché del proceso real.
    """
    rutas = tuple(rutas or (DIRECTIVA_CUESTIONARIOS, DIRECTIVA_REPOS))
    try:
        huella = _huella(rutas)
    except OSError as exc:
        return {**_CACHE["vocabulario"], "error": f"no se pudo leer la directiva: {exc}"}
    if not forzar and huella == _CACHE["huella"]:
        return dict(_CACHE["vocabulario"])
    try:
        datos = [
            yaml.safe_load(Path(ruta).read_text(encoding="utf-8")) for ruta in rutas
        ]
        vocabulario = vocabulario_de(datos[0], datos[1])
    except (OSError, yaml.YAMLError, VocabularioError) as exc:
        return {
            **_CACHE["vocabulario"],
            "error": f"directiva inválida, uso la última buena: {exc}",
        }
    _CACHE.update(huella=huella, vocabulario=vocabulario)
    return dict(vocabulario)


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
    #: Aviso para el operador cuando la orden se resolvió con la última versión
    #: buena de la directiva porque la actual no se pudo leer. Vacío = todo bien.
    aviso: str = ""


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
    repos: dict[str, dict[str, str]],
) -> Orden:
    """Órdenes del interruptor de visibilidad del repositorio.

    `/ocultar` y `/estado` son de un paso (el primero no sube contenido y el
    segundo no cambia nada). `/publicar` emite token; `/confirmar` lo exige.
    """
    datos = repos[clave]
    repos_admitidos = ", ".join(repos)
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


def _preparar(
    chat_id: int,
    texto: str,
    config: dict,
    secreto: str,
    ahora: float,
    vocabulario: dict,
) -> Orden:
    """Cuerpo del parser: recibe el vocabulario ya cargado (sin E/S)."""
    if not _chat_autorizado(chat_id, config):
        return Orden("", "", "", "", "", codigo=3, motivo="chat no autorizado")

    cursos = vocabulario.get("cursos") or {}
    repos = vocabulario.get("repos") or {}
    if not cursos or not repos:
        # Sin una sola versión buena de la directiva no se acepta nada: un
        # vocabulario vacío convertiría cualquier clave en "no permitida" sin
        # decir por qué.
        return Orden(
            "", "", "", "", "",
            codigo=5,
            motivo=vocabulario.get("error")
            or "la directiva no declara destinos (allowed_courses / repositorios)",
        )
    destinos_admitidos = ", ".join([*cursos, *repos])
    repos_admitidos = ", ".join(repos)

    partes = (texto or "").strip().split()
    if len(partes) < 2 or partes[0] not in ("/publicar", "/confirmar", "/ocultar", "/estado"):
        return Orden(
            "", "", "", "", "",
            codigo=2,
            motivo=(
                f"comando no reconocido; usa /publicar {destinos_admitidos}, "
                f"/confirmar <clave> <token>, /ocultar {destinos_admitidos} "
                f"o /estado {repos_admitidos}"
            ),
        )
    comando, clave = partes[0], partes[1]
    if clave in repos:
        return _preparar_repo(
            comando, clave, partes, chat_id, config, secreto, ahora, repos
        )

    datos = cursos.get(clave)
    if datos is None:
        return Orden(
            "", "", "", "", "",
            codigo=2,
            motivo=f"destino {clave!r} no permitido; disponibles: {destinos_admitidos}",
        )
    if comando == "/estado":
        return Orden(
            "", "", "", "", "",
            codigo=2,
            motivo=(
                f"uso: /estado {repos_admitidos} "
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
                    f"la ventana con recordatorio sólo aplica a {repos_admitidos}; "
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


def preparar(
    chat_id: int,
    texto: str,
    config: dict,
    secreto: str,
    ahora: float | None = None,
    *,
    vocabulario: dict | None = None,
) -> Orden:
    """Parsea un comando fijo y devuelve una orden validada o un error.

    Formatos aceptados (sin argumentos extra, sin texto libre):
        /publicar <clave>              /confirmar <clave> <token>
        /ocultar <clave>               /estado <clave>

    `<clave>` es un curso (`s02`, `s03`, `lab2_s02`) o un repositorio con
    interruptor (`electronica`); cuáles existen lo declara la directiva, no este
    módulo. `/estado` sólo aplica a repositorios.

    El vocabulario se resuelve aquí (con caché por mtime), de modo que un curso
    añadido al YAML funciona en el siguiente mensaje sin reiniciar el servicio.
    `vocabulario` permite inyectarlo en las pruebas sin tocar disco.
    """
    ahora = time.time() if ahora is None else ahora
    voc = vocabulario if vocabulario is not None else cargar_vocabulario()
    orden = _preparar(chat_id, texto, config, secreto, ahora, voc)
    if orden.codigo == 5 or not voc.get("error"):
        return orden
    # Se resolvió con la última versión buena: el operador debe saberlo, porque
    # el comando funciona pero puede no ver una clave recién añadida.
    return replace(orden, aviso=str(voc["error"]))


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
    vocabulario: dict | None = None,
) -> tuple[Orden, dict]:
    """Valida y ejecuta una orden en un solo punto (modo directo del gateway).

    Es la única función que debe llamar el orquestador de Telegram: concentra
    el parser y el efecto externo para que el gateway siga siendo delgado.
    `ejecutar` permite inyectar un executor falso en las pruebas (sin red) y
    `vocabulario` un mapa fijo (sin leer la directiva).
    """
    orden = preparar(
        chat_id, texto, config, secreto, ahora=ahora, vocabulario=vocabulario
    )
    if orden.codigo:
        return orden, {
            "status": "error",
            "code": orden.codigo,
            "message": orden.motivo,
            "aviso": orden.aviso,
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
    # El vocabulario se lee de la directiva (no de una constante): si se añade un
    # curso, el puente legado lo admite sin reiniciar el gateway.
    vocabulario = cargar_vocabulario()
    cursos = vocabulario.get("cursos") or {}
    if not cursos:
        return {
            "status": "error",
            "code": 5,
            "message": vocabulario.get("error") or "la directiva no declara cursos",
        }
    cursos_admitidos = ", ".join(cursos)
    patron = "(?:" + "|".join(re.escape(curso) for curso in cursos) + ")"
    # Barrera: sólo se reenvían los dos comandos canónicos, nunca texto libre.
    if not (
        re.fullmatch(rf"/publicar {patron}", texto)
        or re.fullmatch(rf"/confirmar {patron} [0-9a-f]{{16}}", texto)
        or re.fullmatch(rf"/ocultar {patron}", texto)
    ):
        return {
            "status": "error",
            "code": 2,
            "message": (
                f"solo se reenvían /publicar {cursos_admitidos}, "
                f"/confirmar <curso> <token> o /ocultar {cursos_admitidos}"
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
    """Texto corto para Telegram; nunca incluye la clave ni rutas privadas.

    Si la orden se resolvió con la última versión buena de la directiva (la
    actual estaba rota), el aviso viaja al final: el comando funciona, pero el
    operador debe saber que puede no ver una clave recién añadida.
    """
    texto = _resumen(orden, resultado)
    if orden.aviso:
        texto = f"{texto}\n⚠️ {orden.aviso}"
    return texto


def _resumen(orden: Orden, resultado: dict) -> str:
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
