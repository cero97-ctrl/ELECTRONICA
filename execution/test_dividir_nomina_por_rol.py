#!/usr/bin/env python3
"""Pruebas del divisor de nómina por rol.

Fijan el contrato sin red:

- la cédula se normaliza con la regla compartida (`V 32.640.887` -> `V-32640887`);
- la nómina conserva su orden y una cédula repetida se avisa, no se duplica;
- el reparto del 7 dic (2/3/3/3 = 11) sale exacto y suma la nómina;
- una entrada incoherente no escribe nada (todo o nada) y sale con código 3;
- el orden de cada lista es el de la nómina, no el del reparto (determinismo);
- las líneas de salida son las originales: nombres y acentos intactos.

Ejecutar: python3 execution/test_dividir_nomina_por_rol.py
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SCRIPT = RAIZ / "execution/dividir_nomina_por_rol.py"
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


D = _cargar("dividir_bajo_test", SCRIPT)

NOMINA = """\
31157199\tALFONZO REYES\tDEREK ALEXANDER
31604601\tCABALLERO BARRETO\tANDIRSON MOISE
31157564\tCAÑA VELASQUEZ\tJEFFERSON JAVIER
31825862\tDELGADO TRUJILLO\tALEJANDRA JOSÉ
31764504\tDIAZ BOADA\tJESUS MIGUEL
31606689\tLÓPEZ LÓPEZ\tMARÍA CELENIA
31686569\tMARQUEZ DE SOUSA\tVICTOR MANUEL
32640887\tPAREJO CASTAÑEDA\tLUIS EDUARDO
29855978\tRODRIGUEZ NUÑEZ\tJUAN ANDRES
31157177\tVELASQUEZ FARIÑAS\tROBERT ALEXANDER
31686438\tZAPATA RODRIGUEZ\tLORENA JOSÉ
"""

REPARTO = """\
cedula,rol
32640887,rojo
31764504,rojo
31686438,azul
31606689,azul
31825862,azul
31604601,purpura
31157177,purpura
31686569,purpura
31157564,legal
29855978,legal
31157199,legal
"""


def _correr(argumentos: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *argumentos],
        capture_output=True,
        text=True,
        cwd=cwd or RAIZ,
    )


def _escribir(tmp: Path, nomina: str = NOMINA, reparto: str = REPARTO) -> tuple[Path, Path]:
    n = tmp / "alumnos_ciber.csv"
    r = tmp / "alumnos_roles.csv"
    n.write_text(nomina, encoding="utf-8")
    r.write_text(reparto, encoding="utf-8")
    return n, r


def test_lectura_nomina() -> None:
    print("\n-- Lectura de la nómina")
    with tempfile.TemporaryDirectory() as tmp:
        ruta = Path(tmp) / "nomina.csv"
        ruta.write_text(
            "cedula\tapellido\tnombre\n"  # encabezado: se ignora
            "32.640.887\tPAREJO\tLUIS\n"
            "\n"
            "v 31.764.504\tDIAZ\tJESUS\n"
            "32640887\tPAREJO\tLUIS (repetido)\n"
            "no-es-cedula\tX\tY\n",
            encoding="utf-8",
        )
        filas, avisos = D.leer_nomina(ruta)
        comprobar("dos filas legibles", len(filas) == 2, str(filas))
        comprobar("primera normalizada", filas[0][0] == "V-32640887", filas[0][0])
        comprobar("segunda normalizada con espacios", filas[1][0] == "V-31764504", filas[1][0])
        comprobar("línea original conservada", "32.640.887" in filas[0][1], filas[0][1])
        comprobar("repetida se avisa", any("repetida" in a for a in avisos), str(avisos))
        comprobar("el aviso no duplica filas", len(filas) == 2, str(len(filas)))

        vacia = Path(tmp) / "vacia.csv"
        vacia.write_text("cedula,nombre\n1,2\n", encoding="utf-8")
        try:
            D.leer_nomina(vacia)
            comprobar("nómina sin cédulas falla", False)
        except ValueError:
            comprobar("nómina sin cédulas falla", True)


def test_dividir_reparto_real() -> None:
    print("\n-- Reparto del 7 dic (2/3/3/3)")
    with tempfile.TemporaryDirectory() as tmp:
        n, r = _escribir(Path(tmp))
        nomina, _ = D.leer_nomina(n)
        reparto, _ = D.leer_reparto(r)
        salida = D.dividir(nomina, reparto)
        comprobar("sin problemas", salida["problemas"] == [], str(salida["problemas"]))
        comprobar("total 11", salida["total"] == 11, str(salida["total"]))
        tamanos = {rol: len(f) for rol, f in salida["por_rol"].items()}
        comprobar("rojo 2", tamanos["rojo"] == 2, str(tamanos))
        comprobar("azul 3", tamanos["azul"] == 3, str(tamanos))
        comprobar("purpura 3", tamanos["purpura"] == 3, str(tamanos))
        comprobar("legal 3", tamanos["legal"] == 3, str(tamanos))
        comprobar("suma la nómina", sum(tamanos.values()) == 11, str(tamanos))
        todos = [c for f in salida["por_rol"].values() for c, _ in f]
        comprobar("sin repetidos", len(todos) == len(set(todos)), str(todos))
        comprobar(
            "Parejo y Díaz en rojo",
            [c for c, _ in salida["por_rol"]["rojo"]] == ["V-31764504", "V-32640887"],
            str(salida["por_rol"]["rojo"]),
        )
        comprobar(
            "legal incluye a Alfonzo",
            "V-31157199" in [c for c, _ in salida["por_rol"]["legal"]],
            str(salida["por_rol"]["legal"]),
        )


def test_orden_de_la_nomina() -> None:
    print("\n-- El orden manda la nómina, no el reparto")
    with tempfile.TemporaryDirectory() as tmp:
        n, r = _escribir(Path(tmp))
        nomina, _ = D.leer_nomina(n)
        reparto, _ = D.leer_reparto(r)
        reparto_invertido = list(reversed(reparto))
        a = D.dividir(nomina, reparto)
        b = D.dividir(nomina, reparto_invertido)
        comprobar(
            "mismo resultado con el reparto invertido",
            {k: [c for c, _ in v] for k, v in a["por_rol"].items()}
            == {k: [c for c, _ in v] for k, v in b["por_rol"].items()},
        )
        comprobar(
            "la salida es idéntica byte a byte",
            D.texto_lista(a["por_rol"]["azul"]) == D.texto_lista(b["por_rol"]["azul"]),
        )
        comprobar("termina en salto de línea", D.texto_lista(a["por_rol"]["rojo"]).endswith("\n"))


def test_problemas() -> None:
    print("\n-- Entradas incoherentes")
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        nomina, _ = D.leer_nomina(_escribir(tmp_path)[0])

        def con_reparto(texto: str) -> dict:
            ruta = tmp_path / "r.csv"
            ruta.write_text(texto, encoding="utf-8")
            reparto, avisos = D.leer_reparto(ruta)
            salida = D.dividir(nomina, reparto)
            salida["avisos_lectura"] = avisos
            return salida

        sin_rol = con_reparto(REPARTO.replace("31157199,legal\n", ""))
        comprobar(
            "cédula sin rol se reporta",
            any("no tiene rol" in p and "V-31157199" in p for p in sin_rol["problemas"]),
            str(sin_rol["problemas"]),
        )
        comprobar("no se llena por_rol con problemas", all(not f for f in sin_rol["por_rol"].values()))

        rol_malo = con_reparto(REPARTO.replace("31686438,azul", "31686438,verde"))
        comprobar(
            "rol desconocido se reporta",
            any("rol desconocido 'verde'" in p for p in rol_malo["problemas"]),
            str(rol_malo["problemas"]),
        )

        repetida = con_reparto(REPARTO + "32640887,azul\n")
        comprobar(
            "cédula repetida en el reparto se reporta",
            any("repetida V-32640887" in p for p in repetida["problemas"]),
            str(repetida["problemas"]),
        )

        ajena = con_reparto(REPARTO + "V-12345678,rojo\n")
        comprobar(
            "cédula ajena a la nómina se reporta",
            any("no está en la nómina" in p for p in ajena["problemas"]),
            str(ajena["problemas"]),
        )

        ilegible = con_reparto(REPARTO + "no-es-cedula,rojo\n")
        comprobar(
            "cédula ilegible se reporta",
            any("cédula ilegible" in p for p in ilegible["problemas"]),
            str(ilegible["problemas"]),
        )

        corta = con_reparto("32640887\n")
        comprobar(
            "línea sin rol se avisa al leer",
            any("faltan columnas" in a for a in corta["avisos_lectura"]),
            str(corta["avisos_lectura"]),
        )

        vacio = D.dividir(nomina, [])
        comprobar(
            "reparto vacío deja todos sin rol",
            any("no tiene rol" in p for p in vacio["problemas"]),
            str(vacio["problemas"][:2]),
        )


def test_rol_vacio() -> None:
    print("\n-- Rol sin alumnos")
    with tempfile.TemporaryDirectory() as tmp:
        n, r = _escribir(Path(tmp))
        nomina, _ = D.leer_nomina(n)
        reparto, _ = D.leer_reparto(r)
        salida = D.dividir(nomina, reparto, roles=("rojo", "azul", "purpura", "legal", "extra"))
        comprobar(
            "rol extra vacío se reporta",
            any("'extra' no tiene alumnos" in p for p in salida["problemas"]),
            str(salida["problemas"]),
        )


def test_todo_o_nada() -> None:
    print("\n-- Todo o nada (no se escribe nada con problemas)")
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        n, r = _escribir(tmp_path, reparto=REPARTO.replace("31157199,legal\n", ""))
        proc = _correr(["--nomina", str(n), "--reparto", str(r), "--json"])
        comprobar("sale 3", proc.returncode == 3, proc.stdout + proc.stderr)
        comprobar("reporta problemas", "no tiene rol" in (proc.stdout + proc.stderr))
        generados = sorted(p.name for p in tmp_path.glob("alumnos_*.csv"))
        comprobar("no generó listas", generados == ["alumnos_ciber.csv", "alumnos_roles.csv"], str(generados))


def test_cli() -> None:
    print("\n-- CLI")
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        n, r = _escribir(tmp_path)
        proc = _correr(["--nomina", str(n), "--reparto", str(r), "--json"])
        comprobar("sale 0", proc.returncode == 0, proc.stdout + proc.stderr)
        datos = json.loads(proc.stdout)
        comprobar("status ok", datos["status"] == "ok", datos["status"])
        comprobar("cuatro roles", set(datos["roles"]) == {"rojo", "azul", "purpura", "legal"})
        comprobar("escribió rojo", (tmp_path / "alumnos_rojo.csv").exists())
        comprobar("escribió legal", (tmp_path / "alumnos_legal.csv").exists())
        comprobar(
            "la lista de azul tiene 3 líneas",
            len((tmp_path / "alumnos_azul.csv").read_text(encoding="utf-8").splitlines()) == 3,
        )

        otra = tmp_path / "otro"
        proc = _correr(["--nomina", str(n), "--reparto", str(r), "--salida-dir", str(otra)])
        comprobar("--salida-dir sale 0", proc.returncode == 0, proc.stdout + proc.stderr)
        comprobar("escribió en el directorio pedido", (otra / "alumnos_purpura.csv").exists())

        proc = _correr(["--nomina", str(tmp_path / "no-existe.csv"), "--reparto", str(r)])
        comprobar("nómina inexistente sale 1", proc.returncode == 1, str(proc.returncode))


def test_determinismo_bytes() -> None:
    print("\n-- Determinismo byte a byte")
    with tempfile.TemporaryDirectory() as tmp:
        a = Path(tmp) / "a"
        b = Path(tmp) / "b"
        a.mkdir()
        b.mkdir()
        n, r = _escribir(Path(tmp))
        _correr(["--nomina", str(n), "--reparto", str(r), "--salida-dir", str(a)])
        _correr(["--nomina", str(n), "--reparto", str(r), "--salida-dir", str(b)])
        iguales = all(
            (a / f"alumnos_{rol}.csv").read_bytes() == (b / f"alumnos_{rol}.csv").read_bytes()
            for rol in ("rojo", "azul", "purpura", "legal")
        )
        comprobar("dos corridas dejan los mismos bytes", iguales)


def test_listas_grupo() -> None:
    print("\n-- Listas grupo_<N>.csv para el acta")
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        n, r = _escribir(tmp_path)
        listas = tmp_path / "listas"
        proc = _correr(
            ["--nomina", str(n), "--reparto", str(r), "--listas-dir", str(listas), "--json"]
        )
        comprobar("sale 0", proc.returncode == 0, proc.stdout + proc.stderr)
        datos = json.loads(proc.stdout)
        comprobar(
            "informa listas_grupo",
            set(datos.get("listas_grupo") or {}) == {"rojo", "azul", "purpura", "legal"},
        )
        comprobar(
            "rol→grupo posicional (rojo=1 … legal=4)",
            [datos["listas_grupo"][rol]["grupo"] for rol in ("rojo", "azul", "purpura", "legal")]
            == [1, 2, 3, 4],
        )
        for i in (1, 2, 3, 4):
            comprobar(f"escribió grupo_{i}.csv", (listas / f"grupo_{i}.csv").exists())

        texto = (listas / "grupo_1.csv").read_text(encoding="utf-8")
        lineas = texto.splitlines()
        comprobar("cabecera cedula,nombre,grupo", lineas[0] == "cedula,nombre,grupo", lineas[0])
        comprobar("grupo 1 tiene 2 filas", len(lineas) == 3, texto)
        # leer_lista (descargar_resultados.py) debe aceptarla sin problemas
        sys.path.insert(0, str(RAIZ / "execution"))
        import descargar_resultados as DR

        filas, problemas = DR.leer_lista(listas / "grupo_1.csv")
        comprobar("leer_lista la acepta", problemas == [], str(problemas))
        comprobar("leer_lista ve 2 alumnos", len(filas) == 2, str(filas))
        comprobar(
            "cédula normalizada con V-",
            {f["cedula"] for f in filas} == {"V-31764504", "V-32640887"},
            str(filas),
        )
        comprobar(
            "nombre de pila primero",
            all(f["nombre"].startswith(("JESUS", "LUIS")) for f in filas),
            str(filas),
        )
        comprobar("grupo entero = 1", all(f["grupo"] == 1 for f in filas), str(filas))

        # determinismo byte a byte
        otras = tmp_path / "listas2"
        _correr(["--nomina", str(n), "--reparto", str(r), "--listas-dir", str(otras)])
        iguales = all(
            (listas / f"grupo_{i}.csv").read_bytes() == (otras / f"grupo_{i}.csv").read_bytes()
            for i in (1, 2, 3, 4)
        )
        comprobar("dos corridas dejan los mismos bytes", iguales)

        # dry-run no escribe
        secas = tmp_path / "listas3"
        proc = _correr(
            ["--nomina", str(n), "--reparto", str(r), "--listas-dir", str(secas), "--dry-run"]
        )
        comprobar("dry-run sale 0", proc.returncode == 0, proc.stdout + proc.stderr)
        comprobar("dry-run no escribe", not secas.exists())

        # todo-o-nada: con problemas no se escriben listas tampoco
        malas = tmp_path / "listas4"
        proc = _correr(
            [
                "--nomina", str(n),
                "--reparto", str(tmp_path / "no-existe.csv"),
                "--listas-dir", str(malas),
            ]
        )
        comprobar("entrada rota sale != 0", proc.returncode != 0)
        comprobar("entrada rota no escribe listas", not malas.exists())


def main() -> int:
    print("test_dividir_nomina_por_rol")
    test_lectura_nomina()
    test_dividir_reparto_real()
    test_orden_de_la_nomina()
    test_problemas()
    test_rol_vacio()
    test_todo_o_nada()
    test_cli()
    test_determinismo_bytes()
    test_listas_grupo()
    print(f"\n{PRUEBAS - len(FALLOS)}/{PRUEBAS} aserciones OK")
    if FALLOS:
        print("FALLOS: " + ", ".join(FALLOS))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
