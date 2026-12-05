#!/usr/bin/env python3
"""Pruebas del libro de notas definitivas y del PDF de justificaciones.

Fijan el contrato sin tocar red ni escribir en el proyecto:

- la cédula se normaliza con la misma regla que el Worker y el acta;
- una nota fuera de 0..10 no se recorta: se rechaza;
- un lote con una fila inválida no escribe ninguna (todo o nada);
- el libro no se muta en memoria y su serialización es determinista;
- el acta copia la nota definitiva sin inventarla y avisa de cédulas ajenas;
- el PDF de justificaciones imprime los enunciados una vez y el texto de cada
  alumno escapado, sin confundir «sin justificación» con «sin entrega».

Ejecutar: python3 execution/test_notas_definitivas.py
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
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


N = _cargar("notas_bajo_test", RAIZ / "execution/notas_definitivas.py")
D = _cargar("descargar_bajo_test", RAIZ / "execution/descargar_resultados.py")


def test_cedula() -> None:
    print("\n-- Normalización de cédula")
    casos = [
        ("V-12345678", "V-12345678"),
        ("v 12.345.678", "V-12345678"),
        ("12345678", "V-12345678"),
        ("E-1234567", "E-1234567"),
        ("J-1234567", "J-1234567"),
        ("  V-12345678  ", "V-12345678"),
        ("V12345678", "V-12345678"),
    ]
    for entrada, esperada in casos:
        comprobar(f"{entrada!r} -> {esperada}", N.normalizar_cedula(entrada) == esperada,
                  str(N.normalizar_cedula(entrada)))
    for entrada in ("", "abc", "V-12", "V-1234567890", "X-12345678", None, 12345678):
        comprobar(f"{entrada!r} -> None", N.normalizar_cedula(entrada) is None)
    comprobar(
        "misma regla que el acta",
        N.normalizar_cedula("v 12.345.678") == D.normalizar_cedula("v 12.345.678"),
    )


def test_nota() -> None:
    print("\n-- Normalización de nota")
    casos = [
        (8, 8.0),
        (8.5, 8.5),
        ("8,5", 8.5),
        ("8.5", 8.5),
        (" 10 ", 10.0),
        ("0", 0.0),
        (9.999, 10.0),
        (7.344, 7.34),
    ]
    for entrada, esperada in casos:
        comprobar(f"{entrada!r} -> {esperada}", N.normalizar_nota(entrada) == esperada,
                  str(N.normalizar_nota(entrada)))
    for entrada in ("", "abc", None, True, False, -0.1, 10.01, 11, [8], {"n": 8}):
        comprobar(f"{entrada!r} -> None", N.normalizar_nota(entrada) is None)
    comprobar("formato a dos decimales", N.formatear_nota(8.5) == "8.50")


def test_leer_ledger() -> None:
    print("\n-- Lectura del libro")
    texto = (
        "cedula,nota,observaciones,actualizado_en\n"
        "V-11111111,8.50,\"buena defensa\",2026-12-08T10:00:00+00:00\n"
        "v 12.345.678,7,,\n"
    )
    ledger, problemas = N.leer_ledger(texto)
    comprobar("sin problemas", problemas == [], str(problemas))
    comprobar("dos filas", len(ledger) == 2, str(ledger))
    comprobar("cédula normalizada", "V-12345678" in ledger)
    comprobar("nota float", ledger["V-11111111"]["nota"] == 8.5)
    comprobar("observación conservada", ledger["V-11111111"]["observaciones"] == "buena defensa")
    comprobar("marca conservada", ledger["V-11111111"]["actualizado_en"].startswith("2026-12-08"))

    _, p_cabecera = N.leer_ledger("nombre,nota\nA,8\n")
    comprobar("sin columna cedula -> problema", len(p_cabecera) == 1, str(p_cabecera))

    _, p_cedula = N.leer_ledger("cedula,nota\nabc,8\n")
    comprobar("cédula inválida -> problema", len(p_cedula) == 1 and "abc" in p_cedula[0])

    _, p_nota = N.leer_ledger("cedula,nota\nV-11111111,11\n")
    comprobar("nota inválida -> problema", len(p_nota) == 1 and "11" in p_nota[0])

    _, p_dup = N.leer_ledger("cedula,nota\nV-11111111,8\nV-11111111,9\n")
    comprobar("cédula repetida -> problema", len(p_dup) == 1 and "repetida" in p_dup[0])

    ledger_blanco, p_blanco = N.leer_ledger("cedula,nota\nV-11111111,8\n,\n")
    comprobar("línea en blanco al final se ignora",
              p_blanco == [] and len(ledger_blanco) == 1, str(p_blanco))


def test_texto_ledger() -> None:
    print("\n-- Serialización del libro")
    ledger = {
        "V-22222222": {"cedula": "V-22222222", "nota": 7.0, "observaciones": "", "actualizado_en": ""},
        "V-11111111": {"cedula": "V-11111111", "nota": 8.5, "observaciones": "ok", "actualizado_en": "t"},
    }
    texto = N.texto_ledger(ledger)
    lineas = texto.splitlines()
    comprobar("cabecera exacta", lineas[0] == ",".join(N.COLUMNAS), lineas[0])
    comprobar("orden por cédula", lineas[1].startswith("V-11111111,") and lineas[2].startswith("V-22222222,"))
    comprobar("dos decimales", "V-11111111,8.50," in lineas[1], lineas[1])
    comprobar("termina en un solo salto", texto.endswith("\n") and not texto.endswith("\n\n"))
    releido, problemas = N.leer_ledger(texto)
    comprobar("ida y vuelta", problemas == [] and releido["V-11111111"]["nota"] == 8.5)
    comprobar("determinista", N.texto_ledger(ledger) == texto)


def test_leer_notas() -> None:
    print("\n-- Lectura del lote de notas")
    notas, problemas = N.leer_notas("cedula,nota,observaciones\nV-11111111,8.5,\n,\n")
    comprobar("sin problemas", problemas == [])
    comprobar("una fila", notas == [{"cedula": "V-11111111", "nota": "8.5", "observaciones": ""}],
              str(notas))
    _, p = N.leer_notas("nombre,nota\nA,8\n")
    comprobar("sin columna cedula -> problema", len(p) == 1)


def test_aplicar() -> None:
    print("\n-- Aplicar notas (todo o nada)")
    ledger = {
        "V-11111111": {"cedula": "V-11111111", "nota": 7.0, "observaciones": "", "actualizado_en": "viejo"},
    }
    nuevo, aplicadas, problemas = N.aplicar_notas(
        ledger,
        [{"cedula": "v 12.345.678", "nota": "9,5", "observaciones": "mejoró"}],
        cedulas_validas={"V-11111111", "V-12345678"},
        ahora="2026-12-08T12:00:00+00:00",
    )
    comprobar("sin problemas", problemas == [], str(problemas))
    comprobar("aplicada normalizada", aplicadas[0]["cedula"] == "V-12345678")
    comprobar("nota normalizada", aplicadas[0]["nota"] == 9.5)
    comprobar("entra en el libro", nuevo["V-12345678"]["nota"] == 9.5)
    comprobar("marca inyectada", nuevo["V-12345678"]["actualizado_en"].startswith("2026-12-08"))
    comprobar("no muta la entrada", "V-12345678" not in ledger and ledger["V-11111111"]["nota"] == 7.0)

    nuevo2, aplicadas2, problemas2 = N.aplicar_notas(
        ledger, [{"cedula": "V-11111111", "nota": 6}], ahora="t"
    )
    comprobar("sobrescribe una nota previa", nuevo2["V-11111111"]["nota"] == 6.0)
    comprobar("conserva la observación vacía", nuevo2["V-11111111"]["observaciones"] == "")
    comprobar("aplicadas2", len(aplicadas2) == 1)

    # Todo o nada: la primera fila es válida, la segunda no.
    nuevo3, aplicadas3, problemas3 = N.aplicar_notas(
        ledger,
        [{"cedula": "V-11111111", "nota": 9}, {"cedula": "V-22222222", "nota": 11}],
        cedulas_validas={"V-11111111", "V-22222222"},
    )
    comprobar("lote con una inválida no aplica nada", aplicadas3 == [], str(aplicadas3))
    comprobar("el libro vuelve intacto", nuevo3 is ledger)
    comprobar("el problema nombra la nota", any("11" in p for p in problemas3), str(problemas3))

    _, _, p_ajena = N.aplicar_notas(
        ledger, [{"cedula": "V-99999999", "nota": 8}], cedulas_validas={"V-11111111"}
    )
    comprobar("cédula fuera del acta -> problema", len(p_ajena) == 1 and "V-99999999" in p_ajena[0])

    _, _, p_sin_lista = N.aplicar_notas(ledger, [{"cedula": "V-99999999", "nota": 8}])
    comprobar("sin lista de válidas se acepta", p_sin_lista == [])

    _, _, p_dup = N.aplicar_notas(
        ledger,
        [{"cedula": "V-11111111", "nota": 8}, {"cedula": "v-11111111", "nota": 9}],
    )
    comprobar("cédula repetida en el lote -> problema", len(p_dup) == 1 and "repetida" in p_dup[0])

    _, _, p_larga = N.aplicar_notas(
        ledger, [{"cedula": "V-11111111", "nota": 8, "observaciones": "x" * (N.MAX_OBSERVACION + 1)}]
    )
    comprobar("observación demasiado larga -> problema", len(p_larga) == 1)
    _, _, p_justa = N.aplicar_notas(
        ledger, [{"cedula": "V-11111111", "nota": 8, "observaciones": "x" * N.MAX_OBSERVACION}]
    )
    comprobar("observación en el límite se acepta", p_justa == [])


def test_acta_helpers() -> None:
    print("\n-- Cédulas y cuestionario del acta")
    acta = (
        "grupo,cedula,nombre,archivo\n"
        "1,V-11111111,Ana,resultados/s03/grupo_01/V-11111111.json\n"
        "2,v 12.345.678,Luis,resultados/s03/grupo_02/V-12345678.json\n"
        "3,sin-cedula,X,resultados/s03/grupo_03/X.json\n"
    )
    comprobar("cédulas válidas", N.cedulas_de_acta(acta) == {"V-11111111", "V-12345678"})
    comprobar("cuestionario desde archivo", N.cuestionario_de_acta(acta) == "s03")
    comprobar("acta sin archivo -> None", N.cuestionario_de_acta("cedula\nV-1\n") is None)


def test_fusionar() -> None:
    print("\n-- Fusión del libro sobre el acta")
    registros = [
        {"grupo": 1, "cedula": "V-11111111", "nombre": "Ana", "nota_recalculada": 8.0},
        {"grupo": 1, "cedula": "v 12.345.678", "nombre": "Luis", "nota_recalculada": 6.0},
    ]
    ledger = {
        "V-11111111": {"cedula": "V-11111111", "nota": 9.0, "observaciones": "defendió bien",
                "actualizado_en": "t"},
        "V-99999999": {"cedula": "V-99999999", "nota": 5.0, "observaciones": "", "actualizado_en": "t"},
    }
    fusionados, avisos = N.fusionar(registros, ledger)
    comprobar("primera fila con definitiva", fusionados[0]["nota_definitiva"] == "9.00")
    comprobar("observación copiada", fusionados[0]["observaciones"] == "defendió bien")
    comprobar("segunda fila normalizada y sin nota", fusionados[1]["nota_definitiva"] == "")
    comprobar("segunda sin observación", fusionados[1]["observaciones"] == "")
    comprobar("no muta la entrada", "nota_definitiva" not in registros[0])
    comprobar("avisa cédula ajena", len(avisos) == 1 and "V-99999999" in avisos[0], str(avisos))

    vacio, avisos_vacio = N.fusionar(registros, {})
    comprobar("libro vacío -> columna vacía", all(r["nota_definitiva"] == "" for r in vacio))
    comprobar("libro vacío -> sin avisos", avisos_vacio == [])

    dos_veces, _ = N.fusionar(fusionados, ledger)
    comprobar("fusionar dos veces no acumula", dos_veces == fusionados)


def test_latex_justificaciones() -> None:
    print("\n-- PDF de justificaciones")
    preguntas = [
        {
            "numero": 1,
            "enunciado": "¿Qué garantiza el no repudio?",
            "opciones": [
                {"letra": "A", "texto": "Integridad"},
                {"letra": "B", "texto": "Que el emisor no pueda negar el envío"},
            ],
            "justificacion": "",
        },
        {
            "numero": 2,
            "enunciado": "¿Qué mide el hash?",
            "opciones": [{"letra": "A", "texto": "Integridad"}],
            "justificacion": "",
        },
    ]
    registros = [
        {
            "grupo": 1, "cedula": "V-11111111", "nombre": "Ana & Co", "aciertos": 2, "total": 2,
            "nota_recalculada": 10.0, "estado": "ok", "justif_estado": "ok",
            "nota_definitiva": "9.50", "observaciones": "",
            "respuestas": {"1": "B", "2": "A"},
            "justificaciones": {
                "1": "Porque el emisor no puede negar 100% el envío",
                "2": "El hash mide integridad",
            },
        },
        {
            "grupo": 1, "cedula": "V-22222222", "nombre": "Luis", "aciertos": 0, "total": 2,
            "nota_recalculada": 0.0, "estado": "sin_entrega", "justif_estado": "n/a",
            "respuestas": {}, "justificaciones": {},
        },
    ]
    tex = D.latex_justificaciones(
        registros, preguntas,
        titulo="Rol Rojo", curso="CYBERSEGURIDAD", cuestionario="s03",
        fecha="2026-12-07T11:40:00Z", items=[1, 2],
    )
    comprobar("enunciados una sola vez",
              tex.count("¿Qué garantiza el no repudio?") == 1,
              str(tex.count("¿Qué garantiza el no repudio?")))
    comprobar("opciones impresas", "Que el emisor no pueda negar el envío" in tex)
    comprobar("nombre escapado", r"Ana \& Co" in tex)
    comprobar("justificación presente", "Porque el emisor no puede negar" in tex)
    comprobar("porcentaje escapado", r"100\%" in tex, "el % de la justificación debe ir escapado")
    comprobar("nota definitiva en el bloque", "9.50" in tex)
    comprobar("sin entrega lo dice", "Sin entrega" in tex)
    comprobar("distingue sin justificación", r"\textit{[sin justificación]}" not in tex)

    sin_texto = dict(registros[0])
    sin_texto["justificaciones"] = {}
    tex2 = D.latex_justificaciones(
        [sin_texto], preguntas,
        titulo="Rol Rojo", curso="CYBERSEGURIDAD", cuestionario="s03",
        fecha="", items=[1, 2],
    )
    comprobar("sin justificación se marca",
              r"\textit{[sin justificación]}" in tex2)
    comprobar("fecha ausente -> guiones", "--" in tex2)

    tex3 = D.latex_justificaciones(
        registros, preguntas,
        titulo="Rol Rojo", curso="CYBERSEGURIDAD", cuestionario="s03",
        fecha="", items=[],
    )
    comprobar("sin ítems lo explica", r"title={Sin justificaciones}" in tex3)
    comprobar("sin ítems no imprime bloques de preguntas", r"\subsection*{Pregunta 1}" not in tex3)


def main() -> int:
    test_cedula()
    test_nota()
    test_leer_ledger()
    test_texto_ledger()
    test_leer_notas()
    test_aplicar()
    test_acta_helpers()
    test_fusionar()
    test_latex_justificaciones()
    print()
    if FALLOS:
        print(f"{len(FALLOS)} fallo(s) de {PRUEBAS} aserciones")
        for fallo in FALLOS:
            print(f"  - {fallo}")
        return 1
    print(f"{PRUEBAS}/{PRUEBAS} aserciones OK")
    print("Sin fallos.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
