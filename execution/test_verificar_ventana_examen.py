#!/usr/bin/env python3
"""Pruebas de la sonda de la ventana del examen (sin red).

Fijan el contrato que hace concluyente la medición:

- la sonda envía una entrega COMPLETA con cédula ficticia (pasa `validarEntrega`
  y llega a la comprobación de nómina, que es lo que se quiere medir);
- 200 = una cédula ajena pudo entregar (código 3), nunca un verde;
- 403 «fuera de la ventana» = la ventana no abrió (código 2);
- 400 = la sonda se rechazó por el cuerpo, no por la cédula (código 5);
- `/salud` con un número de inscritas distinto del desplegado = código 4;
- el orden de gravedad manda: aceptada > cerrada > cuerpo > error > conteo.

Ejecutar: python3 execution/test_verificar_ventana_examen.py
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SCRIPT = RAIZ / "execution/verificar_ventana_examen.py"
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


V = _cargar("ventana_bajo_test", SCRIPT)


def _resultado(rol="rojo", http=403, error="cédula no inscrita en este examen", abierta=True,
               inscritas=2, esperadas=2) -> dict:
    return {
        "rol": rol,
        "url": "https://x",
        "salud_http": 200,
        "abierta": abierta,
        "inscritas": inscritas,
        "inscritas_esperadas": esperadas,
        "http": http,
        "error": error,
        "veredicto": V.clasificar(http, error),
    }


def test_cuerpo() -> None:
    print("\n-- Cuerpo de la sonda")
    cuerpo = V.construir_cuerpo(cuestionario="rol_rojo_cuestionario_s3")
    comprobar("cuestionario", cuerpo["cuestionario"] == "rol_rojo_cuestionario_s3")
    comprobar("cédula ficticia", cuerpo["cedula"] == "V-00000000", cuerpo["cedula"])
    comprobar("diez respuestas", len(cuerpo["respuestas"]) == 10, str(len(cuerpo["respuestas"])))
    comprobar("letras válidas", set(cuerpo["respuestas"].values()) == {"A"})
    comprobar("diez justificaciones", len(cuerpo["justificaciones"]) == 10)
    comprobar(
        "justificación con 40+ caracteres",
        all(len(t) >= 40 for t in cuerpo["justificaciones"].values()),
        str(min(len(t) for t in cuerpo["justificaciones"].values())),
    )
    comprobar("nombre legible", 3 <= len(cuerpo["nombre"]) <= 80, cuerpo["nombre"])
    comprobar("no es una entrega real", "no es una entrega" in cuerpo["justificaciones"]["1"])


def test_clasificar() -> None:
    print("\n-- Clasificación de la respuesta")
    comprobar("200 es aceptada", V.clasificar(200, "") == "aceptada")
    comprobar("403 no inscrita es ajena", V.clasificar(403, "cédula no inscrita en este examen") == "ajena")
    comprobar("403 ventana es cerrada", V.clasificar(403, "fuera de la ventana del examen") == "cerrada")
    comprobar("400 es cuerpo", V.clasificar(400, "entrega inválida") == "cuerpo")
    comprobar("500 es error", V.clasificar(500, "servicio no configurado") == "error")
    comprobar("403 con otro texto es error", V.clasificar(403, "otra cosa") == "error")
    comprobar("todo en minúsculas cuenta", V.clasificar(403, "CÉDULA NO INSCRITA") == "ajena")


def test_evaluar_verde() -> None:
    print("\n-- Veredicto verde")
    casos = [
        _resultado("rojo", inscritas=2, esperadas=2),
        _resultado("azul", inscritas=3, esperadas=3),
        _resultado("purpura", inscritas=3, esperadas=3),
        _resultado("legal", inscritas=3, esperadas=3),
    ]
    codigo, problemas = V.evaluar(casos)
    comprobar("código 0", codigo == 0, str(codigo))
    comprobar("sin problemas", problemas == [], str(problemas))
    comprobar(
        "sin esperadas no compara conteo",
        V.evaluar([_resultado(esperadas=None, inscritas=99)])[0] == 0,
    )


def test_evaluar_rojo() -> None:
    print("\n-- Averías")
    codigo, problemas = V.evaluar([_resultado(http=200, error="")])
    comprobar("cédula ajena aceptada -> 3", codigo == 3, str(codigo))
    comprobar("lo dice con el rol", any("rojo" in p for p in problemas), str(problemas))

    codigo, problemas = V.evaluar([_resultado(http=403, error="fuera de la ventana del examen")])
    comprobar("ventana cerrada -> 2", codigo == 2, str(codigo))
    comprobar("nombra la ventana", any("ventana" in p.lower() for p in problemas), str(problemas))

    codigo, problemas = V.evaluar([_resultado(http=400, error="entrega inválida")])
    comprobar("cuerpo rechazado -> 5", codigo == 5, str(codigo))

    codigo, problemas = V.evaluar([_resultado(http=500, error="servicio no configurado")])
    comprobar("otra respuesta -> 1", codigo == 1, str(codigo))

    codigo, problemas = V.evaluar([_resultado(inscritas=11, esperadas=2)])
    comprobar("conteo distinto -> 4", codigo == 4, str(codigo))
    comprobar("lo dice con números", any("11" in p and "2" in p for p in problemas), str(problemas))

    codigo, problemas = V.evaluar([_resultado(abierta=False)])
    comprobar("salud abierta=false -> 4", codigo == 4, str(codigo))


def test_prioridad() -> None:
    print("\n-- Orden de gravedad")
    mezcla = [_resultado("a", http=400, error="entrega inválida"),
              _resultado("b", http=403, error="fuera de la ventana del examen")]
    comprobar("cerrada gana a cuerpo", V.evaluar(mezcla)[0] == 2, str(V.evaluar(mezcla)[0]))

    mezcla = [_resultado("a", http=403, error="fuera de la ventana del examen"),
              _resultado("b", http=200, error="")]
    comprobar("aceptada gana a cerrada", V.evaluar(mezcla)[0] == 3, str(V.evaluar(mezcla)[0]))


def test_parsear() -> None:
    print("\n-- Especificación de Workers")
    caso = V.parsear_worker("rojo|https://w.workers.dev|rol_rojo_cuestionario_s3|2")
    comprobar("rol", caso["rol"] == "rojo")
    comprobar("url sin barra final", caso["url"] == "https://w.workers.dev")
    comprobar("cuestionario", caso["cuestionario"] == "rol_rojo_cuestionario_s3")
    comprobar("inscritas", caso["inscritas_esperadas"] == 2)
    comprobar("url con barra final se normaliza",
              V.parsear_worker("a|https://w/|c")["url"] == "https://w")
    comprobar("tercer campo mínimo", "inscritas_esperadas" not in V.parsear_worker("a|u|c"))
    for malo in ("rojo", "rojo|url", "||", "rojo||cuestionario"):
        try:
            V.parsear_worker(malo)
            comprobar(f"rechaza {malo!r}", False)
        except ValueError:
            comprobar(f"rechaza {malo!r}", True)


def test_resumen() -> None:
    print("\n-- Resumen para Telegram")
    texto = V.resumen_texto([_resultado()], 0, [])
    comprobar("incluye el rol", "rojo" in texto, texto)
    comprobar("dice ventana abierta", "ABIERTA" in texto, texto)
    comprobar("no filtra el veredicto interno", "ajena" not in texto.replace("cédula ajena", ""), texto)
    comprobar("dice que puede empezar", "puede empezar" in texto, texto)
    texto = V.resumen_texto([_resultado()], 4, ["rojo: once personas"])
    comprobar("incluye los problemas", "once personas" in texto, texto)
    texto = V.resumen_texto([_resultado(http=200, error="")], 3, ["rojo: ..."])
    comprobar("avisa lo grave en la cabecera", "GRAVE" in texto, texto)
    texto = V.resumen_texto([_resultado(http=403, error="fuera de la ventana")], 2, [])
    comprobar("avisa la ventana cerrada", "NO ABRIÓ" in texto, texto)


def main() -> int:
    print("test_verificar_ventana_examen")
    test_cuerpo()
    test_clasificar()
    test_evaluar_verde()
    test_evaluar_rojo()
    test_prioridad()
    test_parsear()
    test_resumen()
    print(f"\n{PRUEBAS - len(FALLOS)}/{PRUEBAS} aserciones OK")
    if FALLOS:
        print("FALLOS: " + ", ".join(FALLOS))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
