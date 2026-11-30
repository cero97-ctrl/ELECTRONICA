#!/usr/bin/env python3
"""Contratos puros del detector de huellas literales (sin red y sin compilar)."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "execution"))
sys.path.insert(0, str(RAIZ))
import detectar_copias_informes_grupos as D  # noqa: E402
import flujo_detectar_copias_informes_grupos as F  # noqa: E402

PRUEBAS = 0


def comprobar(nombre: str, condicion: bool, detalle: str = "") -> None:
    global PRUEBAS
    PRUEBAS += 1
    if not condicion:
        raise AssertionError(f"{nombre}: {detalle}")


FRASE = ("la corriente circulara por la resistencia de diez kilo ohmios "
         "y el capacitor de entrada carga durante medio segundo")
OTRA = ("el voltaje de salida se mide en el borne positivo con el osciloscopio "
        "y el valor obtenido se registra en la tabla de datos")


def documentos() -> list[dict]:
    return [
        {"grupo": 2, "repo": "r2", "ruta": "semana_02/b.md", "texto": OTRA},
        {"grupo": 1, "repo": "r1", "ruta": "semana_02/a.md", "texto": FRASE},
    ]


def test_normalizar() -> None:
    comprobar("tildes y mayusculas", D.normalizar("El Caios, Árbol— robusto") == "el caios arbol robusto")
    comprobar("simbolos", D.palabras("R=10kΩ; i(t)=2A") == ["r", "10k", "i", "t", "2a"])
    comprobar("vacio", D.palabras(None) == [])
    comprobar("nulo", D.normalizar(123) == "123")


def test_shinglas() -> None:
    comprobar("corta", D.shinglas(["a", "b"], 3) == [])
    comprobar("justo", D.shinglas(["a", "b", "c"], 3) == [("a", "b", "c")])
    comprobar("dos", D.shinglas(["a", "b", "c", "d"], 3) ==
              [("a", "b", "c"), ("b", "c", "d")])
    try:
        D.shinglas(["a"], 0)
    except D.DeteccionError:
        comprobar("n invalido", True)
    else:
        comprobar("n invalido", False)


def test_indice_es_determinista_y_esta_ordenado() -> None:
    indice = D.indice_corpus(documentos(), 3)
    comprobar("clave presente", ("el", "voltaje", "de") in indice)
    for clave, entradas in indice.items():
        comprobar("sin duplicados", len(entradas) == len(set(entradas)), str(clave))
    comprobar("mismo indice", indice == D.indice_corpus(list(reversed(documentos())), 3))


def test_una_copia_literal_larga() -> None:
    docs = documentos()
    indice = D.indice_corpus(docs, 5)
    spans, total = D.buscar_spans("Yo creo que " + FRASE + " porque si.", indice, docs, 5)
    comprobar("un span", len(spans) == 1, str(spans))
    comprobar("origen", spans[0]["ruta"] == "semana_02/a.md")
    comprobar("longitud", spans[0]["longitud"] >= 19, str(spans[0]["longitud"]))
    comprobar("origen corpus", spans[0]["span_corpus"] == spans[0]["span"])
    comprobar("total", total > spans[0]["longitud"])
    comprobar("indeterminada con un span corto",
              D.clasificar(spans, total, 5)["senal"] == "indeterminada")
    comprobar("fuerte con un span largo", D.clasificar(
        [{"ruta": "a", "longitud": 35, "inicio": 0}], 50, 5)["senal"] == "huella literal fuerte")
    comprobar("cobertura", 0 < D.clasificar(spans, total, 5)["cobertura_pct"] <= 100)


def test_dos_spans_cortos_tambien_son_fuertes() -> None:
    docs = [
        {"grupo": 1, "repo": "r1", "ruta": "semana_02/a.md",
         "texto": "alpha beta gamma delta epsilon zeta eta theta iota kappa"},
        {"grupo": 2, "repo": "r2", "ruta": "semana_02/b.md",
         "texto": "mu nu xi omicron pi rho sigma tau upsilon phi chi psi omega"},
    ]
    indice = D.indice_corpus(docs, 3)
    spans, total = D.buscar_spans(
        "alpha beta gamma delta xy mu nu xi omicron pi rho", indice, docs, 3)
    comprobar("dos spans", len(spans) == 2, str(spans))
    comprobar("clasificacion", D.clasificar(spans, total, 3)["senal"] == "huella literal fuerte")


def test_un_span_corto_queda_indeterminado() -> None:
    docs = [{"grupo": 1, "repo": "r1", "ruta": "semana_02/a.md", "texto": FRASE}]
    indice = D.indice_corpus(docs, 15)
    spans, total = D.buscar_spans(FRASE, indice, docs, 15)
    comprobar("hay span", bool(spans))
    comprobar("indeterminada", D.clasificar(spans, total, 15,
                                            umbral_fuerte=30, min_spans=2)["senal"] == "indeterminada")


def test_sin_huella_y_sin_texto() -> None:
    docs = documentos()
    indice = D.indice_corpus(docs, 15)
    spans, total = D.buscar_spans("nada de esto aparece en los informes del grupo", indice, docs, 15)
    comprobar("sin spans", spans == [])
    comprobar("sin huella", D.clasificar(spans, total, 15)["senal"] == "sin huella")
    comprobar("cero cobertura", D.clasificar(spans, total, 15)["cobertura_pct"] == 0.0)
    filas = [{
        "cuestionario": "q", "titulo": "T", "grupo": 1, "cedula": "V-1",
        "nombre": "N", "pregunta": 1, "estado": "sin texto", "justificacion": "   ",
    }]
    resultado = D.analizar(filas, docs, 15)
    comprobar("sin texto", resultado[0]["senal"] == "sin texto")
    comprobar("veredicto en blanco", resultado[0]["veredicto"] == "")


def test_exclusion_de_ruta_y_solapados() -> None:
    docs = documentos()
    indice = D.indice_corpus(docs, 5)
    spans, _ = D.buscar_spans(FRASE, indice, docs, 5,
                             excluir_rutas=("semana_02/a.md",))
    comprobar("ruta excluida", all(s["ruta"] != "semana_02/a.md" for s in spans), str(spans))
    solapados = [
        {"ruta": "b", "inicio": 0, "longitud": 20},
        {"ruta": "a", "inicio": 3, "longitud": 25},
        {"ruta": "c", "inicio": 40, "longitud": 15},
    ]
    elegidos = D.seleccionar_spans(solapados)
    comprobar("gana el largo", [s["ruta"] for s in elegidos] == ["a", "c"])


def test_corpus_y_exclusion_de_secretos() -> None:
    with tempfile.TemporaryDirectory() as temporal:
        ruta = Path(temporal) / "corpus.json"
        ruta.write_text(json.dumps({
            "prefijo": "semana_02/",
            "repos": [{"grupo": 1, "repo": "o/r", "sha": "abc123"}],
            "excluir_nombres": ["secretos.txt", "*.pem"],
        }), encoding="utf-8")
        datos = D.cargar_corpus(ruta)
        comprobar("prefijo", datos["prefijo"] == "semana_02/")
        comprobar("secreto por nombre", D._excluida("x/secretos.txt", datos["excluir_nombres"]))
        comprobar("pem por nombre", D._excluida("x/clave.pem", datos["excluir_nombres"]))
        comprobar("informe permitido", not D._excluida("semana_02/informe.md", datos["excluir_nombres"]))
        mal = Path(temporal) / "mal.json"
        mal.write_text('{"prefijo": "semana_02"}', encoding="utf-8")
        try:
            D.cargar_corpus(mal)
        except D.DeteccionError as exc:
            comprobar("corpus invalido", exc.code == D.EXIT_DATOS)
        else:
            comprobar("corpus invalido", False)


def test_markdown_privado_y_determinista() -> None:
    filas = D.analizar([{
        "cuestionario": "q", "titulo": "T", "grupo": 1, "cedula": "V-1",
        "nombre": "N", "pregunta": 1, "estado": "ok", "justificacion": FRASE,
    }], documentos(), 5)
    meta = {
        "n": 5, "umbral_fuerte": 30, "min_spans": 2,
        "entregas": 1, "mal_dirigidas": [], "descartados": [], "documentos": 2,
        "corpus": {"prefijo": "semana_02/", "repos": [
            {"grupo": 1, "repo": "o/r", "sha": "abcdef123456"}]},
    }
    md = D.markdown_informe(filas, meta)
    comprobar("cabecera", md.startswith("# Huellas literales"))
    comprobar("privado", "uso docente, privado" in md)
    comprobar("limite", "NO decide autoría" in md and "no prueba" in md)
    comprobar("veredicto en blanco", "| Veredicto docente |" in md)
    comprobar("sin nota", "nota" not in md.lower())
    comprobar("determinista", md == D.markdown_informe(filas, meta))


def test_corpus_declarado_idempotente_y_fecha() -> None:
    directiva = {
        "corpus": {
            "semana": "SEMANA_02",
            "prefijo": "semana_02/",
            "fecha_evidencia": "2026-11-30T15:03:16Z",
            "repos": [{"grupo": "1", "repo": "o/r", "sha": "abc"}],
            "excluir_nombres": ["secretos.txt"],
        }
    }
    with tempfile.TemporaryDirectory() as temporal:
        destino = Path(temporal) / "corpus.json"
        primero = F.materializar_corpus(directiva, destino, None, False)
        comprobar("escribe corpus", destino.is_file())
        comprobar("grupo entero", primero["repos"][0]["grupo"] == 1)
        segundo = F.materializar_corpus(directiva, destino, None, False)
        comprobar("reutiliza sin fecha", segundo == primero)
        tercero = F.materializar_corpus(directiva, destino, "2026-12-01T00:00:00Z", False)
        comprobar("fecha manda", tercero["fecha_evidencia"] == "2026-12-01T00:00:00Z")
        comprobar("fecha escrita", json.loads(destino.read_text())["fecha_evidencia"]
                  == "2026-12-01T00:00:00Z")
        mal = Path(temporal) / "mal.yaml"
        mal.write_text("version: 1\n", encoding="utf-8")
        try:
            F.leer_directiva(mal)
        except ValueError:
            comprobar("directiva sin corpus", True)
        else:
            comprobar("directiva sin corpus", False)


def test_codigos_y_barrera_de_rutas() -> None:
    comprobar("codigos", (D.EXIT_OK, D.EXIT_IO, D.EXIT_DATOS, D.EXIT_RED,
                          D.EXIT_INVALIDOS, D.EXIT_VERIFICACION) == (0, 1, 3, 4, 5, 6))
    comprobar("umbral por defecto", D.SPAN_FUERTE >= D.MIN_SPANS_FUERTES)


def main() -> int:
    for nombre, funcion in sorted(globals().items()):
        if nombre.startswith("test_") and callable(funcion):
            funcion()
    print(f"OK: {PRUEBAS} aserciones")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
