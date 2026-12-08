#!/usr/bin/env python3
"""Pruebas de `execution/exclusiones_entregas.py` (capa 3, mal dirigidas).

Fijan el contrato sin red ni escritura fuera de tmp: la convención de ruta, la
lectura que FALLA ruidosamente con un JSON roto (nunca una exclusión a medias),
la normalización de cédula que hace casar una regla con su entrega, el filtrado
de registros ya validados, el mapa para anotar faltantes en el acta semanal, y
que una semana sin archivo (S03) queda intacta.

Ejecutar: python3 execution/test_exclusiones_entregas.py
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "execution"))

import exclusiones_entregas as EX  # noqa: E402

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


REGLAS_OK = {
    "semana": "SEMANA_02",
    "criterio": "entregas en el Worker equivocado",
    "reglas": [
        {
            "cuestionario": "rol_legal_cuestionario_s2",
            "cedula": "V-31825862",
            "grupo_real": 2,
            "rol_real": "Azul",
            "motivo": "Grupo 2 (Azul) entregó con el enlace Legal.",
        },
        {
            "cuestionario": "rol_legal_cuestionario_s2",
            "cedula": "V-31606689",
            "grupo_real": 2,
            "rol_real": "Azul",
            "motivo": "Grupo 2 (Azul) entregó con el enlace Legal.",
        },
    ],
}


def _escribir(d: Path, nombre: str, datos) -> Path:
    p = d / nombre
    p.write_text(
        datos if isinstance(datos, str) else json.dumps(datos, ensure_ascii=False),
        encoding="utf-8",
    )
    return p


def test_ruta_convencion() -> None:
    fuente = RAIZ / "cursos/X/evaluaciones/web/SEMANA_02/fuentes/ROL_LEGAL.md"
    ruta = EX.ruta_mal_dirigidas([fuente])
    comprobar(
        "convención desde la fuente",
        ruta == fuente.parent.parent / "revision" / "mal_dirigidas.json",
        str(ruta),
    )
    explicita = RAIZ / "otro.json"
    comprobar(
        "explícita gana",
        EX.ruta_mal_dirigidas([fuente], explicita) == explicita,
    )
    comprobar("sin fuentes ni explícita -> None", EX.ruta_mal_dirigidas([]) is None)
    comprobar("None explícita no inventa", EX.ruta_mal_dirigidas(None) is None)
    # ruta_por_semana usa la MISMA convención vista desde la semana
    comprobar(
        "ruta_por_semana",
        EX.ruta_por_semana(RAIZ, "CYBERSEGURIDAD", 2)
        == RAIZ / "cursos/CYBERSEGURIDAD/evaluaciones/web/SEMANA_02/revision/mal_dirigidas.json",
        str(EX.ruta_por_semana(RAIZ, "CYBERSEGURIDAD", 2)),
    )
    comprobar(
        "ruta_por_semana zero-pads",
        EX.ruta_por_semana(RAIZ, "C", 3).name == "mal_dirigidas.json"
        and "SEMANA_03" in str(EX.ruta_por_semana(RAIZ, "C", 3)),
    )


def test_clave_registro_normaliza() -> None:
    comprobar(
        "cédula ya normalizada",
        EX.clave_registro("q", "V-31825862") == "q:V-31825862",
    )
    comprobar(
        "puntos y minúscula normalizan igual",
        EX.clave_registro("q", "v-31.825.862") == "q:V-31825862",
        EX.clave_registro("q", "v-31.825.862"),
    )
    comprobar(
        "espacios normalizan",
        EX.clave_registro("q", "V 31825862") == "q:V-31825862",
    )
    comprobar(
        "cuestionario distinto -> clave distinta",
        EX.clave_registro("a", "V-1") != EX.clave_registro("b", "V-1"),
    )


def test_leer_valido() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        p = _escribir(d, "mal_dirigidas.json", REGLAS_OK)
        reglas = EX.leer_mal_dirigidas(p)
        comprobar("dos reglas", len(reglas) == 2, str(len(reglas)))
        comprobar(
            "ordenadas por cédula",
            [r["cedula"] for r in reglas] == sorted(r["cedula"] for r in reglas),
        )
        comprobar(
            "conserva grupo_real y rol_real",
            all(r["grupo_real"] == 2 and r["rol_real"] == "Azul" for r in reglas),
        )
        comprobar(
            "conserva motivo",
            all(r["motivo"].startswith("Grupo 2") for r in reglas),
        )


def test_leer_duplicado_colapsa() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        dup = {
            "reglas": [
                {"cuestionario": "q", "cedula": "V-1", "motivo": "a"},
                {"cuestionario": "q", "cedula": "v-1", "motivo": "b"},  # misma clave
            ]
        }
        p = _escribir(d, "mal.json", dup)
        reglas = EX.leer_mal_dirigidas(p)
        comprobar("duplicada colapsa a la primera", len(reglas) == 1, str(len(reglas)))
        comprobar("gana la primera", reglas[0]["motivo"] == "a", reglas[0]["motivo"])


def test_leer_roto_falla_ruidoso() -> None:
    casos = {
        "reglas no es lista": '{"reglas": "no"}',
        "sin reglas": '{"semana": "S02"}',
        "regla no objeto": '{"reglas": [1, 2]}',
        "falta cuestionario": '{"reglas": [{"cedula": "V-1", "motivo": "m"}]}',
        "falta cedula": '{"reglas": [{"cuestionario": "q", "motivo": "m"}]}',
        "falta motivo": '{"reglas": [{"cuestionario": "q", "cedula": "V-1"}]}',
        "json inválido": "{no json",
    }
    for nombre, contenido in casos.items():
        with tempfile.TemporaryDirectory() as tmp:
            p = _escribir(Path(tmp), "mal.json", contenido)
            try:
                EX.leer_mal_dirigidas(p)
            except EX.ExclusionError as exc:
                comprobar(f"roto ({nombre}) -> code 3", exc.code == 3, str(exc.code))
            else:
                comprobar(f"roto ({nombre}) lanza", False, "no lanzó")


def test_ausente_y_none_vacios() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        comprobar(
            "archivo ausente -> []",
            EX.leer_mal_dirigidas(d / "noexiste.json") == [],
        )
    comprobar("ruta None -> []", EX.leer_mal_dirigidas(None) == [])


def test_reglas_para() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        p = _escribir(Path(tmp), "mal.json", REGLAS_OK)
        reglas = EX.leer_mal_dirigidas(p)
    indice = EX.reglas_para(reglas, "rol_legal_cuestionario_s2")
    comprobar("índice por cuestionario", len(indice) == 2, str(len(indice)))
    comprobar(
        "claves del índice",
        set(indice) == {"rol_legal_cuestionario_s2:V-31825862",
                        "rol_legal_cuestionario_s2:V-31606689"},
        str(set(indice)),
    )
    comprobar(
        "otro cuestionario -> vacío",
        EX.reglas_para(reglas, "rol_azul_cuestionario_s2") == {},
    )


def test_filtrar() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        p = _escribir(Path(tmp), "mal.json", REGLAS_OK)
        reglas = EX.leer_mal_dirigidas(p)
    registros = [
        {"cedula": "V-31825862", "nombre": "Delgado", "grupo": 2, "archivo": "a"},
        {"cedula": "V-31606689", "nombre": "López", "grupo": 2, "archivo": "b"},
        {"cedula": "V-29855978", "nombre": "Rodríguez", "grupo": 4, "archivo": "c"},
        {"cedula": "V-31157564", "nombre": "Caña", "grupo": 4, "archivo": "d"},
    ]
    validos, excluidos = EX.filtrar(registros, reglas, "rol_legal_cuestionario_s2")
    comprobar("2 válidos", len(validos) == 2, str(len(validos)))
    comprobar(
        "válidos son los del grupo 4",
        {v["cedula"] for v in validos} == {"V-29855978", "V-31157564"},
    )
    comprobar("2 excluidos", len(excluidos) == 2, str(len(excluidos)))
    comprobar(
        "excluidos llevan nombre y grupo_archivado",
        all(e["nombre"] and e["grupo_archivado"] == 2 for e in excluidos),
    )
    comprobar(
        "excluidos llevan grupo_real/rol_real/motivo",
        all(e["grupo_real"] == 2 and e["rol_real"] == "Azul" and e["motivo"] for e in excluidos),
    )
    # invariante: válidos + excluidos == entrada
    comprobar("invariante de partición", len(validos) + len(excluidos) == len(registros))
    # otro cuestionario no excluye nada
    v2, e2 = EX.filtrar(registros, reglas, "rol_azul_cuestionario_s2")
    comprobar("otro cuestionario no excluye", len(v2) == 4 and e2 == [])


def test_cedulas_mal_dirigidas() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        p = _escribir(Path(tmp), "mal.json", REGLAS_OK)
        reglas = EX.leer_mal_dirigidas(p)
    mapa = EX.cedulas_mal_dirigidas(reglas)
    comprobar("mapa por cédula", set(mapa) == {"V-31825862", "V-31606689"}, str(set(mapa)))
    comprobar("valor es la regla", mapa["V-31825862"]["rol_real"] == "Azul")


def main() -> int:
    for nombre, funcion in sorted(globals().items()):
        if nombre.startswith("test_") and callable(funcion):
            print(nombre)
            funcion()
    print(f"\n{PRUEBAS - len(FALLOS)}/{PRUEBAS} aserciones OK")
    if FALLOS:
        print("FALLOS:")
        for f in FALLOS:
            print(f"  - {f}")
        return 1
    print("Sin fallos.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
