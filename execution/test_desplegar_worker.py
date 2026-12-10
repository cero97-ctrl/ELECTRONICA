#!/usr/bin/env python3
"""Pruebas de la resolución del token de resultados en `flujo_desplegar_worker_cuestionarios.py`.

Lo que este test protege, y por qué importa:

  **El token equivocado no falla al desplegar: falla en la primera entrega.**
  Cada curso archiva en su propio repo de resultados y su PAT fine-grained suele
  estar scoped a él. Si el flujo sube a `lab2` el token de `lab1`, wrangler acepta
  el secreto sin chistar, `/salud` responde `ok` y el Worker solo revienta cuando
  el primer alumno envía (502, `no se pudo registrar la entrega`). Por eso la
  precedencia `GITHUB_TOKEN_RESULTADOS_<ENTORNO>` → `GITHUB_TOKEN_RESULTADOS` se
  comprueba aquí y no en producción.

También se fija que `main()` pase el entorno a la resolución: sin `args.env` la
función siempre devolvería el token genérico y la precedencia sería decorativa.

Ejecutar: python3 execution/test_desplegar_worker.py
Salida: 0 si todas las aserciones pasan, 1 si alguna falla.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SCRIPT = RAIZ / "flujo_desplegar_worker_cuestionarios.py"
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


def _cargar():
    spec = importlib.util.spec_from_file_location("desplegar_bajo_test", SCRIPT)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_precedencia(mod) -> None:
    print("precedencia del token")
    entorno = {
        "GITHUB_TOKEN_RESULTADOS": "generico",
        "GITHUB_TOKEN_RESULTADOS_LAB2": "especifico",
        "GITHUB_TOKEN_RESULTADOS_LAB_2": "con-guion",
        "GITHUB_TOKEN": "general-no-usar",
    }
    mod._entorno = lambda: dict(entorno)

    comprobar(
        "el token del entorno gana al generico",
        mod._token_resultados("lab2") == "especifico",
    )
    comprobar(
        "sin --env se usa el generico",
        mod._token_resultados(None) == "generico",
    )
    comprobar(
        "un entorno sin token propio cae al generico (lab1)",
        mod._token_resultados("lab1") == "generico",
    )
    comprobar(
        "el GITHUB_TOKEN general nunca se usa como token de resultados",
        mod._token_resultados("azul") == "generico",
    )
    comprobar(
        "el nombre del entorno se normaliza a mayusculas y guion bajo",
        mod._token_resultados("lab-2") == "con-guion",
    )
    comprobar(
        "un --env ya en mayusculas resuelve igual",
        mod._token_resultados("LAB2") == "especifico",
    )


def test_token_por_repo(mod) -> None:
    """Un entorno nuevo sobre un repo viejo no inventa un token inexistente."""
    print("token derivado del repo de resultados")
    mod._entorno = lambda: {
        "GITHUB_TOKEN_RESULTADOS": "generico",
        "GITHUB_TOKEN_RESULTADOS_LAB2": "especifico",
    }
    comprobar(
        "entorno nuevo sobre el repo lab2 usa el token del repo",
        mod._token_resultados(
            "lab2_s2", "cero97-ctrl/cuestionarios-resultados-lab2"
        )
        == "especifico",
    )
    comprobar(
        "un repo de la familia base usa el generico",
        mod._token_resultados("azul", "cero97-ctrl/cuestionarios-resultados")
        == "generico",
    )
    comprobar(
        "un repo ajeno a la familia no inventa sufijo",
        mod._token_resultados("lab2_s2", "cero97-ctrl/otro-repo") == "generico",
    )

    mod._entorno = lambda: {
        "GITHUB_TOKEN_RESULTADOS": "generico",
        "GITHUB_TOKEN_RESULTADOS_LAB2": "especifico",
        "GITHUB_TOKEN_RESULTADOS_LAB2_S2": "propio-del-entorno",
    }
    comprobar(
        "una variable propia del entorno manda sobre la del repo",
        mod._token_resultados(
            "lab2_s2", "cero97-ctrl/cuestionarios-resultados-lab2"
        )
        == "propio-del-entorno",
    )

    mod._entorno = lambda: {"GITHUB_TOKEN_RESULTADOS": "generico"}
    comprobar(
        "sin token del repo cae al generico",
        mod._token_resultados(
            "lab2_s2", "cero97-ctrl/cuestionarios-resultados-lab2"
        )
        == "generico",
    )


def test_nomina(mod) -> None:
    """El export de la universidad separa la cédula del nombre con un espacio."""
    import tempfile
    from pathlib import Path

    print("lectura de la nomina")
    casos = {
        "tsv": "24535276\tGARCIA GARCIA, LUIS\nV-1234567\tPEREZ\n",
        "csv": "24535276,GARCIA GARCIA, LUIS\n1234567,PEREZ\n",
        "una por linea": "24535276\nV-1234567\n",
        # Lo que produce el sistema de la universidad para Lab II.
        "espacio": "24535276 GARCIA GARCIA, LUIS RAFAEL\n33717614 MALAVER ROSALES, MARÍA\n",
        "mixta con encabezado": "CEDULA NOMBRE\n24535276 GARCIA GARCIA, LUIS\n",
    }
    esperado = {
        "tsv": "V-24535276 V-1234567",
        "csv": "V-24535276 V-1234567",
        "una por linea": "V-24535276 V-1234567",
        "espacio": "V-24535276 V-33717614",
        "mixta con encabezado": "V-24535276",
    }
    with tempfile.TemporaryDirectory(dir=mod.RAIZ / ".tmp") as temporal:
        for nombre, contenido in casos.items():
            ruta = Path(temporal) / f"{nombre.replace(' ', '_')}.txt"
            ruta.write_text(contenido, encoding="utf-8")
            try:
                cedulas, n = mod._leer_nomina(ruta)
            except ValueError as exc:
                comprobar(f"nomina {nombre}", False, str(exc))
                continue
            comprobar(f"nomina {nombre}", cedulas == esperado[nombre], cedulas)
            comprobar(
                f"nomina {nombre} cuenta",
                n == len(esperado[nombre].split()),
                str(n),
            )

        vacia = Path(temporal) / "vacia.txt"
        vacia.write_text("NOMBRE APELLIDO\nsin cedula\n", encoding="utf-8")
        try:
            mod._leer_nomina(vacia)
        except ValueError as exc:
            comprobar("nomina sin cedulas falla", "cédulas legibles" in str(exc), str(exc))
        else:
            comprobar("nomina sin cedulas falla", False, "no lanzó")


def test_fallbacks(mod) -> None:
    print("ausencias y valores vacios")
    mod._entorno = lambda: {"GITHUB_TOKEN_RESULTADOS": "generico"}
    comprobar(
        "sin el especifico, cae al generico",
        mod._token_resultados("lab2") == "generico",
    )

    mod._entorno = lambda: {
        "GITHUB_TOKEN_RESULTADOS": "generico",
        "GITHUB_TOKEN_RESULTADOS_LAB2": "   ",
    }
    comprobar(
        "un especifico en blanco no cuenta como token",
        mod._token_resultados("lab2") == "generico",
    )

    mod._entorno = lambda: {}
    comprobar("sin ningun token devuelve None", mod._token_resultados("lab2") is None)
    comprobar("sin ningun token y sin env devuelve None", mod._token_resultados(None) is None)


def test_main_pasa_el_entorno(mod) -> None:
    print("integracion con main()")
    texto = SCRIPT.read_text(encoding="utf-8")
    comprobar(
        "main() resuelve el token con args.env y el repo del entorno",
        '_token_resultados(args.env, vars_worker.get("REPO_RESULTADOS"))' in texto,
        "sin args.env la precedencia por entorno nunca se aplicaria; sin repo, un entorno nuevo sobre un repo viejo cae al generico",
    )
    comprobar(
        "el flujo no resuelve el token sin entorno",
        "_token_resultados()" not in texto,
    )
    comprobar(
        "el mensaje de error nombra la convencion por entorno",
        "GITHUB_TOKEN_RESULTADOS_<ENTORNO>" in texto,
    )


def test_auto_ocultar_usa_vocabulario_caliente(mod) -> None:
    """Regresión real (2026-12-10): el flujo consumía `telegram_publicar.REPOS`.

    La constante desapareció cuando la directiva pasó a ser la fuente única del
    vocabulario (v3.5.0 de telegram_publicar_cuestionario.yaml) y el flujo
    crasheaba con `AttributeError` en cualquier corrida con `--check` o
    `--auto-ocultar` (el default). El grep de consumidores solo cubría imports
    y `T.REPOS`, no el acceso por atributo `telegram_publicar.REPOS`.
    """
    print("auto-ocultar contra el vocabulario en caliente")
    texto = SCRIPT.read_text(encoding="utf-8")
    comprobar(
        "el flujo no usa la constante eliminada telegram_publicar.REPOS",
        "telegram_publicar.REPOS" not in texto,
        "referenciarla lanza AttributeError: REPOS ya no existe desde v3.5.0",
    )
    comprobar(
        "el flujo lee el vocabulario de repos en caliente",
        'cargar_vocabulario()["repos"]' in texto,
        "el repo del interruptor debe declararse en directives/visibilidad_repo_telegram.yaml",
    )


def main() -> int:
    mod = _cargar()
    test_precedencia(mod)
    test_token_por_repo(mod)
    test_nomina(mod)
    test_fallbacks(mod)
    test_main_pasa_el_entorno(mod)
    test_auto_ocultar_usa_vocabulario_caliente(mod)
    print(f"\n{PRUEBAS - len(FALLOS)}/{PRUEBAS} aserciones OK")
    if FALLOS:
        print("FALLOS: " + ", ".join(FALLOS))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
