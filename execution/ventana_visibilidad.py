#!/usr/bin/env python3
"""Capa 3: ventana de ocultación de un repo, con recordatorio de re-publicación.

`/ocultar electronica 60` hace dos cosas: oculta el repo (un paso, como siempre)
y anota una ventana de 60 minutos. Mientras el servicio de Telegram sigue
haciendo *long polling*, consulta `vencidas()` en cada ciclo y, cuando el plazo
vence, manda el recordatorio al mismo chat que pidió el cierre.

Por qué el recordatorio no lleva token
--------------------------------------
El token de `/confirmar` es un HMAC de `chat|clave|nonce` con una ventana de 900 s:
uno emitido al ocultar habría caducado mucho antes de que termine la ventana de
60 minutos. Además, el token autoriza un cambio a público *medido en ese momento*;
adelantarlo sería autorizar una barrera que nadie corrió. Por eso el recordatorio
sólo recuerda que hay que escribir `/publicar electronica`.

Estado
------
`.tmp/visibilidad_ventanas.json`, una vista derivada y borrable (el nombre no
empieza por `run_state_`, así que `estado_sesion.py` no la confunde con una vista
de corrida ni la purga):

    {"ventanas": {"electronica": {"clave": ..., "repo": ..., "etiqueta": ...,
                                  "chat_id": ..., "minutos": 60,
                                  "oculta_en": <epoch>, "vence": <epoch>}}}

La escritura es la de `run_state.escribir_vista` (temporal + fsync + rename), no
una segunda implementación del mismo baile.

Funciones puras: `minutos_de`, `crear`, `anotar`, `quitar`, `vencidas`,
`debe_cancelar`, `mensaje_recordatorio`. Con efectos: `cargar`, `guardar`,
`registrar`, `descartar` (sólo tocan el fichero indicado).
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

EXECUTION_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EXECUTION_DIR))

from run_state import escribir_vista  # noqa: E402

RAIZ = EXECUTION_DIR.parent
RUTA_POR_DEFECTO = RAIZ / ".tmp" / "visibilidad_ventanas.json"

#: Límites de la ventana. Uno como mínimo: un 0 sería un recordatorio que vence
#: antes de que el mensaje de confirmación llegue al chat. 1440 (24 h) es el
#: techo razonable para una jornada de exámenes; por encima, el operador está
#: usando el interruptor como modo permanente y eso es otra conversación.
MIN_MINUTOS = 1
MAX_MINUTOS = 1440


def minutos_de(texto: str) -> tuple[int | None, str]:
    """Interpreta el argumento de minutos. Devuelve `(minutos, motivo)`.

    Sólo dígitos ASCII: `int()` acepta `" 60"`, `"+60"`, `"6_0"` y `"60\\n"`, y
    un parser de comandos no debe ser más permisivo que el vocabulario que
    declara. Un `motivo` no vacío significa rechazo (y `minutos` es `None`).
    """
    crudo = (texto or "").strip()
    if not crudo.isascii() or not crudo.isdigit():
        return None, (
            f"minutos inválidos: {texto!r}; escribe un entero entre "
            f"{MIN_MINUTOS} y {MAX_MINUTOS}"
        )
    minutos = int(crudo)
    if not MIN_MINUTOS <= minutos <= MAX_MINUTOS:
        return None, (
            f"minutos fuera de rango: {minutos}; usa entre {MIN_MINUTOS} "
            f"y {MAX_MINUTOS}"
        )
    return minutos, ""


def crear(
    clave: str,
    repo: str,
    etiqueta: str,
    chat_id: int,
    minutos: int,
    ahora: float,
) -> dict:
    """Ventana nueva. El vencimiento es una función de `ahora`, no del reloj."""
    if not MIN_MINUTOS <= int(minutos) <= MAX_MINUTOS:
        raise ValueError(f"minutos fuera de rango: {minutos}")
    oculta_en = float(ahora)
    return {
        "clave": clave,
        "repo": repo,
        "etiqueta": etiqueta,
        "chat_id": int(chat_id),
        "minutos": int(minutos),
        "oculta_en": oculta_en,
        "vence": oculta_en + int(minutos) * 60,
    }


def _solo_ventanas(estado: dict) -> dict[str, dict]:
    ventanas = (estado or {}).get("ventanas")
    return ventanas if isinstance(ventanas, dict) else {}


def anotar(estado: dict, ventana: dict) -> dict:
    """Devuelve un estado NUEVO con la ventana de esa clave (reemplaza la previa).

    Puro: no muta el argumento. Un `/ocultar electronica 90` sobre una ventana de
    60 pendiente la sustituye; quedarse con la más corta avisaría demasiado
    pronto y quedarse con la más larga perdería el cierre que el usuario pidió.
    """
    nuevo = dict(estado or {})
    ventanas = dict(_solo_ventanas(estado))
    ventanas[str(ventana["clave"])] = dict(ventana)
    nuevo["ventanas"] = ventanas
    nuevo.pop("_problema", None)
    return nuevo


def quitar(estado: dict, clave: str) -> dict:
    """Devuelve un estado NUEVO sin la ventana de esa clave. Puro."""
    nuevo = dict(estado or {})
    ventanas = dict(_solo_ventanas(estado))
    ventanas.pop(str(clave), None)
    nuevo["ventanas"] = ventanas
    return nuevo


def vencidas(estado: dict, ahora: float) -> list[dict]:
    """Ventanas cuyo plazo ya se cumplió, ordenadas por vencimiento y clave.

    El borde es `vence <= ahora`: a la hora exacta el plazo está cumplido. El
    orden es estable (no depende del orden de inserción del dict) para que dos
    vencidas a la vez salgan siempre en el mismo orden.
    """
    lista = [
        dict(ventana)
        for ventana in _solo_ventanas(estado).values()
        if isinstance(ventana, dict) and float(ventana.get("vence", 0)) <= float(ahora)
    ]
    lista.sort(key=lambda v: (float(v.get("vence", 0)), str(v.get("clave", ""))))
    return lista


def ventana_de(estado: dict, clave: str) -> dict | None:
    """La ventana anotada para esa clave, o `None`. Puro.

    Devuelve una copia: quien la formatee puede añadirle campos derivados (por
    ejemplo los minutos restantes) sin tocar el estado en memoria.
    """
    ventana = _solo_ventanas(estado).get(str(clave))
    return dict(ventana) if isinstance(ventana, dict) else None


def minutos_restantes(ventana: dict, ahora: float) -> int:
    """Minutos que faltan, redondeando hacia arriba. 0 si ya venció. Puro.

    `ceil` y no `floor` a propósito: con 30 s por delante decir «queda 1 min» es
    cierto y decir «queda 0 min» suena a que ya venció. Al revés que `vencidas`,
    aquí no hay borde ambiguo: si queda algo, queda.
    """
    faltan = float(ventana.get("vence", 0)) - float(ahora)
    if faltan <= 0:
        return 0
    return int(-(-faltan // 60))


def debe_cancelar(accion: str, resultado: dict) -> bool:
    """True si la orden deja el repo público: la ventana ya no tiene sentido.

    Sin esto, re-publicar a mano antes del plazo produciría un recordatorio
    falso («sigue privado») cinco minutos después de haberlo publicado.
    """
    return (
        accion == "confirmar"
        and int(resultado.get("code", 1)) == 0
        and resultado.get("visibilidad") == "public"
    )


def _instante(epoch: float) -> str:
    momento = datetime.fromtimestamp(float(epoch), tz=timezone.utc)
    return momento.strftime("%Y-%m-%d %H:%M UTC")


def mensaje_recordatorio(ventana: dict) -> str:
    """Texto del aviso. Sin token y sin rutas: sólo qué hacer a continuación.

    Sin marcas de markdown a propósito: el gateway envía estos mensajes con
    `parse_mode=None`, así que los asteriscos se verían literales.
    """
    clave = ventana.get("clave", "?")
    etiqueta = ventana.get("etiqueta") or ventana.get("repo", "?")
    minutos = ventana.get("minutos", "?")
    return (
        f"⏰ Ventana cumplida — {etiqueta}\n"
        f"Se ocultó hace {minutos} min y el plazo venció a las "
        f"{_instante(ventana.get('vence', 0))}.\n"
        "Sigue en private: la URL responde 404.\n"
        f"Para volver a público: /publicar {clave} y después "
        f"/confirmar {clave} <token>."
    )


def cargar(ruta: Path | None = None) -> dict:
    """Lee el estado. Un fichero ausente o roto NO tumba el gateway.

    Un estado corrupto devuelve `{"ventanas": {}, "_problema": "..."}`: se pierde
    el recordatorio (y se dice), pero el servicio sigue atendiendo comandos. Lo
    contrario —reventar el bucle de polling por un JSON a medias— dejaría el bot
    sordo justo cuando hay un repo oculto esperando volver a público.
    """
    destino = Path(ruta) if ruta is not None else RUTA_POR_DEFECTO
    try:
        datos = json.loads(destino.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"ventanas": {}}
    except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        return {"ventanas": {}, "_problema": f"estado ilegible ({exc})"}
    if not isinstance(datos, dict):
        return {"ventanas": {}, "_problema": "el estado no es un objeto JSON"}
    if not isinstance(datos.get("ventanas", {}), dict):
        return {"ventanas": {}, "_problema": "'ventanas' no es un objeto"}
    datos.setdefault("ventanas", {})
    return datos


def guardar(estado: dict, ruta: Path | None = None) -> bool:
    """Escribe el estado de forma atómica. Devuelve si lo consiguió."""
    destino = Path(ruta) if ruta is not None else RUTA_POR_DEFECTO
    limpio = {k: v for k, v in (estado or {}).items() if k != "_problema"}
    limpio.setdefault("ventanas", {})
    return escribir_vista(destino, limpio)


def registrar(
    clave: str,
    repo: str,
    etiqueta: str,
    chat_id: int,
    minutos: int,
    ahora: float,
    ruta: Path | None = None,
) -> dict | None:
    """Anota la ventana y la persiste. `None` si no se pudo guardar.

    Devolver `None` importa: quien llama debe decir «no pude programar el
    recordatorio», no callarse. Un aviso que se cree programado y no existe es
    peor que no ofrecerlo.
    """
    ventana = crear(clave, repo, etiqueta, chat_id, minutos, ahora)
    estado = anotar(cargar(ruta), ventana)
    if not guardar(estado, ruta):
        return None
    return ventana


def descartar(clave: str, ruta: Path | None = None) -> bool:
    """Quita la ventana de esa clave. Idempotente: no falla si no existía."""
    estado = cargar(ruta)
    if str(clave) not in _solo_ventanas(estado):
        return True
    return guardar(quitar(estado, clave), ruta)
