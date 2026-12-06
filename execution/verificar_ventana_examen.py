#!/usr/bin/env python3
"""Capa 3: comprueba que la ventana de un examen abrió de verdad.

Motivo: `/salud` **no** expone las horas de la ventana (deliberado: un alumno con
la página abierta podría leerlas). Así que `abierta:false` antes del examen y
`abierta:true` a la hora no se distinguen de un Worker con la ventana mal puesta
hasta que ya es tarde. Esta sonda lo mide y no consume el intento de nadie: envía
una entrega completa con una cédula **ficticia** (`V-00000000`), que el Worker
rechaza como «cédula no inscrita» **antes** de calificar y antes de escribir.

Por qué el cuerpo va completo y no vacío: en `src/index.js` la ventana se valida
primero, pero la nómina se valida **después** de `validarEntrega`. Un cuerpo vacío
se queda en «entrega inválida» (400) y nunca llega a la comprobación de cédula, de
modo que parecería sana sin haber probado nada.

Nunca se sondea con una cédula real: si la lista estuviera mal, la prueba
registraría una entrega falsa y consumiría el único intento de ese alumno.

Contrato:
- todas las ventanas abiertas y todas las sondas rechazadas -> 0
- alguna ventana cerrada (con el examen ya empezado)      -> 2
- alguna sonda ACEPTADA (una cédula ajena podría entregar) -> 3
- algún `/salud` no coincide con lo desplegado             -> 4
- el cuerpo de la sonda se rechaza (400), no la cédula     -> 5
- error de red o de otro tipo                              -> 1

Uso:
    python3 execution/verificar_ventana_examen.py \\
        --worker "rojo|https://cuestionarios-worker-s3.cero-agents.workers.dev|rol_rojo_cuestionario_s3|2" \\
        --worker "azul|https://cuestionarios-worker-s3-azul.cero-agents.workers.dev|rol_azul_cuestionario_s3|3" \\
        --json

`--worker` es `rol|url|cuestionario_id|inscritas_esperadas` (el 4.º campo puede
omitirse). Con `--avisar <chat_id>` manda además el resumen por Telegram.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

CEDULA_FICTICIA = "V-00000000"
NOMBRE_SONDA = "SONDA DE VENTANA"
JUSTIFICACION_SONDA = (
    "Sonda automática de la ventana del examen; no es una entrega de ningún alumno."
)

# Mensaje exacto que devuelve el Worker cuando la cédula no está en la nómina.
AJENA = "no inscrita"
CERRADA = "fuera de la ventana"


def construir_cuerpo(
    cedula: str = CEDULA_FICTICIA, cuestionario: str = "", total: int = 10, grupo: int = 1
) -> dict:
    """Entrega completa con una cédula ficticia: pasa `validarEntrega` y llega a la nómina."""
    return {
        "cuestionario": cuestionario,
        "nombre": NOMBRE_SONDA,
        "cedula": cedula,
        "grupo": grupo,
        "respuestas": {str(n): "A" for n in range(1, total + 1)},
        "justificaciones": {str(n): JUSTIFICACION_SONDA for n in range(1, total + 1)},
    }


def clasificar(http: int, error: str) -> str:
    """Traduce la respuesta del Worker a un veredicto.

    `ajena` es el resultado esperado: la cédula ficticia no está en la nómina.
    `aceptada` sería una avería grave: una cédula desconocida pudo entregar.
    """
    texto = (error or "").lower()
    if http == 200:
        return "aceptada"
    if http == 403 and AJENA in texto:
        return "ajena"
    if http == 403 and CERRADA in texto:
        return "cerrada"
    if http == 400:
        return "cuerpo"
    return "error"


def evaluar(resultados: list[dict]) -> tuple[int, list[str]]:
    """Devuelve `(código, problemas)` a partir de los resultados medidos."""
    problemas: list[str] = []
    veredictos = {r["veredicto"] for r in resultados}
    if "aceptada" in veredictos:
        for r in resultados:
            if r["veredicto"] == "aceptada":
                problemas.append(
                    f"{r['rol']}: una cédula ajena pudo entregar "
                    f"(HTTP {r['http']}) — la nómina no se aplicó"
                )
        return 3, problemas
    if "cerrada" in veredictos:
        for r in resultados:
            if r["veredicto"] == "cerrada":
                problemas.append(
                    f"{r['rol']}: la ventana NO está abierta ({r['error']})"
                )
        return 2, problemas
    if "cuerpo" in veredictos:
        for r in resultados:
            if r["veredicto"] == "cuerpo":
                problemas.append(
                    f"{r['rol']}: la sonda se rechazó por el cuerpo, no por la cédula "
                    f"({r['error']})"
                )
        return 5, problemas
    if "error" in veredictos:
        for r in resultados:
            if r["veredicto"] == "error":
                problemas.append(f"{r['rol']}: respuesta inesperada (HTTP {r['http']})")
        return 1, problemas
    for r in resultados:
        if r.get("inscritas_esperadas") is not None and r.get("inscritas") != r["inscritas_esperadas"]:
            problemas.append(
                f"{r['rol']}: /salud dice {r.get('inscritas')} inscritas, "
                f"se desplegaron {r['inscritas_esperadas']}"
            )
        if r.get("abierta") is not True:
            problemas.append(f"{r['rol']}: /salud dice abierta={r.get('abierta')!r}")
    return (4 if problemas else 0), problemas


def _pedir(url: str, datos: dict | None = None, timeout: int = 20) -> tuple[int, Any]:
    cuerpo = None
    cabeceras = {"Accept": "application/json", "User-Agent": "electronica-sonda/1"}
    if datos is not None:
        cuerpo = json.dumps(datos).encode("utf-8")
        cabeceras["Content-Type"] = "application/json"
    peticion = urllib.request.Request(url, data=cuerpo, headers=cabeceras, method="POST" if cuerpo else "GET")
    try:
        with urllib.request.urlopen(peticion, timeout=timeout) as respuesta:
            return respuesta.status, json.loads(respuesta.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read().decode("utf-8") or "{}")
        except (ValueError, OSError):
            return exc.code, {}
    except (urllib.error.URLError, OSError, ValueError):
        return 0, {}


def parsear_worker(texto: str) -> dict:
    """`rol|url|cuestionario|inscritas` -> dict; el 4.º campo es opcional."""
    partes = [p.strip() for p in texto.split("|")]
    if len(partes) < 3 or not all(partes[:3]):
        raise ValueError(
            f"--worker inválido {texto!r}: se espera rol|url|cuestionario_id[|inscritas]"
        )
    caso = {"rol": partes[0], "url": partes[1].rstrip("/"), "cuestionario": partes[2]}
    if len(partes) > 3 and partes[3]:
        caso["inscritas_esperadas"] = int(partes[3])
    return caso


def medir(caso: dict, total: int = 10) -> dict:
    """Mide un Worker: `/salud` + sonda de entrega ficticia."""
    http_salud, salud = _pedir(f"{caso['url']}/salud")
    http, respuesta = _pedir(
        caso["url"], construir_cuerpo(cuestionario=caso["cuestionario"], total=total)
    )
    return {
        "rol": caso["rol"],
        "url": caso["url"],
        "salud_http": http_salud,
        "abierta": (salud or {}).get("ventana", {}).get("abierta"),
        "inscritas": (salud or {}).get("inscritas"),
        "inscritas_esperadas": caso.get("inscritas_esperadas"),
        "http": http,
        "error": (respuesta or {}).get("error", ""),
        "veredicto": clasificar(http, (respuesta or {}).get("error", "")),
    }


# Frase legible para el móvil: el veredicto interno (`ajena`) no significa nada
# fuera del código, y este texto es lo único que el docente ve en Telegram.
LEGIBLE = {
    "ajena": "ventana ABIERTA y nómina aplicada",
    "cerrada": "ventana CERRADA (revisar)",
    "aceptada": "¡ACEPTÓ una cédula ajena!",
    "cuerpo": "la sonda se rechazó por el cuerpo",
    "error": "respuesta inesperada",
}

CABECERA = {
    0: "Sonda de la ventana: TODO OK",
    2: "Sonda de la ventana: LA VENTANA NO ABRIÓ",
    3: "Sonda de la ventana: GRAVE — una cédula ajena pudo entregar",
    4: "Sonda de la ventana: el despliegue no coincide",
    5: "Sonda de la ventana: la sonda no llegó a la nómina",
    1: "Sonda de la ventana: error de medición",
}


def resumen_texto(resultados: list[dict], codigo: int, problemas: list[str]) -> str:
    lineas = [CABECERA.get(codigo, f"Sonda de la ventana — código {codigo}")]
    for r in resultados:
        lineas.append(
            f"  {r['rol']}: {LEGIBLE.get(r['veredicto'], r['veredicto'])}"
            f" (inscritas {r['inscritas']}"
            + (
                f"/{r['inscritas_esperadas']})"
                if r.get("inscritas_esperadas") is not None
                else ")"
            )
        )
    for problema in problemas:
        lineas.append(f"  ! {problema}")
    if codigo == 0:
        lineas.append("  El examen puede empezar.")
    return "\n".join(lineas)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Comprueba que la ventana de un examen abrió y que la nómina se aplica.",
    )
    parser.add_argument(
        "--worker",
        action="append",
        required=True,
        help="rol|url|cuestionario_id[|inscritas_esperadas]; repetible.",
    )
    parser.add_argument("--total", type=int, default=10, help="Preguntas del cuestionario.")
    parser.add_argument("--avisar", default=None, help="Chat de Telegram para el resumen.")
    parser.add_argument("--json", action="store_true", help="Salida JSON.")
    args = parser.parse_args(argv)

    try:
        casos = [parsear_worker(texto) for texto in args.worker]
    except ValueError as exc:
        print(json.dumps({"status": "error", "message": str(exc)}) if args.json else f"error: {exc}",
              file=None if args.json else sys.stderr)
        return 1

    resultados = [medir(caso, total=args.total) for caso in casos]
    codigo, problemas = evaluar(resultados)
    texto = resumen_texto(resultados, codigo, problemas)

    if args.json:
        print(
            json.dumps(
                {
                    "status": "ok" if codigo == 0 else "error",
                    "code": codigo,
                    "problemas": problemas,
                    "resultados": resultados,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(texto)

    if args.avisar:
        try:
            from execution.telegram_api import send_message  # noqa: PLC0415

            if not send_message(args.avisar, texto, parse_mode=None):
                # Un aviso no enviado es una avería invisible: la automatización
                # quedaría "ejecutada" sin que el docente se enterara de nada.
                print("aviso: no se pudo enviar el resumen por Telegram", file=sys.stderr)
                return 6
        except (ImportError, OSError, ValueError) as exc:
            print(f"aviso: fallo al avisar por Telegram: {exc}", file=sys.stderr)
            return 6

    return codigo


if __name__ == "__main__":
    sys.exit(main())
