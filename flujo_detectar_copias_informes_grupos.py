#!/usr/bin/env python3
"""Capa 2: detectar huellas literales de los informes en las justificaciones S02.

No decide nada: convierte la directiva en corpus declarado, invoca la capa 3 y
verifica que los dos archivos privados existen y cuadran. Sin LLM: 0 créditos.
No toca actas, no publica y no modifica el repositorio de resultados.

Uso:
    python3 flujo_detectar_copias_informes_grupos.py --check
    python3 flujo_detectar_copias_informes_grupos.py --json
    python3 flujo_detectar_copias_informes_grupos.py --local .tmp/resultados

Códigos: 0 ok · 1 E/S · 3 directiva/ruta inválida · 4 red/corpus ·
5 entregas descartadas · 6 verificación del flujo fallida.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parent
EJECUCION = RAIZ / "execution"
PYTHON = sys.executable
SCRIPT = EJECUCION / "detectar_copias_informes_grupos.py"
SESION_LOG = EJECUCION / "sesion_log.py"
ALERTAR = EJECUCION / "alert_user.py"
DIRECTIVA = RAIZ / "directives/detectar_copias_informes_grupos.yaml"
CORPUS = RAIZ / ".tmp/detectar_copias_informes_grupos/corpus.json"

DIAGNOSTICO = {
    0: "detección completada",
    1: "error de E/S",
    3: "directiva o ruta de salida inválida",
    4: "red o corpus vacío",
    5: "hubo entregas descartadas (se informan)",
    6: "falló la verificación del flujo",
}

sys.path.insert(0, str(EJECUCION))
import run_state  # noqa: E402  (capa 3: vista por corrida)


def _trazar(run_id: str, tipo: str, datos: dict) -> None:
    try:
        subprocess.run(
            [PYTHON, str(SESION_LOG), "add", "--run", run_id, "--tipo", tipo,
             "--datos", json.dumps(datos, ensure_ascii=False)],
            cwd=RAIZ, capture_output=True, text=True, timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        pass


def _ejecutar(cmd: list[str]) -> dict:
    try:
        proc = subprocess.run(cmd, cwd=RAIZ, capture_output=True, text=True, timeout=900)
    except (OSError, subprocess.SubprocessError) as exc:
        return {"status": "error", "code": 1, "message": f"no se pudo ejecutar: {exc}"}
    try:
        datos = json.loads(proc.stdout)
    except json.JSONDecodeError:
        datos = {
            "status": "error", "code": proc.returncode or 1,
            "message": (proc.stdout or proc.stderr or "sin salida")[-800:],
        }
    datos.setdefault("code", proc.returncode)
    return datos


def leer_directiva(ruta: Path) -> dict:
    try:
        datos = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ValueError(f"no se pudo leer la directiva {ruta}: {exc}") from exc
    if not isinstance(datos, dict) or not isinstance(datos.get("corpus"), dict):
        raise ValueError("la directiva no declara `corpus`")
    return datos


def materializar_corpus(directiva: dict, destino: Path, fecha: str | None,
                        forzar: bool) -> dict:
    """El corpus es DATO declarado; escribirlo es función pura (sin red)."""
    bloque = dict(directiva["corpus"])
    if fecha:
        bloque["fecha_evidencia"] = fecha
    destino.parent.mkdir(parents=True, exist_ok=True)
    if destino.is_file() and not forzar:
        actual = json.loads(destino.read_text(encoding="utf-8"))
        # Sin --fecha el corpus declarado es caché; con --fecha manda el valor
        # pedido, pero solo se reescribe si de verdad cambia (idempotente).
        if not fecha or actual.get("fecha_evidencia") == fecha:
            return actual
    contenido = dict(bloque)
    contenido["semana"] = str(bloque.get("semana") or "SEMANA_02")
    contenido["repos"] = [
        {"grupo": int(r["grupo"]), "repo": str(r["repo"]), "sha": str(r["sha"])}
        for r in bloque["repos"]
    ]
    destino.write_text(
        json.dumps(contenido, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return contenido


def _verificar(resultado: dict) -> list[str]:
    problemas: list[str] = []
    ruta_md = Path(str(resultado.get("md") or ""))
    ruta_json = Path(str(resultado.get("json") or ""))
    if not ruta_md.is_file():
        return [f"la capa 3 no escribió el Markdown: {ruta_md}"]
    if not ruta_json.is_file():
        return [f"la capa 3 no escribió el JSON: {ruta_json}"]
    md = ruta_md.read_text(encoding="utf-8", errors="ignore")
    if "Huellas literales de informes" not in md or "uso docente, privado" not in md:
        problemas.append("el Markdown no lleva la cabecera privada esperada")
    if "NO decide autoría" not in md or "no prueba" not in md:
        problemas.append("el Markdown no declara el límite epistémico")
    filas = resultado.get("filas")
    if not isinstance(filas, int):
        return problemas + ["la capa 3 no reportó `filas`"]
    coincide = re.search(r"(?m)^> filas: (\d+)$", md)
    if coincide is None or int(coincide.group(1)) != filas:
        problemas.append(f"el Markdown no declara {filas} filas")
    try:
        payload = json.loads(ruta_json.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return problemas + [f"JSON ilegible: {exc}"]
    if len(payload.get("filas") or []) != filas:
        problemas.append("el JSON no coincide con el número de filas")
    if not (payload.get("meta") or {}).get("limite"):
        problemas.append("el JSON no declara el límite epistémico")
    for fila in payload.get("filas") or []:
        if fila.get("veredicto") != "":
            problemas.append("una fila lleva veredicto escrito por el flujo")
            break
    for patron in ("secretos.txt", ".pem", "PRIVATE KEY"):
        if patron in md:
            problemas.append(f"la salida menciona material excluido: {patron}")
            break
    return problemas


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directiva", default=str(DIRECTIVA))
    parser.add_argument("--semana", default="SEMANA_02")
    parser.add_argument("--fecha", default=None, help="Sobrescribe la fecha de evidencia.")
    parser.add_argument("--corpus", default=str(CORPUS), help="JSON declarado a escribir.")
    parser.add_argument("--forzar", action="store_true", help="Reescribe el corpus declarado.")
    parser.add_argument("--fuente", action="append", default=[], help="Markdown (repetible).")
    parser.add_argument("--repo", default=None)
    parser.add_argument("--rama", default="main")
    parser.add_argument("--local", default=None)
    parser.add_argument("--token-env", default=None)
    parser.add_argument("--mal-dirigidas", default=None)
    parser.add_argument("--n", type=int, default=15)
    parser.add_argument("--umbral-fuerte", type=int, default=30)
    parser.add_argument("--min-spans", type=int, default=2)
    parser.add_argument("--salida", default=None)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--no-alert", action="store_true")
    args = parser.parse_args()

    run_id = run_state.run_id_de_la_corrida("detectar-copias-informes-grupos")
    vista = run_state.ruta_vista(run_id)
    _trazar(run_id, "flujo/inicio", {"semana": args.semana, "check": args.check})

    try:
        directiva = leer_directiva(Path(args.directiva).resolve())
        corpus = materializar_corpus(
            directiva, Path(args.corpus).resolve(), args.fecha, args.forzar
        )
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f"FALLA (3): {exc}", file=sys.stderr)
        return 3

    cmd = [
        PYTHON, str(SCRIPT), "--semana", args.semana,
        "--corpus", str(Path(args.corpus).resolve()),
        "--n", str(args.n), "--umbral-fuerte", str(args.umbral_fuerte),
        "--min-spans", str(args.min_spans), "--json",
    ]
    for fuente in args.fuente:
        cmd += ["--fuente", fuente]
    for flag, valor in (
        ("--repo", args.repo), ("--rama", args.rama), ("--local", args.local),
        ("--token-env", args.token_env), ("--mal-dirigidas", args.mal_dirigidas),
        ("--salida", args.salida),
    ):
        if valor:
            cmd += [flag, valor]
    if args.check:
        cmd.append("--check")

    datos = _ejecutar(cmd)
    codigo = int(datos.get("code", 1))
    problemas: list[str] = []
    if args.check:
        if codigo != 0:
            problemas = []
    elif codigo in (0, 5):
        problemas = _verificar(datos)
        if problemas:
            codigo = 6

    if vista is not None:
        run_state.escribir_vista(vista, {
            "run_id": run_id,
            "current_step": 1,
            "status": "ok" if codigo == 0 else "error",
            "exit_code": codigo,
            "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        })
    _trazar(run_id, "flujo/fin", {"status": "ok" if codigo == 0 else "error",
                                  "exit_code": codigo})
    if vista is not None:
        run_state.retirar_vista(vista)

    if problemas:
        datos["problemas_verificacion"] = problemas
    datos["diagnostico"] = DIAGNOSTICO.get(codigo, "desconocido")
    datos["corpus_declarado"] = {
        "prefijo": corpus.get("prefijo"),
        "repos": [{"grupo": r["grupo"], "sha": str(r["sha"])[:12]}
                  for r in corpus.get("repos", [])],
    }
    if args.json:
        print(json.dumps(datos, ensure_ascii=False, indent=2))
    elif codigo in (0, 5):
        print(f"Detección completada: {datos.get('md')} ({datos.get('filas')} filas).")
        print(f"JSON: {datos.get('json')}")
    else:
        mensaje = datos.get("message") or "; ".join(problemas) or datos["diagnostico"]
        print(f"FALLA ({codigo}): {mensaje}", file=sys.stderr)

    if codigo == 0 and not args.check and not args.no_alert:
        try:
            subprocess.run([PYTHON, str(ALERTAR), "success"], cwd=RAIZ,
                           capture_output=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            pass
    return codigo


if __name__ == "__main__":
    raise SystemExit(main())
