#!/usr/bin/env python3
r"""
latex_unicode.py — Capa 3: mapa ÚNICO de símbolos Unicode a LaTeX para pdflatex.

`pdflatex` con `inputenc utf8` compone latin-1 (acentos, eñe) pero NO griegas,
comparadores ni símbolos tipográficos: `≥`, `Ω`, `·` o `—` sin mapear abortan la
compilación con `Unicode character ... not set up for use with LaTeX` (trampa 21
de `.agent/latex.md`). Este módulo es la **única** definición de esa traducción,
para que dos generadores no diverjan en silencio (es exactamente el fallo que
costó una compilación de actas).

Orden de uso, y por qué importa: el mapa se aplica **DESPUÉS** del escape de
caracteres especiales (`&`, `%`, `_`, `#`, `{`, `}`, `$`, `\`, `~`, `^`). Los
reemplazos de aquí ya son LaTeX legítimo (`$\\geq$`) y no deben volver a
escaparse: si se aplicara antes, el `$` y el `\` recién insertados se
convertirían en `\$` y `\textbackslash{}`.

Lo consumen `generar_material_curso.py` (`_t`/`_tm`, y `_validar_matematica`
para sugerir la macro) y `descargar_resultados.py` (`_tex`, que imprime nombres
y justificaciones escritas por los alumnos).

Sin red, sin estado, determinista: mismo texto -> misma salida.
"""

from __future__ import annotations

#: Pares (carácter Unicode, reemplazo LaTeX). Se aplican en orden; no hay
#: solapamientos entre las claves.
UNICODE: list[tuple[str, str]] = [
    ("—", "---"),
    ("–", "--"),
    ("“", "``"),
    ("”", "''"),
    ("‘", "`"),
    ("’", "'"),
    ("•", r"\textbullet{}"),
    ("…", r"\ldots{}"),
    ("→", r"$\rightarrow$"),
    ("←", r"$\leftarrow$"),
    ("·", r"$\cdot$"),
    ("≥", r"$\geq$"),
    ("≤", r"$\leq$"),
    ("×", r"$\times$"),
    ("±", r"$\pm$"),
    ("°", r"$^{\circ}$"),
    ("Ω", r"$\Omega$"),
    ("μ", r"$\mu$"),
    ("µ", r"$\mu$"),
    ("τ", r"$\tau$"),
    ("θ", r"$\theta$"),
    ("φ", r"$\varphi$"),
    ("ω", r"$\omega$"),
    ("α", r"$\alpha$"),
    ("β", r"$\beta$"),
    ("π", r"$\pi$"),
    ("λ", r"$\lambda$"),
    ("Δ", r"$\Delta$"),
    ("≈", r"$\approx$"),
    ("≠", r"$\neq$"),
    ("∞", r"$\infty$"),
]
