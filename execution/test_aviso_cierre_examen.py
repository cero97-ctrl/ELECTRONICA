#!/usr/bin/env python3
"""Pruebas del aviso de cierre del examen (sin red ni `gh`).

Fijan el contrato:

- `medir` compone la medición con lectores inyectados (no llama a GitHub);
- un repo del workspace en `public` es anomalía, porque el cierre automático
  debía dejarlo privado; uno en `private` no lo es;
- el paquete sigue en `public` sin ser anomalía: eso es justo lo que hay que
  cerrar a mano, y avisarlo no es un fallo de medición;
- una página en 404 no es anomalía (es el estado de después del cierre), pero
  un 500 o una que no responde sí;
- el mensaje nombra los tres comandos en orden y no depende de markdown
  (se envía con `parse_mode=None`);
- `--dry-run` imprime y no envía.

Ejecutar: python3 execution/test_aviso_cierre_examen.py
"""

from __future__ import annotations

import importlib.util
import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SCRIPT = RAIZ / "execution/aviso_cierre_examen.py"
FALLOS: list[str] = []
PRUEBAS = 0


def comprobar(nombre: str, condicion: bool, detalle: str = "") -> None:
    global PRUEBAS
    PRUEBAS += 1
    if condicion:
        print(f"  ok   {nombre}")
    else:
        print(f"  FALLA {nombre}" + (f" -- {detalle}" if detalle else ""))
        FALLOS.append(nombre)


def _cargar(nombre: str, ruta: Path):
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = mod
    spec.loader.exec_module(mod)
    return mod


A = _cargar("aviso_cierre_bajo_test", SCRIPT)

REPO = "cero97-ctrl/ELECTRONICA"
PAQUETE = "cero97-ctrl/cuestionarios-ciberseguridad-s03"
URLS = [
    "https://x/rol_rojo_cuestionario_s3_alumno.html",
    "https://x/rol_azul_cuestionario_s3_alumno.html",
    "https://x/rol_purpura_cuestionario_s3_alumno.html",
    "https://x/rol_legal_cuestionario_s3_alumno.html",
]


def _medir(vis_repo="private", vis_paquete="public", http=200):
    def lector(repo: str):
        return vis_repo if repo == REPO else vis_paquete

    return A.medir(REPO, PAQUETE, URLS, lector=lector, sonda_http=lambda _url: http)


def test_medir() -> None:
    print("\n-- Medición")
    medido = _medir()
    comprobar("mide el repo del workspace", medido["repo"]["visibilidad"] == "private")
    comprobar("mide el paquete", medido["paquete"]["visibilidad"] == "public")
    comprobar("mide las cuatro páginas", len(medido["paginas"]) == 4)
    comprobar("cada página trae su código", all(p["http"] == 200 for p in medido["paginas"]))
    comprobar("sin urls no inventa páginas", A.medir(REPO, PAQUETE, [], lector=lambda r: "private",
                                                     sonda_http=lambda u: 200)["paginas"] == [])


def test_evaluar_ok() -> None:
    print("\n-- Estado esperado")
    comprobar("private + public + 200 no es anomalía", A.evaluar(_medir()) == [], str(A.evaluar(_medir())))
    comprobar(
        "las páginas en 404 tras cerrar tampoco",
        A.evaluar(_medir(http=404)) == [],
        str(A.evaluar(_medir(http=404))),
    )


def test_evaluar_rojo() -> None:
    print("\n-- Anomalías")
    problemas = A.evaluar(_medir(vis_repo="public"))
    comprobar("workspace público se reporta", len(problemas) == 1, str(problemas))
    comprobar("explica que falló el cierre automático", "cierre automático" in problemas[0], str(problemas))

    problemas = A.evaluar(_medir(vis_repo=None))
    comprobar("visibilidad ilegible del workspace se reporta", "no se pudo leer" in problemas[0], str(problemas))

    problemas = A.evaluar(_medir(vis_paquete=None))
    comprobar("visibilidad ilegible del paquete se reporta",
              any(PAQUETE in p and "no se pudo leer" in p for p in problemas), str(problemas))

    problemas = A.evaluar(_medir(http=500))
    comprobar("una página en 500 es anomalía", len(problemas) == 4, str(len(problemas)))
    problemas = A.evaluar(_medir(http=None))
    comprobar("una página que no responde es anomalía", len(problemas) == 4, str(len(problemas)))


def test_mensaje() -> None:
    print("\n-- Mensaje")
    texto = A.componer_mensaje(_medir(), [], "s03")
    comprobar("nombra /ocultar con la clave", "/ocultar s03" in texto, texto)
    comprobar("nombra /publicar electronica", "/publicar electronica" in texto, texto)
    comprobar("nombra /confirmar", "/confirmar electronica <token>" in texto, texto)
    comprobar("dice el orden", texto.index("/ocultar") < texto.index("/publicar"), texto)
    comprobar("no usa markdown", "*" not in texto and "`" not in texto, texto)
    comprobar("cuenta las páginas", "4 responden 200" in texto, texto)
    comprobar("recuerda el acta", "flujo_acta_cuestionario.py" in texto, texto)
    comprobar("no dice 'A revisar' sin problemas", "A revisar" not in texto, texto)

    texto = A.componer_mensaje(_medir(vis_repo="public"), ["el cierre no ocurrió"], "s03")
    comprobar("con problemas abre la sección", "A revisar" in texto, texto)
    comprobar("lista el problema", "el cierre no ocurrió" in texto, texto)

    texto = A.componer_mensaje(_medir(http=404), [], "s03")
    comprobar("cuenta los 404", "4 dan 404" in texto, texto)


def test_dry_run() -> None:
    print("\n-- CLI en dry-run")
    original_medir = A.medir
    fixture = _medir()
    A.medir = lambda *a, **k: fixture
    try:
        salida = io.StringIO()
        with redirect_stdout(salida):
            codigo = A.main(["--repo", REPO, "--paquete", PAQUETE, "--clave", "s03", "--dry-run"])
        texto = salida.getvalue()
        comprobar("sale 0", codigo == 0, str(codigo))
        comprobar("imprime el mensaje", "/ocultar s03" in texto, texto)
        comprobar("no envía sin --avisar", "Telegram" not in texto, texto)

        salida = io.StringIO()
        with redirect_stdout(salida):
            codigo = A.main(
                ["--repo", REPO, "--paquete", PAQUETE, "--clave", "s03", "--dry-run", "--json"]
            )
        datos = json.loads(salida.getvalue())
        comprobar("el json sale ok", datos["status"] == "ok", str(datos["status"]))
        comprobar("el json trae el mensaje", "/confirmar" in datos["mensaje"])
        comprobar("el json trae lo medido", datos["medido"]["repo"]["visibilidad"] == "private")
    finally:
        A.medir = original_medir


def main() -> int:
    print("test_aviso_cierre_examen")
    test_medir()
    test_evaluar_ok()
    test_evaluar_rojo()
    test_mensaje()
    test_dry_run()
    print(f"\n{PRUEBAS - len(FALLOS)}/{PRUEBAS} aserciones OK")
    if FALLOS:
        print("FALLOS: " + ", ".join(FALLOS))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
