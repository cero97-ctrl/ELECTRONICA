#!/usr/bin/env python3
"""Pruebas sin red de la barrera de visibilidad (`visibilidad_repo.py`).

Verifica la regla pura: bloquea con secretos publicados o no medidos, avisa sin
bloquear por secretos latentes, cédulas e histórico, y nunca devuelve el valor
de un secreto. No llama a git ni a GitHub.
"""

from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "execution"))
import visibilidad_repo as V  # noqa: E402

_ASERCIONES = 0


def comprobar(descripcion: str, condicion: bool) -> None:
    global _ASERCIONES
    _ASERCIONES += 1
    if not condicion:
        raise AssertionError(descripcion)


def _secretos(estado: str, publicados=None, latentes=None, resumen: str = "") -> dict:
    return {
        "dimension": "secretos",
        "estado": estado,
        "resumen": resumen,
        "evidencia": {
            "secretos_publicados": publicados or [],
            "secretos_latentes": latentes or [],
        },
    }


def test_es_ruta_sensible() -> None:
    for ruta in (
        "secretos.txt",
        "curso/.env",
        ".env.local",
        "nomina_oficial.csv",
        "certs/servidor.pem",
        "llaves/privada.KEY",
        "algo.p12",
    ):
        comprobar(f"debe ser sensible: {ruta}", V.es_ruta_sensible(ruta))
    for ruta in ("docs/notas.md", "execution/visibilidad_repo.py", "cursos/curso.yaml"):
        comprobar(f"no debe ser sensible: {ruta}", not V.es_ruta_sensible(ruta))
    comprobar("case-insensitive", V.es_ruta_sensible("NOMINA.TXT"))
    comprobar("ruta con subdirectorio", V.es_ruta_sensible("a/b/c/secretos.txt"))


def test_filtrar_historico() -> None:
    rutas = [
        "certs/viejo.pem",
        "docs/notas.md",
        "certs/viejo.pem",
        "",
        "  ",
        "b/.env",
        "nomina_2024.csv",
    ]
    filtradas = V.filtrar_historico(rutas)
    comprobar(
        "solo sensibles y ordenadas",
        filtradas == ["b/.env", "certs/viejo.pem", "nomina_2024.csv"],
    )
    comprobar("sin duplicados", filtradas.count("certs/viejo.pem") == 1)
    comprobar("vacío -> lista vacía", V.filtrar_historico([]) == [])
    comprobar("solo ruido -> vacío", V.filtrar_historico(["a.md", ""]) == [])


def test_contar_cedulas() -> None:
    salida = "\n".join(
        [
            "Sessions/2026-11-24_apertura.md",
            "execution/test_comparar_justificaciones.py",
            "cursos/CYBERSEGURIDAD/curso.yaml",
            "",
            "  Sessions/otra.md  ",
        ]
    )
    rutas = V.contar_cedulas(salida)
    comprobar("excluye fixtures", "execution/test_comparar_justificaciones.py" not in rutas)
    comprobar("recorta espacios", "Sessions/otra.md" in rutas)
    comprobar("ordena", rutas == sorted(rutas))
    comprobar("dos rutas", len(rutas) == 3)
    comprobar("salida vacía", V.contar_cedulas("") == [])
    comprobar("solo fixtures", V.contar_cedulas("execution/test_x.py\n") == [])


def test_barrera_bloquea_secretos_publicados() -> None:
    secretos = _secretos(
        "fallo",
        publicados=[
            {"fichero": "config.py", "linea": "3", "tipo": "api_key", "evidencia": "SUPERSECRETO123"},
        ],
    )
    veredicto = V.evaluar_barrera(secretos, [], [])
    comprobar("no permitido", veredicto["permitido"] is False)
    comprobar("un motivo", len(veredicto["motivos"]) == 1)
    comprobar("nombra el fichero", "config.py:3" in veredicto["motivos"][0])
    comprobar("manda rotar", "rota" in veredicto["motivos"][0])
    comprobar(
        "nunca devuelve el valor",
        "SUPERSECRETO123" not in " ".join(veredicto["motivos"] + veredicto["avisos"]),
    )
    comprobar("resumen = primer motivo", veredicto["resumen"] == veredicto["motivos"][0])


def test_barrera_bloquea_sin_medicion() -> None:
    for secretos in (_secretos("no_verificado", resumen="git falló"), None, {}):
        veredicto = V.evaluar_barrera(secretos, [], [])
        comprobar(f"bloquea con {secretos!r:.20}", veredicto["permitido"] is False)
        comprobar("motivo menciona la verificación", "verificar" in veredicto["motivos"][0])


def test_barrera_avisa_sin_bloquear() -> None:
    veredicto = V.evaluar_barrera(
        _secretos("aviso", latentes=[{"fichero": ".env.bak"}]),
        ["Sessions/uno.md", "Sessions/dos.md", "Sessions/tres.md", "Sessions/cuatro.md"],
        ["certs/viejo.pem"],
    )
    comprobar("permitido", veredicto["permitido"] is True)
    comprobar("sin motivos", veredicto["motivos"] == [])
    comprobar("tres avisos", len(veredicto["avisos"]) == 3)
    comprobar("latente nombrado", ".env.bak" in veredicto["avisos"][0])
    comprobar("cuenta cédulas", "4 fichero(s)" in veredicto["avisos"][1])
    comprobar("histórico nombrado", "certs/viejo.pem" in veredicto["avisos"][2])
    comprobar("resumen no vacío", veredicto["resumen"].startswith("sin bloqueos"))


def test_barrera_limpia() -> None:
    veredicto = V.evaluar_barrera(_secretos("ok"), [], [])
    comprobar("permitido", veredicto["permitido"] is True)
    comprobar("sin avisos", veredicto["avisos"] == [])
    comprobar("sin motivos", veredicto["motivos"] == [])
    comprobar("resumen explícito", "sin hallazgos" in veredicto["resumen"])


def test_muestra_se_recorta() -> None:
    muchas = [f"Sessions/f{i}.md" for i in range(5)]
    veredicto = V.evaluar_barrera(_secretos("ok"), muchas, [])
    comprobar("menciona 'más'", "y 2 más" in veredicto["avisos"][0])
    comprobar("solo tres rutas", veredicto["avisos"][0].count("Sessions/f") == 3)


def test_orden_estable_del_veredicto() -> None:
    """Mismo estado -> mismos motivos y avisos, en el mismo orden."""
    secretos = _secretos("aviso", latentes=[{"fichero": "b/.env"}, {"fichero": "a/.env"}])
    primero = V.evaluar_barrera(secretos, ["Sessions/z.md", "Sessions/a.md"], ["x/.env", "y/.pem"])
    segundo = V.evaluar_barrera(secretos, ["Sessions/z.md", "Sessions/a.md"], ["x/.env", "y/.pem"])
    comprobar("determinista", primero == segundo)


def main() -> int:
    pruebas = [obj for nombre, obj in sorted(globals().items()) if nombre.startswith("test_")]
    fallos = 0
    for prueba in pruebas:
        try:
            prueba()
        except AssertionError as exc:
            fallos += 1
            print(f"FALLO {prueba.__name__}: {exc}")
    print(f"\n{'OK' if not fallos else 'FALLOS'}: {_ASERCIONES} aserciones")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
