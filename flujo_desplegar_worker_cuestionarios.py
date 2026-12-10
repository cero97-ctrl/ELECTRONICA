#!/usr/bin/env python3
"""Capa 2: despliega el Worker que recibe, califica y archiva las entregas.

Orquesta tres cosas que no decide por sí mismo:
  - la clave sale de `<fuente>_respuestas.md` con el parser de
    `execution/md_a_html.py` (una sola definición de «qué es una clave válida»);
  - el despliegue y los secretos los hace `wrangler` en
    `Proyectos/cuestionarios-worker`;
  - el archivado en el repo privado lo hace el Worker con `GITHUB_TOKEN`.

La clave NUNCA se pasa como argumento de shell: se escribe en `.tmp/` con
permisos 600 y se envía por stdin a `wrangler secret put`.

Uso:
    python3 flujo_desplegar_worker_cuestionarios.py --check
    python3 flujo_desplegar_worker_cuestionarios.py
    python3 flujo_desplegar_worker_cuestionarios.py --actualizar-fuente --json

Códigos de salida: 0 ok · 1 error de E/S · 3 fuente o clave inválida ·
4 wrangler no autenticado, falló el despliegue o falta un secreto ·
5 el Worker desplegado no responde en `/salud`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
EJECUCION = RAIZ / "execution"
PYTHON = sys.executable
SESION_LOG = EJECUCION / "sesion_log.py"
ALERTAR = EJECUCION / "alert_user.py"
WORKER_DIR = RAIZ / "Proyectos" / "cuestionarios-worker"
FUENTE = RAIZ / "cursos/CYBERSEGURIDAD/evaluaciones/web/SEMANA_01/fuentes/ROL_ROJO_Cuestionario.md"
WRANGLER_HERMANO = RAIZ / "Proyectos/cloudflare-agent/node_modules/.bin/wrangler"
URL_WORKER = re.compile(r"https://[a-z0-9-]+\.[a-z0-9-]+\.workers\.dev")
# Cloudflare responde 403 (error code 1010) al User-Agent por defecto de urllib,
# así que las peticiones del flujo fingen un navegador (mismo criterio que
# execution/scrape_single_site.py, ver .agent/python.md #18).
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

sys.path.insert(0, str(EJECUCION))
import descargar_resultados  # noqa: E402  (capa 3: lector único del JSONC del Worker)
import md_a_html  # noqa: E402  (capa 3: parser y validación de la fuente)
import run_state  # noqa: E402  (capa 3: vista por corrida)
import telegram_publicar  # noqa: E402  (capa 3: vocabulario de repos en caliente; la directiva es la fuente)
import token_resultados  # noqa: E402  (capa 3: nombre del token, compartido con el acta)
import ventana_visibilidad  # noqa: E402  (capa 3: ocultación automática del repo)


def _trazar(run_id: str, tipo: str, datos: dict) -> bool:
    try:
        proc = subprocess.run(
            [PYTHON, str(SESION_LOG), "add", "--run", run_id, "--tipo", tipo,
             "--datos", json.dumps(datos, ensure_ascii=False)],
            cwd=RAIZ, capture_output=True, text=True, timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0


def _wrangler(explicito: str | None) -> str:
    if explicito:
        return explicito
    if WRANGLER_HERMANO.exists():
        return str(WRANGLER_HERMANO)
    encontrado = shutil.which("wrangler")
    if encontrado:
        return encontrado
    raise FileNotFoundError(
        "no se encontró wrangler: pasar --wrangler o instalarlo en el proyecto"
    )


def _leer_clave(
    fuente: Path, respuestas: Path
) -> tuple[dict[str, str], int, list[int]]:
    datos = md_a_html.cargar_clave(fuente, respuestas)
    clave = datos["clave"]
    ordenada = {str(n): clave[n] for n in sorted(clave)}
    return ordenada, datos["n_preguntas"], list(datos["justificacion_items"])


def _escribir_clave(clave: dict[str, str], cuestionario: str) -> Path:
    destino = RAIZ / ".tmp" / f"clave_{cuestionario}.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    texto = json.dumps(clave, ensure_ascii=False, indent=2) + "\n"
    destino.write_text(texto, encoding="utf-8")
    os.chmod(destino, 0o600)
    return destino


def _entorno() -> dict[str, str]:
    """Entorno para wrangler: hereda el del shell y completa desde `.env`."""
    entorno = dict(os.environ)
    ruta = RAIZ / ".env"
    if not ruta.exists():
        return entorno
    for linea in ruta.read_text(encoding="utf-8", errors="ignore").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        nombre, _, valor = linea.partition("=")
        nombre = nombre.strip()
        valor = valor.strip().strip('"').strip("'")
        if nombre and nombre not in entorno:
            entorno[nombre] = valor
    return entorno


def _token_resultados(env: str | None = None, repo: str | None = None) -> str | None:
    """Token del repo de resultados; `GITHUB_TOKEN_RESULTADOS_<ENTORNO>` manda.

    Cada curso archiva en su propio repo y su PAT puede estar scoped a él, así que
    un token por entorno evita que redesplegar un curso pise el del otro. El
    nombre genérico sigue siendo el fallback (los roles de ciberseguridad no
    declaran uno propio). La derivación del nombre vive en
    `execution/token_resultados.py`, compartida con el lector del acta.

    `repo` es el `REPO_RESULTADOS` que declara el entorno de wrangler. Se mira
    en medio de la cadena porque un entorno nuevo sobre un repo viejo
    (`lab2_s2` → `...-resultados-lab2`) no tiene variable propia y, sin este
    paso, el despliegue caería al token genérico: verde al desplegar, 401 en la
    primera entrega.
    """
    valores = _entorno()
    candidatos = []
    if env:
        candidatos.append(token_resultados.variable(env))
    if repo:
        candidatos.append(token_resultados.variable_para_repo(repo))
    candidatos.append(token_resultados.variable(None))
    for nombre in dict.fromkeys(candidatos):
        valor = valores.get(nombre, "").strip()
        if valor:
            return valor
    return None


def _leer_nomina(ruta: Path) -> tuple[str, int]:
    """Devuelve `("V-12345678 V-...", n)` desde la primera columna de la nómina.

    Acepta TSV (lo que exporta el sistema de la universidad), CSV, una cédula
    por línea y también el export real de este curso
    (`24535276 GARCIA GARCIA, LUIS RAFAEL`), donde la cédula va seguida de un
    espacio y no de una coma: en ese caso se toma el primer campo separado por
    espacio en blanco. Sin ese caso, la nómina del laboratorio no se puede leer y
    el despliegue se detiene sin haber tocado Cloudflare.

    Se normaliza igual que `normalizarCedula` del Worker para que el conjunto
    comparado sea el mismo: prefijo por defecto `V`, sin puntos ni espacios. Las
    líneas sin cédula legible se ignoran (encabezados).
    """
    texto = ruta.read_text(encoding="utf-8")
    cedulas: list[str] = []
    patron = re.compile(r"([VEJ])?-?(\d{5,9})")
    for linea in texto.splitlines():
        if not linea.strip():
            continue
        campo = re.split(r"[\t,;]", linea)[0].strip()
        limpio = re.sub(r"[.\s]", "", campo).upper()
        match = patron.fullmatch(limpio)
        if not match:
            # Export con la cédula separada por espacio del nombre.
            primero = linea.split()[0]
            match = patron.fullmatch(re.sub(r"\.", "", primero).upper())
        if not match:
            continue
        cedulas.append((match.group(1) or "V") + "-" + match.group(2))
    unicas = list(dict.fromkeys(cedulas))
    if not unicas:
        raise ValueError(
            "la nómina no tiene cédulas legibles en la primera columna "
            f"({ruta})"
        )
    return " ".join(unicas), len(unicas)


def _ejecutar(
    cmd: list[str],
    cwd: Path,
    entrada: str | None = None,
    timeout: int = 300,
):
    return subprocess.run(
        cmd, cwd=cwd, input=entrada, capture_output=True, text=True,
        timeout=timeout, env=_entorno(),
    )


def _desplegar(wrangler: str, cwd: Path, entorno: str | None = None) -> tuple[str | None, str]:
    cmd = [wrangler, "deploy"] + (["--env", entorno] if entorno else [])
    proc = _ejecutar(cmd, cwd, timeout=600)
    salida = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode != 0:
        return None, salida
    urls = URL_WORKER.findall(salida)
    return (urls[-1] if urls else None), salida


def _secretos(wrangler: str, cwd: Path, entorno: str | None = None) -> dict[str, bool]:
    cmd = [wrangler, "secret", "list", "--format", "json"]
    if entorno:
        cmd += ["--env", entorno]
    proc = _ejecutar(cmd, cwd)
    nombres: set[str] = set()
    if proc.returncode == 0:
        try:
            for item in json.loads(proc.stdout or "[]"):
                if isinstance(item, dict) and item.get("name"):
                    nombres.add(str(item["name"]))
        except json.JSONDecodeError:
            pass
    if not nombres:
        nombres = set(re.findall(r'"name"\s*:\s*"([A-Z_]+)"', proc.stdout or ""))
    nombres_requeridos = [
        "CLAVE_JSON",
        "GITHUB_TOKEN",
        "CEDULAS",
        "ITEMS_JUSTIFICACION",
        "VENTANA_INICIO",
        "VENTANA_FIN",
        "MIN_JUSTIFICACION",
    ]
    return {nombre: nombre in nombres for nombre in nombres_requeridos}


def _config_entorno(worker_dir: Path, entorno: str | None) -> tuple[str, dict]:
    """Nombre y `vars` efectivos que wrangler usará para ese entorno.

    En wrangler los `vars` de `env.<x>` NO se heredan del nivel superior, y un
    `CUESTIONARIO_ID` desalineado con la fuente es la peor avería posible:
    `wrangler secret put` escribiría la clave de este cuestionario en el Worker
    de otro y el suyo quedaría rechazando entregas. Por eso se lee el archivo y
    se compara antes de tocar la cuenta.
    """
    ruta = worker_dir / "wrangler.jsonc"
    try:
        crudo = ruta.read_text(encoding="utf-8")
    except OSError as exc:
        raise ValueError(f"no se pudo leer {ruta}: {exc}") from exc
    try:
        # Una sola implementación del JSONC del repo: la del acta, que respeta
        # `//` dentro de cadenas (las URLs de ORIGENES).
        config = json.loads(descargar_resultados._quitar_comentarios(crudo))
    except (json.JSONDecodeError, ValueError) as exc:
        raise ValueError(f"wrangler.jsonc inválido: {exc}") from exc
    if not isinstance(config, dict):
        raise ValueError("wrangler.jsonc no es un objeto")

    if entorno is None:
        nombre = str(config.get("name") or "")
        return nombre, dict(config.get("vars") or {})

    entornos = config.get("env") or {}
    if entorno not in entornos:
        raise ValueError(
            f"wrangler.jsonc no declara env.{entorno}: añadir el entorno (name + "
            "vars con su CUESTIONARIO_ID) antes de desplegar"
        )
    bloque = entornos[entorno] or {}
    nombre = str(bloque.get("name") or f"{config.get('name')}-{entorno}")
    return nombre, dict(bloque.get("vars") or {})


def _salud(url: str) -> tuple[bool, str]:
    peticion = urllib.request.Request(
        url.rstrip("/") + "/salud",
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
            "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
        },
    )
    try:
        with urllib.request.urlopen(peticion, timeout=15) as res:
            datos = json.loads(res.read().decode("utf-8"))
            return res.status == 200 and datos.get("ok") is True, ""
    except urllib.error.HTTPError as exc:
        return False, f"HTTP {exc.code}: {exc.reason}"
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return False, str(exc)


def _fijar_entrega_url(fuente: Path, url: str) -> str:
    texto = fuente.read_text(encoding="utf-8")
    if not texto.startswith("---"):
        raise ValueError("la fuente no tiene front matter")
    fin = texto.find("\n---", 3)
    if fin == -1:
        raise ValueError("el front matter no cierra con ---")
    cabecera, resto = texto[:fin], texto[fin:]
    if re.search(r"(?m)^entrega_url:", cabecera):
        cabecera = re.sub(r"(?m)^entrega_url:.*$", f"entrega_url: {url}", cabecera)
    else:
        cabecera = cabecera.rstrip("\n") + f"\nentrega_url: {url}"
    fuente.write_text(cabecera + resto, encoding="utf-8")
    return f"{cabecera.count(chr(10))} líneas de cabecera"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Despliega el Worker de entregas y fija su URL en la fuente."
    )
    parser.add_argument("--fuente", default=str(FUENTE), help="Cuestionario .md.")
    parser.add_argument("--respuestas", default=None, help="Archivo de respuestas.")
    parser.add_argument("--worker-dir", default=str(WORKER_DIR), help="Proyecto del Worker.")
    parser.add_argument("--wrangler", default=None, help="Binario de wrangler.")
    parser.add_argument(
        "--env",
        default=None,
        help="Entorno de wrangler (`env.<nombre>`); sin él, el Worker base (ROL ROJO).",
    )
    parser.add_argument("--check", action="store_true", help="Valida sin desplegar (sin cuenta).")
    parser.add_argument("--actualizar-fuente", action="store_true", help="Escribe entrega_url en el .md.")
    parser.add_argument(
        "--nomina",
        default=None,
        help="Nómina (TSV/CSV) con la cédula en la primera columna; se sube como secreto CEDULAS.",
    )
    parser.add_argument(
        "--inicio",
        default=None,
        help="Inicio de la ventana del examen en ISO 8601 UTC (ej. 2026-11-16T14:40:00Z).",
    )
    parser.add_argument(
        "--fin",
        default=None,
        help="Fin de la ventana del examen en ISO 8601 UTC (ej. 2026-11-16T15:30:00Z).",
    )
    parser.add_argument(
        "--min-justificacion",
        type=int,
        default=40,
        help="Mínimo de caracteres por justificación (por defecto 40).",
    )
    parser.add_argument(
        "--auto-ocultar",
        default="electronica",
        help=(
            "Clave del repo del interruptor (REPOS) que se oculta solo 10 min "
            "antes de --inicio (por defecto electronica)."
        ),
    )
    parser.add_argument(
        "--sin-auto-ocultar",
        action="store_true",
        help="No programar el cierre automático del repo (solo despliega el Worker).",
    )
    parser.add_argument("--json", action="store_true", help="Salida JSON.")
    parser.add_argument("--no-alert", action="store_true", help="Sin alerta audible.")
    args = parser.parse_args()

    worker_dir = Path(args.worker_dir).resolve()
    fuente = Path(args.fuente).resolve()
    respuestas = (
        Path(args.respuestas).resolve()
        if args.respuestas
        else fuente.with_name(fuente.stem + "_respuestas.md")
    )
    cuestionario = md_a_html._slug(fuente.stem)

    run_id = run_state.run_id_de_la_corrida("desplegar-worker-cuestionarios")
    ruta_estado = run_state.ruta_vista(run_id)
    _trazar(run_id, "flujo/inicio", {"cuestionario": cuestionario, "check": args.check})

    def terminar(resultado: dict, codigo: int, estado: str) -> int:
        if ruta_estado is not None:
            run_state.escribir_vista(
                ruta_estado,
                {
                    "run_id": run_id,
                    "current_step": 1,
                    "status": estado,
                    "exit_code": codigo,
                    "cuestionario": cuestionario,
                    "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                },
            )
        _trazar(run_id, "flujo/fin", {"status": estado, "exit_code": codigo})
        if ruta_estado is not None:
            run_state.retirar_vista(ruta_estado)
        if args.json:
            print(json.dumps(resultado, ensure_ascii=False, indent=2))
        else:
            if codigo == 0:
                print(f"Worker de {cuestionario}: {resultado.get('url', '(sin desplegar)')}")
                if resultado.get("secretos"):
                    for nombre, presente in resultado["secretos"].items():
                        print(f"  {'ok  ' if presente else 'FALTA'} {nombre}")
                auto = resultado.get("auto_ocultar") or {}
                programada = auto.get("programada")
                if programada:
                    estado = (
                        "programada" if auto.get("guardada")
                        else "validada, no persistida"
                    )
                    print(
                        f"  ocultación automática {estado}: "
                        f"{ventana_visibilidad.instante(programada['ocultar_en'])}"
                        f" · ventana hasta {ventana_visibilidad.instante(programada['fin'])}"
                    )
                    if auto.get("aviso"):
                        print(f"  AVISO: {auto['aviso']}")
                if auto.get("motivo"):
                    print(f"  ocultación automática: {auto['motivo']}")
            else:
                print(f"FALLA: {resultado.get('message', 'error')}", file=sys.stderr)
        return codigo

    try:
        nombre_worker, vars_worker = _config_entorno(worker_dir, args.env)
    except ValueError as exc:
        return terminar(
            {"status": "error", "code": 3, "message": str(exc), "env": args.env},
            3,
            "error",
        )
    declarado = str(vars_worker.get("CUESTIONARIO_ID") or "")
    if declarado != cuestionario:
        return terminar(
            {
                "status": "error",
                "code": 3,
                "message": (
                    f"wrangler.jsonc declara CUESTIONARIO_ID={declarado!r} pero la "
                    f"fuente es {cuestionario!r}: desplegar así escribiría la clave de "
                    "este cuestionario en el Worker de otro y dejaría ambos sin "
                    "servicio. Corregir el entorno (o usar --env) antes de repetir."
                ),
                "env": args.env,
                "worker": nombre_worker,
            },
            3,
            "error",
        )
    try:
        clave, preguntas, justificar = _leer_clave(fuente, respuestas)
    except (OSError, ValueError) as exc:
        return terminar({"status": "error", "code": 3, "message": str(exc)}, 3, "error")

    nomina = None
    if args.nomina:
        try:
            nomina, n_nomina = _leer_nomina(Path(args.nomina).resolve())
        except (OSError, ValueError) as exc:
            return terminar({"status": "error", "code": 3, "message": str(exc)}, 3, "error")

    resumen = {
        "cuestionario": cuestionario,
        "env": args.env,
        "worker": nombre_worker,
        "preguntas": preguntas,
        "justificacion_items": justificar,
        "nomina": n_nomina if nomina else 0,
        "ventana": {"inicio": args.inicio, "fin": args.fin},
        "clave_sha256": hashlib.sha256(
            json.dumps(clave, sort_keys=True).encode("utf-8")
        ).hexdigest(),
    }

    # ── Ventana del examen → ocultación automática del repo ────────────────
    # Se valida ANTES de tocar Cloudflare. Un `--inicio` mal escrito se sube
    # como secreto, el Worker rechaza TODA entrega con «VENTANA_INICIO inválida»
    # y el fallo aparece en plena prueba en vez de al desplegar. La hora de
    # cierre automático sale de aquí: es la misma que ya usa el Worker, así que
    # no hay un segundo calendario que se pueda desincronizar.
    auto = {"clave": args.auto_ocultar, "programada": None, "motivo": "", "guardada": False}
    ini = fm = None
    if args.inicio:
        ini, motivo = ventana_visibilidad.instante_de(args.inicio)
        if ini is None:
            return terminar(
                {"status": "error", "code": 3, "message": f"--inicio: {motivo}", **resumen},
                3,
                "error",
            )
    if args.fin:
        fm, motivo = ventana_visibilidad.instante_de(args.fin)
        if fm is None:
            return terminar(
                {"status": "error", "code": 3, "message": f"--fin: {motivo}", **resumen},
                3,
                "error",
            )
    if ini is not None and fm is not None and fm <= ini:
        return terminar(
            {
                "status": "error",
                "code": 3,
                "message": (
                    "--fin no es posterior a --inicio: el Worker dejaría la entrega "
                    "cerrada todo el tiempo y ningún alumno podría entregar"
                ),
                **resumen,
            },
            3,
            "error",
        )
    # Desde v3.5.0 de la directiva de Telegram el vocabulario no vive en el
    # código: se lee en caliente (caché por mtime) para que un repo añadido a
    # `directives/visibilidad_repo_telegram.yaml` sea utilizable aquí sin
    # reiniciar nada. El registro `REPOS` que este módulo consumía ya no
    # existe (ver test_auto_ocultar_usa_vocabulario_caliente).
    repos_interruptor = telegram_publicar.cargar_vocabulario()["repos"]
    registro = repos_interruptor.get(args.auto_ocultar)
    if args.sin_auto_ocultar:
        auto["motivo"] = "desactivada con --sin-auto-ocultar"
    elif registro is None:
        return terminar(
            {
                "status": "error",
                "code": 3,
                "message": (
                    f"--auto-ocultar {args.auto_ocultar!r} no está en el vocabulario "
                    f"de repositorios ({', '.join(repos_interruptor)}): el repo del "
                    "interruptor se declara en directives/visibilidad_repo_telegram.yaml"
                ),
                **resumen,
            },
            3,
            "error",
        )
    elif ini is None or fm is None:
        auto["motivo"] = "faltan --inicio y --fin: sin ventana no hay hora de cierre"
    else:
        programada, motivo = ventana_visibilidad.programar(
            args.auto_ocultar,
            registro["repo"],
            registro["etiqueta"],
            args.inicio,
            args.fin,
            ahora=time.time(),
            env=args.env or "base",
        )
        auto["programada"] = programada
        auto["motivo"] = motivo
    resumen["auto_ocultar"] = auto

    try:
        wrangler = _wrangler(args.wrangler)
    except FileNotFoundError as exc:
        return terminar({"status": "error", "code": 4, "message": str(exc), **resumen}, 4, "error")

    if args.check:
        proc = _ejecutar(
            [wrangler, "deploy", "--dry-run"] + (["--env", args.env] if args.env else []),
            worker_dir,
            timeout=300,
        )
        if proc.returncode != 0:
            mensaje = ((proc.stdout or "") + (proc.stderr or ""))[-800:]
            return terminar({"status": "error", "code": 4, "message": mensaje, **resumen}, 4, "error")
        auto["motivo"] = auto["motivo"] or "dry-run: no se programó nada"
        return terminar(
            {"status": "ok", "code": 0, "deploy": "dry-run", **resumen}, 0, "ok"
        )

    quien = _ejecutar([wrangler, "whoami"], worker_dir, timeout=120)
    if quien.returncode != 0:
        return terminar(
            {
                "status": "error",
                "code": 4,
                "message": (
                    "wrangler no está autenticado: ejecutar `wrangler login` (OAuth, "
                    "un clic en el navegador) o definir CLOUDFLARE_API_TOKEN y "
                    "CLOUDFLARE_ACCOUNT_ID en .env"
                ),
                **resumen,
            },
            4,
            "error",
        )

    ruta_clave = _escribir_clave(clave, cuestionario)
    url, salida = _desplegar(wrangler, worker_dir, args.env)
    if url is None:
        return terminar(
            {
                "status": "error",
                "code": 4,
                "message": ("no se pudo desplegar o no se leyó la URL:\n" + salida[-800:]),
                **resumen,
            },
            4,
            "error",
        )

    if args.env:
        esperado = f"https://{nombre_worker}."
        if not url.startswith(esperado):
            return terminar(
                {
                    "status": "error",
                    "code": 4,
                    "message": (
                        f"el despliegue devolvió {url}, que no pertenece a env."
                        f"{args.env} ({esperado}…): no se escribe entrega_url para no "
                        "apuntar el cuestionario al Worker equivocado"
                    ),
                    **resumen,
                },
                4,
                "error",
            )

    secreto = _ejecutar(
        [wrangler, "secret", "put", "CLAVE_JSON"] + (["--env", args.env] if args.env else []),
        worker_dir,
        entrada=ruta_clave.read_text(encoding="utf-8"),
        timeout=180,
    )
    if secreto.returncode != 0:
        return terminar(
            {
                "status": "error",
                "code": 4,
                "message": ("no se pudo fijar CLAVE_JSON:\n" + (secreto.stderr or "")[-500:]),
                "url": url,
                **resumen,
            },
            4,
            "error",
        )

    extras = [
        (
            "ITEMS_JUSTIFICACION",
            ",".join(str(n) for n in justificar) if justificar else None,
        ),
        ("CEDULAS", nomina),
        ("VENTANA_INICIO", args.inicio),
        ("VENTANA_FIN", args.fin),
        ("MIN_JUSTIFICACION", str(args.min_justificacion) if args.min_justificacion else None),
    ]
    for nombre, valor in extras:
        if not valor:
            continue
        alta = _ejecutar(
            [wrangler, "secret", "put", nombre]
            + (["--env", args.env] if args.env else []),
            worker_dir,
            entrada=valor,
            timeout=180,
        )
        if alta.returncode != 0:
            return terminar(
                {
                    "status": "error",
                    "code": 4,
                    "message": (
                        f"no se pudo fijar {nombre}:\n" + (alta.stderr or "")[-500:]
                    ),
                    "url": url,
                    **resumen,
                },
                4,
                "error",
            )

    presentes = _secretos(wrangler, worker_dir, args.env)
    if not presentes["GITHUB_TOKEN"]:
        token = _token_resultados(args.env, vars_worker.get("REPO_RESULTADOS"))
        if token:
            alta = _ejecutar(
                [wrangler, "secret", "put", "GITHUB_TOKEN"]
                + (["--env", args.env] if args.env else []),
                worker_dir,
                entrada=token,
                timeout=180,
            )
            if alta.returncode == 0:
                extras = [
        (
            "ITEMS_JUSTIFICACION",
            ",".join(str(n) for n in justificar) if justificar else None,
        ),
        ("CEDULAS", nomina),
        ("VENTANA_INICIO", args.inicio),
        ("VENTANA_FIN", args.fin),
        ("MIN_JUSTIFICACION", str(args.min_justificacion) if args.min_justificacion else None),
    ]
    for nombre, valor in extras:
        if not valor:
            continue
        alta = _ejecutar(
            [wrangler, "secret", "put", nombre]
            + (["--env", args.env] if args.env else []),
            worker_dir,
            entrada=valor,
            timeout=180,
        )
        if alta.returncode != 0:
            return terminar(
                {
                    "status": "error",
                    "code": 4,
                    "message": (
                        f"no se pudo fijar {nombre}:\n" + (alta.stderr or "")[-500:]
                    ),
                    "url": url,
                    **resumen,
                },
                4,
                "error",
            )

    presentes = _secretos(wrangler, worker_dir, args.env)
    if not presentes["GITHUB_TOKEN"]:
        return terminar(
            {
                "status": "error",
                "code": 4,
                "message": (
                    "falta el secreto GITHUB_TOKEN: añadir "
                    "GITHUB_TOKEN_RESULTADOS (o GITHUB_TOKEN_RESULTADOS_<ENTORNO> "
                    "para un token propio del curso) =<PAT fine-grained con "
                    "Contents: Read and write sobre el repo de resultados> a .env "
                    "y repetir, o ejecutar "
                    f"`wrangler secret put GITHUB_TOKEN` en {worker_dir}"
                ),
                "url": url,
                "secretos": presentes,
                **resumen,
            },
            4,
            "error",
        )

    bien, detalle = _salud(url)
    if not bien:
        return terminar(
            {
                "status": "error",
                "code": 5,
                "message": f"el Worker no responde en /salud: {detalle}",
                "url": url,
                "secretos": presentes,
                **resumen,
            },
            5,
            "error",
        )

    siguiente = []
    if args.actualizar_fuente:
        try:
            _fijar_entrega_url(fuente, url)
        except (OSError, ValueError) as exc:
            return terminar(
                {"status": "error", "code": 1, "message": str(exc), "url": url, **resumen},
                1,
                "error",
            )
        siguiente = [
            f"python3 flujo_evaluacion_web.py --fuente {fuente}",
            "python3 flujo_publicar_cuestionario.py --push",
        ]

    # El despliegue ya está sano: se arma el cierre automático. Se persiste aquí
    # y no antes para que un despliegue fallido no deje el repo programado para
    # ocultarse en una prueba que nunca llegó a montarse.
    if auto.get("programada"):
        guardada, motivo = ventana_visibilidad.programar_en_disco(
            args.auto_ocultar,
            registro["repo"],
            registro["etiqueta"],
            args.inicio,
            args.fin,
            ahora=time.time(),
            env=args.env or "base",
        )
        auto["guardada"] = guardada is not None
        if guardada is None:
            auto["motivo"] = motivo
        else:
            # `guardada` es la envolvente real (fusionada si hay grupos de la
            # misma sesión). Sustituir una clausura aún vigente de otra jornada
            # es un fail-open raro: se avisa en vez de perderla en silencio.
            auto["programada"] = guardada
            if guardada.get("sustituyo_pendiente"):
                auto["aviso"] = (
                    "había otra ocultación programada de una jornada distinta y se "
                    "sustituyó por esta; si esa otra prueba sigue en pie, el repo NO "
                    "se ocultará para ella"
                )

    resultado = {
        "status": "ok",
        "code": 0,
        "url": url,
        "secretos": presentes,
        "salud": True,
        "siguiente": siguiente,
        **resumen,
    }
    if not args.no_alert:
        try:
            subprocess.run(
                [PYTHON, str(ALERTAR), "success", "--message",
                 "Worker de cuestionarios desplegado"],
                cwd=RAIZ, capture_output=True, text=True, timeout=30,
            )
        except (OSError, subprocess.SubprocessError):
            pass
    return terminar(resultado, 0, "ok")


if __name__ == "__main__":
    sys.exit(main())
