#!/usr/bin/env python3
"""Capa 3: ¿se puede confiar en el reloj de este equipo?

El porqué (fallo real, 2026-12-07)
---------------------------------
S03 se cerró **antes de tiempo**. El RTC del equipo venía declarado en hora
local (`RTC in local TZ: yes`) y además iba 1h53m adelantado sobre UTC, así que
al arrancar el reloj del sistema nace **5h53m en el futuro**. `systemd-timesyncd`
lo corrige en cuanto hay red, pero el gateway de Telegram ya había mirado la
hora en un ciclo anterior y disparó el cierre programado con un «ahora» que aún
no había llegado.

Ningún dato estaba mal: la ventana del examen era la correcta. Lo que estaba
mal era **confiar en `time.time()` sin preguntar si ese reloj ha sido
sincronizado**. Eso es lo que mide este módulo.

Qué se consulta
---------------
`timedatectl show -p NTPSynchronized --value` → `yes` / `no`. Es la propiedad
de systemd que responde exactamente la pregunta («¿el reloj del sistema está
sincronizado con una fuente de tiempo?»), y es la misma que mira `timedatectl`
al mostrar `System clock synchronized:`. No se consulta la hora, sólo si está
confirmada: comparar horas contra un servidor exigiría red y una tolerancia
arbitraria, y el kernel ya lo hace por nosotros.

Tres estados, no dos
--------------------
`True` (sincronizado), `False` (no sincronizado) y `None` (**no se pudo
preguntar**: sin `timedatectl`, error del subproceso, salida inesperada). El
tercero no es «fiable» ni «no fiable»: es «no lo sé», y quien decide
(`ventana_visibilidad.aplazar_cierre`) lo trata como no fiable porque actuar
sobre un reloj no verificado es justo el fallo que este módulo existe para
evitar.

Este módulo NO decide qué hacer con la respuesta: sólo la mide. La política
(esperar a NTP un máximo de `TOLERANCIA_RELOJ` y después cerrar igual, porque
dejar el examen público es peor que cerrar temprano) vive en
`execution/ventana_visibilidad.py`, que es pura y se prueba sin red.

Uso:
    python3 execution/reloj_sistema.py            # {"sincronizado": ..., "motivo": ...}
    python3 execution/reloj_sistema.py --silencioso   # sólo código de salida
Salida: 0 reloj sincronizado | 1 no sincronizado | 2 no se pudo verificar
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys

#: La consulta. `--value` devuelve `yes`/`no` sin el `NTPSynchronized=` delante.
COMANDO = ("timedatectl", "show", "-p", "NTPSynchronized", "--value")

#: Un `timedatectl` que no responde en 5 s no es una fuente de verdad: se trata
#: como «no se pudo verificar» en vez de bloquear el bucle de polling.
TIMEOUT_S = 5


def interpretar_salida(salida: str) -> tuple[bool | None, str]:
    """`yes`/`no` → `(True|False, "")`; cualquier otra cosa → `(None, motivo)`.

    Se aceptan mayúsculas y espacios de los extremos (`yes\\n`), porque la
    salida de una herramienta no es un dato tipado. Todo lo demás se rechaza en
    vez de adivinarse: un `maybe` interpretado como `True` reintroduciría el
    fallo que este módulo evita.
    """
    limpio = (salida or "").strip().lower()
    if limpio == "yes":
        return True, ""
    if limpio == "no":
        return (
            False,
            "el reloj del sistema no está sincronizado (NTP sin confirmar)",
        )
    return None, f"respuesta inesperada de timedatectl: {salida!r}"


def _ejecutar(comando: tuple[str, ...]) -> tuple[int, str]:
    """Corre el comando y devuelve `(código, stdout)`. Nunca lanza."""
    try:
        resultado = subprocess.run(
            list(comando),
            capture_output=True,
            text=True,
            timeout=TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return 127, f"{type(exc).__name__}: {exc}"
    return resultado.returncode, resultado.stdout or ""


def estado_reloj(ejecutar=None) -> dict:
    """`{"sincronizado": True|False|None, "motivo": str, "detalle": str}`.

    `ejecutar` inyectable para las pruebas (firma `(comando) -> (código, salida)`);
    en producción es `_ejecutar`. Un fallo del subproceso no se propaga: el
    bucle del gateway no puede caerse porque `timedatectl` no esté instalado.
    """
    correr = ejecutar or _ejecutar
    try:
        codigo, salida = correr(COMANDO)
    except Exception as exc:  # noqa: BLE001 — una sonda no puede tumbar el bucle
        return {
            "sincronizado": None,
            "motivo": f"la sonda del reloj lanzó: {exc}",
            "detalle": "",
        }
    detalle = (salida or "").strip()[:200]
    if int(codigo) != 0:
        return {
            "sincronizado": None,
            "motivo": f"no pude consultar el reloj (código {codigo}): {detalle}",
            "detalle": detalle,
        }
    sincronizado, motivo = interpretar_salida(salida)
    return {"sincronizado": sincronizado, "motivo": motivo, "detalle": detalle}


def reloj_fiable(ejecutar=None) -> tuple[bool, str]:
    """`(True, "")` sólo si NTP confirma el reloj. Cualquier duda es `False`.

    Es la forma que consume `ventana_visibilidad.ocultar_si_toca`: la política
    de qué hacer con un `False` no vive aquí.
    """
    estado = estado_reloj(ejecutar)
    if estado["sincronizado"] is True:
        return True, ""
    return False, estado["motivo"] or "el reloj del sistema no está confirmado"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Comprueba si el reloj del sistema está sincronizado (NTP)."
    )
    parser.add_argument(
        "--silencioso",
        action="store_true",
        help="no imprime nada; sólo devuelve el código de salida",
    )
    args = parser.parse_args(argv)
    estado = estado_reloj()
    if not args.silencioso:
        print(json.dumps(estado, ensure_ascii=False))
    if estado["sincronizado"] is True:
        return 0
    return 1 if estado["sincronizado"] is False else 2


if __name__ == "__main__":
    sys.exit(main())
