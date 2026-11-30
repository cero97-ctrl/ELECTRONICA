#!/usr/bin/env python3
"""Contratos de la tabla comparativa (sin red y sin compilar)."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "execution"))
import comparar_justificaciones as C  # noqa: E402

PRUEBAS = 0


def comprobar(nombre: str, condicion: bool, detalle: str = "") -> None:
    global PRUEBAS
    PRUEBAS += 1
    if not condicion:
        raise AssertionError(f"{nombre}: {detalle}")


ORIGINAL = """# Prueba

## Pregunta 1

¿Uno o dos?

- A. Uno.

**Respuesta:** A. Uno.

**Explicación:**

- A ✓ Es la definición correcta.
- B ✗ No corresponde.

## Pregunta 2

¿Sí o no?

- A. Sí.

**Respuesta:** A. Sí.

**Explicación:**

- A ✓ Coincide con el enunciado.
- B ✗ Contradice el enunciado.
"""


def cuestionario_falso() -> dict:
    referencias = C.extraer_referencias(ORIGINAL)
    return {
        "id": "rol_prueba_s2",
        "titulo": "Prueba",
        "items": [1, 2],
        "referencias": referencias,
        "registros": [
            {
                "grupo": 1,
                "cedula": "V-12345678",
                "nombre": "Pérez, Ana",
                "nota_recalculada": 10.0,
                "archivo": "resultados/rol_prueba_s2/grupo_01/V-12345678.json",
                "justificaciones": {
                    "1": "Porque la definición coincide | y el otro no.",
                    "2": "",
                },
                "avisos": [],
            },
            {
                "grupo": 2,
                "cedula": "V-87654321",
                "nombre": "López, Luis",
                "nota_recalculada": 8.0,
                "archivo": "resultados/rol_prueba_s2/grupo_02/V-87654321.json",
                "justificaciones": {"1": "Otra explicación.", "2": "También."},
                "avisos": ["la justificación de la pregunta 2 es casi idéntica a la de V-12345678"],
            },
        ],
        "respuestas_por_archivo": {
            "resultados/rol_prueba_s2/grupo_01/V-12345678.json": {"1": "A", "2": "B"},
            "resultados/rol_prueba_s2/grupo_02/V-87654321.json": {"1": "A", "2": "A"},
        },
    }


def main() -> None:
    referencias = C.extraer_referencias(ORIGINAL)
    comprobar("dos referencias", sorted(referencias) == [1, 2], str(sorted(referencias)))
    comprobar(
        "respuesta literal",
        referencias[1]["respuesta"] == "A. Uno.",
        referencias[1]["respuesta"],
    )
    comprobar(
        "razones con marca",
        [r["correcta"] for r in referencias[1]["razones"]] == [True, False],
        str(referencias[1]["razones"]),
    )

    for nombre, texto in (
        ("sin respuestas", ORIGINAL.replace("**Respuesta:** A. Uno.", "nada")),
        ("sin explicación", ORIGINAL.replace("**Explicación:**", "Sin explicación:")),
        ("sin razones", ORIGINAL.replace("- A ✓ Es la definición correcta.", "").replace("- B ✗ No corresponde.", "")),
        ("numeración con hueco", ORIGINAL.replace("## Pregunta 2", "## Pregunta 3")),
    ):
        try:
            C.extraer_referencias(texto)
        except C.ComparacionError:
            comprobar(f"{nombre} rechazado", True)
        else:
            comprobar(f"{nombre} rechazado", False)

    for archivo in sorted(
        (RAIZ / "cursos/CYBERSEGURIDAD/evaluaciones/web/SEMANA_02/fuentes").glob(
            "ROL_*_original_con_respuestas.md"
        )
    ):
        reales = C.extraer_referencias(archivo.read_text(encoding="utf-8"))
        comprobar(
            f"{archivo.name}: 10 referencias",
            sorted(reales) == list(range(1, 11)),
            str(sorted(reales)),
        )
        comprobar(
            f"{archivo.name}: razones en todas",
            all(r["razones"] for r in reales.values()),
        )

    comprobar(
        "celda Markdown sin saltos y con pipe escapado",
        C.celda_md("a|b\nc") == r"a\|b c",
        C.celda_md("a|b\nc"),
    )
    tex = C.celda_tex("50% & x_y ✓ `code`")
    for esperado in (r"\%", r"\&", r"\_", "(correcta)"):
        comprobar(f"escape LaTeX {esperado}", esperado in tex, tex)
    comprobar("sin backticks en LaTeX", "`" not in tex, tex)
    referencia_md = C.referencia_md(referencias[1])
    comprobar(
        "referencia legible",
        "Respuesta: A. Uno." in referencia_md and "✓" in referencia_md,
        referencia_md,
    )

    cuestionario = cuestionario_falso()
    filas = C.armar_filas([cuestionario])
    comprobar("una fila por alumno y pregunta", len(filas) == 4, str(len(filas)))
    primera = filas[0]
    comprobar("texto del alumno", "definición coincide" in primera["justificacion"])
    comprobar("respuesta del alumno", primera["respuesta"] == "A")
    comprobar("sin texto marcado", filas[1]["estado"] == "sin texto", filas[1]["estado"])
    comprobar("copiada marcada", filas[3]["estado"] == "copiada", filas[3]["estado"])
    comprobar(
        "determinismo de filas", C.armar_filas([cuestionario]) == filas
    )

    md = C.markdown_tabla(filas, [cuestionario])
    comprobar("resumen de filas", "> filas: 4" in md)
    comprobar("pipe escapado en tabla", r"a\|b" not in md and "definición coincide \\|" in md)
    comprobar("columna de veredicto vacía", "Veredicto docente |" in md)
    comprobar("markdown determinista", C.markdown_tabla(filas, [cuestionario]) == md)

    tex_completo = C.latex_tabla(filas, [cuestionario])
    comprobar("documento cerrado", tex_completo.rstrip().endswith(r"\end{document}"))
    comprobar("longtable", r"\begin{longtable}" in tex_completo)
    comprobar("sin unicode ✓/✗ en LaTeX", "✓" not in tex_completo and "✗" not in tex_completo)
    comprobar("veredicto en blanco", r"\underline{\hspace{0.9cm}}" in tex_completo)
    comprobar("markdown no califica", "No califica" in md)

    comprobar(
        "salida temporal permitida",
        C.D._git_ignorado(RAIZ / ".tmp" / "comparativa.md"),
    )
    comprobar(
        "salida pública rechazada",
        not C.D._git_ignorado(RAIZ / "README.md"),
    )

    comprobar(
        "patrón S02 sin cambiar",
        C.patron_fuentes("SEMANA_02") == "ROL_*_CUESTIONARIO_S2.md",
    )
    comprobar(
        "patrón S03 derivado",
        C.patron_fuentes("SEMANA_03") == "ROL_*_CUESTIONARIO_S3.md",
    )
    for invalida in ("S02", "SEMANA_2", "SEMANA_100", ""):
        try:
            C.patron_fuentes(invalida)
        except C.ComparacionError:
            comprobar(f"semana inválida {invalida!r} rechazada", True)
        else:
            comprobar(f"semana inválida {invalida!r} rechazada", False)

    ingles = (
        ORIGINAL.replace("**Respuesta:**", "**Answer:**")
        .replace("**Explicación:**", "**Explanation:**")
    )
    comprobar(
        " marcadores Answer/Explanation equivalentes",
        C.extraer_referencias(ingles) == referencias,
    )

    with tempfile.TemporaryDirectory(dir=RAIZ / ".tmp") as temporal:
        base = Path(temporal)
        fuente = base / "ROL_PRUEBA_CUESTIONARIO_S3.md"
        respuestas = base / "ROL_PRUEBA_CUESTIONARIO_S3_respuestas.md"
        fuente.write_text("# Prueba\n", encoding="utf-8")
        respuestas.write_text(ingles, encoding="utf-8")
        comprobar(
            "sin original usa el solucionario",
            C.ruta_referencia(fuente) == respuestas,
        )
        original = base / "ROL_PRUEBA_CUESTIONARIO_S3_original_con_respuestas.md"
        original.write_text(ORIGINAL, encoding="utf-8")
        comprobar(
            "con original gana el respaldo",
            C.ruta_referencia(fuente) == original,
        )

    for archivo in sorted(
        (RAIZ / "cursos/CYBERSEGURIDAD/evaluaciones/web/SEMANA_03/fuentes").glob(
            "ROL_*_CUESTIONARIO_S3.md"
        )
    ):
        datos = C.cargar_cuestionario(archivo)
        comprobar(
            f"{archivo.name}: 10 referencias reales",
            sorted(datos["referencias"]) == list(range(1, 11)),
        )
        comprobar(
            f"{archivo.name}: referencia desde solucionario",
            datos["referencia"] == f"{archivo.stem}_respuestas.md",
            datos["referencia"],
        )

    sucio = "umbral \u200bR4 ≥ 0,2 s ≤ 0,5 s – guía “R4”"
    limpio = C.unicode_a_texto(sucio)
    comprobar("space de ancho cero eliminado", "\u200b" not in limpio, repr(limpio))
    comprobar("operadores unicode convertidos", ">= 0,2 s <= 0,5 s" in limpio, limpio)
    comprobar("comillas tipográficas convertidas", '"R4"' in limpio, limpio)
    celda = C.celda_tex(sucio)
    for simbolo in ("\u200b", "≥", "≤", "–", "“", "”"):
        comprobar(f"{simbolo!r} no llega al LaTeX", simbolo not in celda, celda)
    comprobar("texto legible en la celda", "R4 >= 0,2 s" in celda, celda)

    comprobar(
        "clave de exclusión normalizada",
        C.clave_registro("rol_prueba_s2", " v-11111111 ") == "rol_prueba_s2:V-11111111",
    )
    aviso_mal = [
        {
            "cuestionario": "rol_prueba_s2",
            "cedula": "V-11111111",
            "grupo_real": 1,
            "rol_real": "Azul",
            "motivo": "Enlace ajeno.",
        }
    ]
    md_con = C.markdown_tabla(filas, [cuestionario], aviso_mal)
    comprobar(
        "aviso de mal dirigidas en Markdown",
        "> mal dirigidas: 1" in md_con and "Entregas mal dirigidas" in md_con,
    )
    comprobar("motivo en Markdown", "Enlace ajeno." in md_con)
    tex_con = C.latex_tabla(filas, [cuestionario], aviso_mal)
    comprobar(
        "aviso de mal dirigidas en LaTeX",
        "Entregas mal dirigidas" in tex_con and "Enlace ajeno." in tex_con,
    )
    comprobar(
        "sin mal dirigidas no cambia el resumen",
        "> mal dirigidas: 0" in md and "Entregas mal dirigidas" not in md,
    )

    with tempfile.TemporaryDirectory(dir=RAIZ / ".tmp") as temporal:
        base = Path(temporal)
        ruta_reglas = base / "mal_dirigidas.json"
        ruta_reglas.write_text(
            json.dumps({"reglas": aviso_mal}, ensure_ascii=False), encoding="utf-8"
        )
        comprobar(
            "sin archivo no hay exclusiones",
            C.leer_mal_dirigidas(base / "no_existe.json") == [],
        )
        leidas = C.leer_mal_dirigidas(ruta_reglas)
        comprobar("regla leída", len(leidas) == 1 and leidas[0]["rol_real"] == "Azul")
        duplicadas = dict(aviso_mal[0])
        ruta_reglas.write_text(
            json.dumps({"reglas": aviso_mal + [duplicadas]}, ensure_ascii=False),
            encoding="utf-8",
        )
        comprobar("reglas repetidas se deduplican", len(C.leer_mal_dirigidas(ruta_reglas)) == 1)
        for invalido in (
            '{"reglas": {}}',
            '{"reglas": [{"cuestionario": "solo"}]}',
            "esto no es JSON",
        ):
            ruta_reglas.write_text(invalido, encoding="utf-8")
            try:
                C.leer_mal_dirigidas(ruta_reglas)
            except C.ComparacionError:
                comprobar(f"reglas inválidas rechazadas: {invalido[:18]}", True)
            else:
                comprobar(f"reglas inválidas rechazadas: {invalido[:18]}", False)

        raiz_local = base / "resultados" / "rol_prueba_s2" / "grupo_01"
        raiz_local.mkdir(parents=True, exist_ok=True)
        for cedula in ("V-11111111", "V-22222222"):
            (raiz_local / f"{cedula}.json").write_text("{}", encoding="utf-8")
        cu_prueba = {
            "id": "rol_prueba_s2",
            "total": 2,
            "grupos": 2,
            "clave": {1: "A", 2: "A"},
            "items": [1, 2],
            "min_justificacion": 40,
            "registros": [],
            "respuestas_por_archivo": {},
        }
        regs, descartes, fuera = C.cargar_entregas(
            cu_prueba, repo="", rama="main", token=None, local=base,
            mal_dirigidas=aviso_mal,
        )
        comprobar("mal dirigida excluida antes de validar", not regs and len(fuera) == 1, str(fuera))
        comprobar(
            "no se cuenta como descarte",
            not any("V-11111111" in d for d in descartes),
            str(descartes),
        )
        comprobar(
            "la otra entrega sí se valida",
            any("V-22222222" in d for d in descartes),
            str(descartes),
        )

    print(f"OK: {PRUEBAS} aserciones de comparativa de justificaciones")


if __name__ == "__main__":
    main()
