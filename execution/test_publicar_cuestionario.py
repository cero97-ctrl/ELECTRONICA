#!/usr/bin/env python3
"""Pruebas de la barrera de publicación (solo la variante alumno).

Fija el contrato que impide que la clave llegue a un repo público: el payload
rechaza `_docente.html`, archivos con `const CLAVE`/`**Answer:**`/`Modo docente`
y HTML sin el módulo de datos; el índice no menciona al docente; y el mismo
payload produce los mismos bytes.

Ejecutar: python3 execution/test_publicar_cuestionario.py
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tempfile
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


def _cargar():
    spec = importlib.util.spec_from_file_location(
        "publicar_bajo_test", RAIZ / "execution/publicar_cuestionario.py"
    )
    mod = importlib.util.module_from_spec(spec)
    sys.modules["publicar_bajo_test"] = mod
    spec.loader.exec_module(mod)
    return mod


P = _cargar()


def _cargar_github():
    spec = importlib.util.spec_from_file_location(
        "publicar_github_bajo_test", RAIZ / "execution/publicar_github.py"
    )
    mod = importlib.util.module_from_spec(spec)
    sys.modules["publicar_github_bajo_test"] = mod
    spec.loader.exec_module(mod)
    return mod

ALUMNO = (
    "<!doctype html><html><head><title>Cuestionario de prueba</title></head><body>"
    '<section class="datos" id="datos-estudiante">'
    '<input type="text" id="estudiante-nombre" name="estudiante_nombre">'
    "</section></body></html>"
)
DOCENTE = (
    "<!doctype html><html><head><title>Cuestionario de prueba</title></head><body>"
    "<script>const CLAVE = {\"1\":\"B\"};</script></body></html>"
)


def _escribir(directorio: Path, nombre: str, texto: str) -> Path:
    ruta = directorio / nombre
    ruta.write_text(texto, encoding="utf-8")
    return ruta


def test_payload_valido():
    with tempfile.TemporaryDirectory() as tmp:
        ruta = _escribir(Path(tmp), "cuestionario_alumno.html", ALUMNO)
        problemas = P._validar_payload([ruta])
        comprobar("el alumno con datos pasa", not problemas, str(problemas))


def test_rechaza_docente_por_nombre():
    with tempfile.TemporaryDirectory() as tmp:
        ruta = _escribir(Path(tmp), "cuestionario_docente.html", ALUMNO)
        problemas = P._validar_payload([ruta])
        comprobar("rechaza *_docente.html", any("docente" in p for p in problemas), str(problemas))


def test_rechaza_clave_en_contenido():
    with tempfile.TemporaryDirectory() as tmp:
        ruta = _escribir(Path(tmp), "cuestionario_alumno.html", DOCENTE)
        problemas = P._validar_payload([ruta])
        comprobar("rechaza const CLAVE", any("const CLAVE" in p for p in problemas), str(problemas))


def test_rechaza_marcas_de_respuestas():
    with tempfile.TemporaryDirectory() as tmp:
        texto = ALUMNO.replace("</body>", "**Answer:** B.</body>")
        ruta = _escribir(Path(tmp), "cuestionario_alumno.html", texto)
        problemas = P._validar_payload([ruta])
        comprobar("rechaza **Answer:**", any("Answer" in p for p in problemas), str(problemas))
        texto = ALUMNO.replace("</body>", "Modo docente</body>")
        ruta = _escribir(Path(tmp), "cuestionario_alumno.html", texto)
        problemas = P._validar_payload([ruta])
        comprobar("rechaza Modo docente", any("Modo docente" in p for p in problemas), str(problemas))


def test_rechaza_sin_datos():
    with tempfile.TemporaryDirectory() as tmp:
        texto = "<!doctype html><html><body>sin datos</body></html>"
        ruta = _escribir(Path(tmp), "cuestionario_alumno.html", texto)
        problemas = P._validar_payload([ruta])
        comprobar("rechaza HTML sin módulo de datos", any("datos del estudiante" in p for p in problemas), str(problemas))


def test_rechaza_lista_vacia():
    comprobar("rechaza carpeta sin *_alumno.html", bool(P._validar_payload([])))


def test_indice_solo_alumno():
    with tempfile.TemporaryDirectory() as tmp:
        a = _escribir(Path(tmp), "uno_alumno.html", ALUMNO)
        b = _escribir(Path(tmp), "dos_alumno.html", ALUMNO.replace("prueba", "segundo"))
        indice = P._indice_html([a, b])
        comprobar("índice enlaza los dos", indice.count("Abrir cuestionario") == 2, indice[:200])
        comprobar("índice sin docente", "docente" not in indice.lower())
        comprobar("índice sin clave", "CLAVE" not in indice)
        comprobar("índice pide datos", "cédula" in indice)


def test_aviso_del_encabezado_en_el_indice():
    mensaje = "NO consulten sus repositorios GitHub"
    con_aviso = ALUMNO.replace(
        "<body>",
        f'<body><header class="banda"><p class="aviso-cabecera">{mensaje}</p></header>',
        1,
    )
    with tempfile.TemporaryDirectory() as tmp:
        a = _escribir(Path(tmp), "uno_alumno.html", con_aviso)
        b = _escribir(Path(tmp), "dos_alumno.html", con_aviso)
        indice = P._indice_html([a, b])
        comprobar(
            "el índice muestra el aviso",
            f'<p class="aviso-cabecera">{mensaje}</p>' in indice,
            indice[:300],
        )
        comprobar(
            "el aviso no se repite", indice.count('<p class="aviso-cabecera">') == 1
        )
        comprobar("avisos iguales pasan la barrera", not P._validar_payload([a, b]))
        c = _escribir(Path(tmp), "tres_alumno.html", ALUMNO)
        problemas = P._validar_payload([a, c])
        comprobar(
            "avisos distintos se rechazan",
            any("aviso" in p for p in problemas),
            str(problemas),
        )
        solo = _escribir(Path(tmp), "cuatro_alumno.html", ALUMNO)
        comprobar("sin aviso no bloquea", not P._validar_payload([solo]))


def test_payload_determinista():
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        a = _escribir(base, "uno_alumno.html", ALUMNO)
        primera = P._preparar([a], base / "stage1")
        segunda = P._preparar([a], base / "stage2")
        comprobar(
            "mismo payload, mismos sha256",
            [x["sha256"] for x in primera] == [x["sha256"] for x in segunda],
        )
        comprobar(
            "index.html idéntico",
            (base / "stage1/index.html").read_bytes()
            == (base / "stage2/index.html").read_bytes(),
        )
        comprobar("crea .nojekyll", (base / "stage1/.nojekyll").is_file())


def test_barrera_de_rutas():
    try:
        P._validar_web_dir(RAIZ / "docs")
        comprobar("rechaza publicar desde docs/", False)
    except PermissionError:
        comprobar("rechaza publicar desde docs/", True)
    try:
        P._validar_web_dir(RAIZ / "cursos")
        comprobar("rechaza una carpeta que no es web/", False)
    except PermissionError:
        comprobar("rechaza una carpeta que no es web/", True)


def test_barrera_de_rutas_por_semana():
    """Conviven `web/` (otros cursos) y `web/SEMANA_NN/` (Ciberseguridad)."""
    base = RAIZ / "cursos/CYBERSEGURIDAD/evaluaciones/web"
    casos = [
        (base, True),
        (base / "SEMANA_01", True),
        (base / "SEMANA_12", True),
        (base / "archivo_noviembre", True),
        (base / "fuentes", True),  # subcarpeta directa; la barrera real es el contenido
        (base / "SEMANA_01" / "fuentes", False),
        (base / "SEMANA_01" / "extra", False),
    ]
    for ruta, permitida in casos:
        try:
            P._validar_web_dir(ruta)
            resultado = True
        except PermissionError:
            resultado = False
        comprobar(f"ruta {ruta.relative_to(RAIZ)} {'aceptada' if permitida else 'rechazada'}", resultado == permitida)

    comprobar(
        "el default apunta a SEMANA_01",
        P.WEB_POR_DEFECTO.endswith("/evaluaciones/web/SEMANA_01"),
        P.WEB_POR_DEFECTO,
    )
    try:
        P._validar_web_dir(RAIZ / P.WEB_POR_DEFECTO)
        comprobar("el default pasa la barrera", True)
    except PermissionError as exc:
        comprobar("el default pasa la barrera", False, str(exc))

    with tempfile.TemporaryDirectory() as tmp:
        semana = Path(tmp) / "cursos/DEMO/evaluaciones/web/SEMANA_01"
        semana.mkdir(parents=True)
        _escribir(semana, "a_alumno.html", ALUMNO)
        _escribir(semana, "a_docente.html", DOCENTE)
        nombres = [p.name for p in P._recolectar(semana)]
        comprobar("en SEMANA_NN solo se recoge el alumno", nombres == ["a_alumno.html"], str(nombres))


def test_titulo():
    comprobar(
        "extrae el título del HTML",
        P._titulo_de(ALUMNO, "respaldo") == "Cuestionario de prueba",
    )
    comprobar("usa respaldo sin título", P._titulo_de("<html></html>", "respaldo") == "respaldo")


def test_visibilidad():
    """El interruptor de visibilidad: ocultar el cuestionario hasta el examen."""
    cmd = P._cmd_visibilidad("cero97-ctrl/cuestionarios", "private")
    comprobar("usa la API REST (no `gh repo edit`)", cmd[:4] == ["gh", "api", "-X", "PATCH"], str(cmd))
    comprobar("apunta al repo", "repos/cero97-ctrl/cuestionarios" in cmd, str(cmd))
    comprobar(
        "-F convierte a booleano: private=true",
        "private=true" in cmd and "-F" in cmd and "-f" not in cmd,
        str(cmd),
    )
    comprobar(
        "public invierte el flag",
        P._cmd_visibilidad("a/b", "public")[-1] == "private=false",
        str(P._cmd_visibilidad("a/b", "public")),
    )
    comprobar(
        "no depende de flags que faltan en gh 2.45",
        "--accept-visibility-change-consequences" not in cmd,
        str(cmd),
    )


def test_transicion_visibilidad():
    """El orden importa: público primero, Pages después (bug del `--push`)."""
    llamadas: list[tuple[str, str | None]] = []

    def cambiar(repo, visibilidad):
        llamadas.append(("cambiar", visibilidad))
        return None

    def habilitar(repo):
        llamadas.append(("habilitar", None))
        return None

    def actual(repo):
        llamadas.append(("actual", None))
        return "private"

    def actual_publico(repo):
        llamadas.append(("actual", None))
        return "public"

    error, privado = P._transicion_visibilidad(
        "o/r", "public", cambiar=cambiar, habilitar=habilitar, actual=actual
    )
    comprobar(
        "public sobre repo privado: cambia la visibilidad y LUEGO habilita Pages",
        llamadas == [("cambiar", "public"), ("habilitar", None)],
        str(llamadas),
    )
    comprobar("public deja de estar privado", privado is False)
    comprobar("public sin error", error is None)

    llamadas.clear()
    error, privado = P._transicion_visibilidad(
        "o/r", "private", cambiar=cambiar, habilitar=habilitar, actual=actual_publico
    )
    comprobar(
        "private no toca Pages",
        llamadas == [("cambiar", "private")],
        str(llamadas),
    )
    comprobar("private deja privado", privado is True)

    llamadas.clear()
    error, privado = P._transicion_visibilidad(
        "o/r", None, cambiar=cambiar, habilitar=habilitar, actual=actual
    )
    comprobar(
        "sin pedido y repo privado: no habilita Pages",
        llamadas == [("actual", None)],
        str(llamadas),
    )
    comprobar("sin pedido y repo privado: sigue privado", privado is True)

    llamadas.clear()
    error, privado = P._transicion_visibilidad(
        "o/r", None, cambiar=cambiar, habilitar=habilitar, actual=actual_publico
    )
    comprobar(
        "sin pedido y repo público: habilita Pages",
        llamadas == [("actual", None), ("habilitar", None)],
        str(llamadas),
    )
    comprobar("sin pedido y repo público: no está privado", privado is False)

    llamadas.clear()

    def cambiar_falla(repo, visibilidad):
        llamadas.append(("cambiar", visibilidad))
        return "gh api falló"

    error, privado = P._transicion_visibilidad(
        "o/r", "public", cambiar=cambiar_falla, habilitar=habilitar, actual=actual
    )
    comprobar(
        "si el cambio de visibilidad falla, no se habilita Pages",
        llamadas == [("cambiar", "public")],
        str(llamadas),
    )
    comprobar("propaga el error del cambio", error == "gh api falló")

    llamadas.clear()

    def habilitar_falla(repo):
        llamadas.append(("habilitar", None))
        return "Pages no disponible"

    error, privado = P._transicion_visibilidad(
        "o/r", "public", cambiar=cambiar, habilitar=habilitar_falla, actual=actual
    )
    comprobar("propaga el error de Pages", error == "Pages no disponible")
    comprobar("reporta que quedó público aunque Pages falle", privado is False)


def test_entorno_git_no_arrastra_token_viejo_de_env():
    modulog = _cargar_github()

    anteriores = {
        k: os.environ.get(k)
        for k in ("GITHUB_TOKEN", "GH_TOKEN", "GITHUB_TOKEN_RESULTADOS_TEST")
    }
    os.environ["GITHUB_TOKEN"] = "ghp_caducado"
    os.environ["GH_TOKEN"] = "ghp_caducado_tambien"
    os.environ["GITHUB_TOKEN_RESULTADOS_TEST"] = "conservar"
    try:
        entorno = modulog.entorno_git()
    finally:
        for clave, valor in anteriores.items():
            if valor is None:
                os.environ.pop(clave, None)
            else:
                os.environ[clave] = valor
    comprobar("GITHUB_TOKEN viejo no se propaga a gh", "GITHUB_TOKEN" not in entorno)
    comprobar("GH_TOKEN viejo no se propaga a gh", "GH_TOKEN" not in entorno)
    comprobar(
        "otros secretos de entorno se conservan",
        entorno.get("GITHUB_TOKEN_RESULTADOS_TEST") == "conservar",
    )
    comprobar("identidad y fecha fijas intactas", entorno["GIT_AUTHOR_DATE"] == modulog.FECHA_FIJA)


def test_reintento_pages_respuesta_vacia():
    """La respuesta JSON vacía de `gh` se reintenta; el comando no cambia."""
    G = _cargar_github()
    comprobar(
        "detecta el error de Go",
        G.es_respuesta_vacia_gh("gh: unexpected end of JSON input"),
    )
    comprobar(
        "no confunde otro error",
        not G.es_respuesta_vacia_gh("gh: HTTP 401 Bad credentials"),
    )

    llamadas: list[list[str]] = []

    def falla_dos_veces(cmd):
        llamadas.append(list(cmd))
        if len(llamadas) < 3:
            return subprocess.CompletedProcess(
                cmd, 1, "", "gh: unexpected end of JSON input"
            )
        return subprocess.CompletedProcess(cmd, 0, '{"status": "built"}', "")

    error = G.habilitar_pages("o/r", ejecutar_fn=falla_dos_veces)
    comprobar("reintenta hasta que Pages responde", error is None, str(error))
    comprobar("3 intentos, no 4", len(llamadas) == 3, str(len(llamadas)))
    comprobar("mismo comando en cada intento", all(c == llamadas[0] for c in llamadas))
    comprobar(
        "POST a repos/o/r/pages",
        "repos/o/r/pages" in llamadas[0] and "-X" in llamadas[0],
        str(llamadas[0]),
    )


def test_reintento_pages_no_tap_otros_errores():
    """Sólo se reintenta la respuesta vacía: 401 se propaga, 409 ya está."""
    G = _cargar_github()
    llamadas: list[list[str]] = []

    def siempre_401(cmd):
        llamadas.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 1, "", "gh: HTTP 401 Bad credentials")

    error = G.habilitar_pages("o/r", ejecutar_fn=siempre_401)
    comprobar("401: un solo intento", len(llamadas) == 1, str(len(llamadas)))
    comprobar("401: propaga el motivo", "401" in error, str(error))

    llamadas.clear()

    def ya_existe(cmd):
        llamadas.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 1, "", "gh: 409 Conflict (already)")

    comprobar(
        "409 ya habilitado no es error",
        G.habilitar_pages("o/r", ejecutar_fn=ya_existe) is None,
    )
    comprobar("409: un solo intento", len(llamadas) == 1, str(len(llamadas)))


def test_reintento_pages_agota_budget():
    """Si la API sigue respondiendo vacío, se agota el budget y se reporta."""
    G = _cargar_github()
    llamadas: list[list[str]] = []

    def siempre_vacio(cmd):
        llamadas.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 1, "", "unexpected end of JSON input")

    error = G.habilitar_pages("o/r", ejecutar_fn=siempre_vacio)
    comprobar("agota los 3 intentos", len(llamadas) == 3, str(len(llamadas)))
    comprobar("devuelve el último motivo", "JSON input" in error, str(error))
    try:
        G.habilitar_pages("o/r", ejecutar_fn=siempre_vacio, intentos=0)
        comprobar("intentos=0 se rechaza", False)
    except ValueError:
        comprobar("intentos=0 se rechaza", True)


def main() -> int:
    print("Pruebas de la barrera de publicación")
    print("=" * 60)
    for fn in sorted(
        (f for f in globals() if f.startswith("test_")),
        key=lambda n: list(globals()).index(n),
    ):
        print(f"\n[{fn}]")
        globals()[fn]()
    print("\n" + "=" * 60)
    print(f"{PRUEBAS - len(FALLOS)}/{PRUEBAS} aserciones OK")
    if FALLOS:
        print(f"\n{len(FALLOS)} FALLAS:")
        for fallo in FALLOS:
            print(f"  - {fallo}")
        return 1
    print("Sin fallos.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
