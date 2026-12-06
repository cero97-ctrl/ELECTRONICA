#!/usr/bin/env python3
"""Capa 3: recuerda el cierre de un examen con el estado medido en ese momento.

Motivo: el examen termina y hay que hacer tres cosas en Telegram —ocultar el
paquete de cuestionarios, devolver ELECTRONICA a público y confirmarlo— que son
fáciles de olvidar cuando la sesión acaba y hay gente preguntando notas. Además,
el cierre de ELECTRONICA es automático (10 min antes del inicio), así que a la
hora del aviso ya se puede comprobar si de verdad ocurrió.

Este script **no oculta ni publica nada**: mide y avisa. La decisión sigue siendo
del docente y los cambios siguen pasando por el interruptor de Telegram, que es
donde vive la barrera y la confirmación de dos pasos.

Qué mide:
- la visibilidad actual del repo del workspace (debe ser `private`);
- la visibilidad del repo del paquete (debe seguir en `public`, porque mientras
  esté público el examen se puede seguir abriendo: es lo que hay que cerrar);
- que las páginas del paquete sigan respondiendo (200) o ya no (404).

Códigos de salida: 0 medición y aviso correctos · 1 fallo de medición o de envío.

Uso:
    python3 execution/aviso_cierre_examen.py \\
        --repo cero97-ctrl/ELECTRONICA \\
        --paquete cero97-ctrl/cuestionarios-ciberseguridad-s03 \\
        --clave s03 \\
        --url https://cero97-ctrl.github.io/cuestionarios-ciberseguridad-s03/rol_rojo_cuestionario_s3_alumno.html \\
        --avisar 8671067338

    # Ver qué se enviaría, sin enviar nada:
    python3 execution/aviso_cierre_examen.py ... --dry-run
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from execution.publicar_github import visibilidad_actual  # noqa: E402


def estado_http(url: str, timeout: int = 15) -> int | None:
    """Código HTTP de una URL, o `None` si ni siquiera se pudo preguntar."""
    peticion = urllib.request.Request(
        url, headers={"User-Agent": "electronica-aviso-cierre/1"}, method="GET"
    )
    try:
        with urllib.request.urlopen(peticion, timeout=timeout) as respuesta:
            return respuesta.status
    except urllib.error.HTTPError as exc:
        return exc.code
    except (urllib.error.URLError, OSError, ValueError):
        return None


def medir(
    repo: str,
    paquete: str,
    urls: list[str],
    lector: Callable[[str], str | None] = visibilidad_actual,
    sonda_http: Callable[[str], int | None] = estado_http,
) -> dict:
    """Mide visibilidad de los dos repos y el estado de cada página.

    Los lectores se inyectan para poder probar la composición del mensaje sin
    red ni `gh`: el script no debe depender de estar autenticado para saber si
    su propia lógica es correcta.
    """
    return {
        "repo": {"nombre": repo, "visibilidad": lector(repo)},
        "paquete": {"nombre": paquete, "visibilidad": lector(paquete)},
        "paginas": [{"url": url, "http": sonda_http(url)} for url in urls],
    }


def evaluar(medido: dict) -> list[str]:
    """Anomalías respecto a lo esperado al terminar el examen."""
    problemas: list[str] = []
    vis_repo = medido["repo"]["visibilidad"]
    if vis_repo is None:
        problemas.append(f"no se pudo leer la visibilidad de {medido['repo']['nombre']}")
    elif vis_repo != "private":
        problemas.append(
            f"{medido['repo']['nombre']} sigue en {vis_repo}: el cierre automático "
            "no ocurrió; devuélvelo a privado antes de re-publicar el paquete"
        )
    if medido["paquete"]["visibilidad"] is None:
        problemas.append(f"no se pudo leer la visibilidad de {medido['paquete']['nombre']}")
    paginas = medido["paginas"]
    caidas = [p for p in paginas if p["http"] not in (200, 404)]
    for pagina in caidas:
        problemas.append(f"la página no responde ({pagina['http']}): {pagina['url']}")
    return problemas


def _vis(valor: str | None) -> str:
    return valor if valor else "no se pudo leer"


def componer_mensaje(medido: dict, problemas: list[str], clave: str) -> str:
    """Texto plano para Telegram: se envía con `parse_mode=None`."""
    paginas = medido["paginas"]
    en_200 = sum(1 for p in paginas if p["http"] == 200)
    en_404 = sum(1 for p in paginas if p["http"] == 404)

    lineas = ["Cierre del examen: estado medido", ""]
    lineas.append(f"  Workspace ({medido['repo']['nombre']}): {_vis(medido['repo']['visibilidad'])}")
    lineas.append(f"  Paquete   ({medido['paquete']['nombre']}): {_vis(medido['paquete']['visibilidad'])}")
    if paginas:
        lineas.append(f"  Páginas: {en_200} responden 200, {en_404} dan 404, {len(paginas)} revisadas")

    if problemas:
        lineas.append("")
        lineas.append("A revisar:")
        for problema in problemas:
            lineas.append(f"  ! {problema}")

    lineas.extend(
        [
            "",
            "Qué hacer, en este orden:",
            f"1) /ocultar {clave}",
            "   El paquete deja de servirse (las páginas pasan a 404). Sin confirmación.",
            "2) /publicar electronica",
            "   Dry-run con barrera; te devuelve un token.",
            "3) /confirmar electronica <token>",
            "   El token caduca a los 900 s.",
            "",
            "Después: flujo_acta_cuestionario.py --consolidar --semana 3",
        ]
    )
    return "\n".join(lineas)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Avisa del cierre de un examen con el estado medido.",
    )
    parser.add_argument("--repo", required=True, help="Repo del workspace (debe estar private).")
    parser.add_argument("--paquete", required=True, help="Repo del paquete del examen.")
    parser.add_argument(
        "--clave",
        required=True,
        help="Clave del repo del paquete en REPOS, la que recibe /ocultar (p. ej. s03).",
    )
    parser.add_argument(
        "--url",
        action="append",
        default=[],
        help="Página del paquete a comprobar; repetible.",
    )
    parser.add_argument("--avisar", default=None, help="Chat de Telegram al que enviar el aviso.")
    parser.add_argument("--dry-run", action="store_true", help="Imprime el mensaje sin enviarlo.")
    parser.add_argument("--json", action="store_true", help="Salida JSON.")
    args = parser.parse_args(argv)

    medido = medir(args.repo, args.paquete, args.url)
    problemas = evaluar(medido)
    mensaje = componer_mensaje(medido, problemas, args.clave)

    if args.json:
        print(
            json.dumps(
                {
                    "status": "ok" if not problemas else "aviso",
                    "problemas": problemas,
                    "medido": medido,
                    "mensaje": mensaje,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(mensaje)

    enviado = False
    if args.avisar and not args.dry_run:
        try:
            from execution.telegram_api import send_message  # noqa: PLC0415

            enviado = bool(send_message(args.avisar, mensaje, parse_mode=None))
        except (ImportError, OSError, ValueError) as exc:
            print(f"error: no se pudo avisar por Telegram: {exc}", file=sys.stderr)
            return 1
        if not enviado:
            print("error: Telegram rechazó el aviso", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
