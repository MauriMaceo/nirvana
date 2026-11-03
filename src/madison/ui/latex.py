"""Conversor de LaTeX crudo a Unicode legible, con soporte de matrices."""

from __future__ import annotations

import re

_REEMPLAZOS = {
    r"\alpha": "α", r"\beta": "β", r"\gamma": "γ", r"\delta": "δ",
    r"\epsilon": "ε", r"\varepsilon": "ε", r"\zeta": "ζ", r"\eta": "η",
    r"\theta": "θ", r"\iota": "ι", r"\kappa": "κ", r"\lambda": "λ",
    r"\mu": "μ", r"\nu": "ν", r"\xi": "ξ", r"\pi": "π", r"\rho": "ρ",
    r"\sigma": "σ", r"\tau": "τ", r"\upsilon": "υ", r"\phi": "φ",
    r"\varphi": "φ", r"\chi": "χ", r"\psi": "ψ", r"\omega": "ω",
    r"\Gamma": "Γ", r"\Delta": "Δ", r"\Theta": "Θ", r"\Lambda": "Λ",
    r"\Xi": "Ξ", r"\Pi": "Π", r"\Sigma": "Σ", r"\Phi": "Φ",
    r"\Psi": "Ψ", r"\Omega": "Ω",
    r"\hbar": "ħ",
    r"\int": "∫", r"\iint": "∬", r"\iiint": "∭", r"\oint": "∮",
    r"\sum": "∑", r"\prod": "∏", r"\partial": "∂", r"\nabla": "∇",
    r"\infty": "∞", r"\pm": "±", r"\mp": "∓",
    r"\times": "×", r"\div": "÷", r"\cdot": "·", r"\ast": "*",
    r"\leq": "≤", r"\le": "≤", r"\geq": "≥", r"\ge": "≥",
    r"\neq": "≠", r"\ne": "≠", r"\approx": "≈", r"\equiv": "≡",
    r"\to": "→", r"\rightarrow": "→", r"\leftarrow": "←",
    r"\Rightarrow": "⇒", r"\Leftarrow": "⇐",
    r"\in": "∈", r"\notin": "∉", r"\subset": "⊂", r"\supset": "⊃",
    r"\cup": "∪", r"\cap": "∩",
    r"\forall": "∀", r"\exists": "∃",
    r"\angle": "∠", r"\perp": "⊥", r"\parallel": "∥",
    r"\degree": "°", r"\circ": "°",
    r"\,": " ", r"\;": " ", r"\:": " ", r"\!": "",
    r"\quad": "  ", r"\qquad": "    ",
    r"\left": "", r"\right": "",
    r"\big": "", r"\Big": "", r"\bigg": "", r"\Bigg": "",
}

_SUB = str.maketrans(
    "0123456789+-=()aeioxn",
    "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑᵢₒₓₙ",
)
_SUP = str.maketrans(
    "0123456789+-=()aeioxn",
    "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ᵃᵉⁱᵒˣⁿ",
)

# Brackets Unicode por tipo de matriz
_BRACKETS = {
    "p": ("⎛", "⎞", "⎝", "⎠"),   # pmatrix: paréntesis
    "b": ("⎡", "⎤", "⎣", "⎦"),   # bmatrix: corchetes
    "v": ("│", "│", "│", "│"),   # vmatrix: barras (determinante)
    "B": ("⎧", "⎫", "⎩", "⎭"),   # Bmatrix: llaves
    "V": ("‖", "‖", "‖", "‖"),   # Vmatrix: doble barra (norma)
}


def _convertir_simbolos(latex: str) -> str:
    """Convierte símbolos LaTeX simples (sin matrices)."""
    texto = latex.strip()

    texto = re.sub(
        r"\\frac\{([^{}]*)\}\{([^{}]*)\}",
        r"(\1)/(\2)", texto,
    )
    texto = re.sub(r"\\sqrt\{([^{}]*)\}", r"√(\1)", texto)

    for comando, simbolo in _REEMPLAZOS.items():
        texto = texto.replace(comando, simbolo)

    texto = re.sub(
        r"_\{([^{}]*)\}",
        lambda m: m.group(1).translate(_SUB), texto,
    )
    texto = re.sub(
        r"_([0-9a-zA-Z])",
        lambda m: m.group(1).translate(_SUB), texto,
    )
    texto = re.sub(
        r"\^\{([^{}]*)\}",
        lambda m: m.group(1).translate(_SUP), texto,
    )
    texto = re.sub(
        r"\^([0-9a-zA-Z])",
        lambda m: m.group(1).translate(_SUP), texto,
    )

    texto = texto.replace("{", "").replace("}", "")
    texto = re.sub(r"[ \t]+", " ", texto)
    return texto.strip()


def _renderizar_matriz(match: re.Match) -> str:
    """Renderiza \\begin{pmatrix}...\\end{pmatrix} a Unicode multilínea.

    Soporta pmatrix, bmatrix, vmatrix, Bmatrix, Vmatrix.
    """
    env = match.group(1)
    contenido = match.group(2)

    # Dividir filas por \\ y columnas por &
    filas_raw = [f.strip() for f in re.split(r"\\\\", contenido) if f.strip()]
    grid: list[list[str]] = []
    for fila in filas_raw:
        cols = [c.strip() for c in fila.split("&")]
        grid.append(cols)

    if not grid:
        return ""

    # Convertir cada celda a unicode (sin matrices anidadas)
    for i, fila in enumerate(grid):
        for j, celda in enumerate(fila):
            grid[i][j] = _convertir_simbolos(celda)

    # Ancho máximo por columna
    num_cols = max(len(f) for f in grid)
    anchos = [0] * num_cols
    for fila in grid:
        for i, celda in enumerate(fila):
            anchos[i] = max(anchos[i], len(celda))

    tl, tr, bl, br = _BRACKETS.get(env, _BRACKETS["p"])

    lineas = []
    for i, fila in enumerate(grid):
        celdas = []
        for j in range(num_cols):
            val = fila[j] if j < len(fila) else ""
            celdas.append(val.center(anchos[j]))
        contenido_fila = "  ".join(celdas)

        if i == 0:
            lineas.append(f"{tl} {contenido_fila} {tr}")
        elif i == len(grid) - 1:
            lineas.append(f"{bl} {contenido_fila} {br}")
        else:
            lineas.append(f"  {contenido_fila}  ")

    return "\n".join(lineas)


def latex_a_unicode(latex: str) -> str:
    """Convierte LaTeX a Unicode, incluyendo matrices."""
    texto = latex.strip()

    # 1. Matrices primero (usan _convertir_simbolos internamente)
    texto = re.sub(
        r"\\begin\{(p|b|v|B|V)matrix\}(.*?)\\end\{\1matrix\}",
        _renderizar_matriz,
        texto,
        flags=re.DOTALL,
    )

    # 2. Símbolos simples
    return _convertir_simbolos(texto)


def contiene_latex(texto: str) -> bool:
    """Heurística: ¿el texto parece contener LaTeX crudo?"""
    patrones = (
        r"\\int", r"\\frac", r"\\sum", r"\\sqrt", r"\\partial",
        r"\\alpha", r"\\beta", r"\\pi", r"\\infty", r"\\cdot",
        r"\\begin\{", r"\\matrix", r"\\hbar",
    )
    return any(re.search(p, texto) for p in patrones)
