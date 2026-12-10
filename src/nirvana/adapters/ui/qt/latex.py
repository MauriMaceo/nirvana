"""Conversor de LaTeX crudo a Unicode legible, con soporte de matrices."""

from __future__ import annotations

import re

# Comandos LaTeX → símbolo Unicode.
# NOTA: NO incluir "=", "+", "→" aquí. Esos son reemplazos para TTS (hablar),
# no para renderizar ecuaciones. En una ecuación "=" debe verse como "=",
# no como "igual a".
_REEMPLAZOS = {
    # Letras griegas minúsculas
    r"\alpha": "α", r"\beta": "β", r"\gamma": "γ", r"\delta": "δ",
    r"\epsilon": "ε", r"\varepsilon": "ε", r"\zeta": "ζ", r"\eta": "η",
    r"\theta": "θ", r"\vartheta": "ϑ", r"\iota": "ι", r"\kappa": "κ",
    r"\lambda": "λ", r"\mu": "μ", r"\nu": "ν", r"\xi": "ξ", r"\pi": "π",
    r"\rho": "ρ", r"\sigma": "σ", r"\varsigma": "ς", r"\tau": "τ",
    r"\upsilon": "υ", r"\phi": "φ", r"\varphi": "φ", r"\chi": "χ",
    r"\psi": "ψ", r"\omega": "ω",
    # Letras griegas mayúsculas
    r"\Gamma": "Γ", r"\Delta": "Δ", r"\Theta": "Θ", r"\Lambda": "Λ",
    r"\Xi": "Ξ", r"\Pi": "Π", r"\Sigma": "Σ", r"\Phi": "Φ",
    r"\Psi": "Ψ", r"\Omega": "Ω",
    # Constantes y letras especiales
    r"\hbar": "ħ", r"\ell": "ℓ", r"\imath": "ı", r"\jmath": "ȷ",
    r"\Re": "ℜ", r"\Im": "ℑ", r"\aleph": "ℵ",
    # Operadores grandes
    r"\int": "∫", r"\iint": "∬", r"\iiint": "∭", r"\oint": "∮",
    r"\sum": "∑", r"\prod": "∏", r"\coprod": "∐",
    r"\partial": "∂", r"\nabla": "∇",
    r"\infty": "∞", r"\pm": "±", r"\mp": "∓",
    r"\times": "×", r"\div": "÷", r"\cdot": "·", r"\ast": "*",
    r"\star": "⋆", r"\circ": "∘", r"\bullet": "•",
    # Relaciones
    r"\leq": "≤", r"\le": "≤", r"\geq": "≥", r"\ge": "≥",
    r"\neq": "≠", r"\ne": "≠", r"\approx": "≈", r"\equiv": "≡",
    r"\sim": "∼", r"\simeq": "≃", r"\cong": "≅", r"\propto": "∝",
    r"\ll": "≪", r"\gg": "≫",
    # Flechas
    r"\to": "→", r"\rightarrow": "→", r"\leftarrow": "←",
    r"\leftrightarrow": "↔", r"\Rightarrow": "⇒", r"\Leftarrow": "⇐",
    r"\Leftrightarrow": "⇔", r"\mapsto": "↦", r"\uparrow": "↑",
    r"\downarrow": "↓",
    # Conjuntos y lógica
    r"\in": "∈", r"\notin": "∉", r"\ni": "∋",
    r"\subset": "⊂", r"\supset": "⊃", r"\subseteq": "⊆", r"\supseteq": "⊇",
    r"\cup": "∪", r"\cap": "∩", r"\setminus": "∖", r"\emptyset": "∅",
    r"\forall": "∀", r"\exists": "∃", r"\nexists": "∄",
    r"\neg": "¬", r"\land": "∧", r"\lor": "∨", r"\vdash": "⊢",
    # Geometría
    r"\angle": "∠", r"\perp": "⊥", r"\parallel": "∥",
    r"\degree": "°", r"\prime": "′", r"\triangle": "△",
    # Operadores con nombre (texto)
    r"\arg": "arg", r"\max": "máx", r"\min": "mín",
    r"\log": "log", r"\ln": "ln", r"\lg": "lg",
    r"\sin": "sen", r"\cos": "cos", r"\tan": "tan",
    r"\cot": "cot", r"\sec": "sec", r"\csc": "csc",
    r"\arcsin": "arcsen", r"\arccos": "arccos", r"\arctan": "arctan",
    r"\sinh": "senh", r"\cosh": "cosh", r"\tanh": "tanh",
    r"\exp": "exp", r"\lim": "lím", r"\det": "det", r"\dim": "dim",
    r"\ker": "ker", r"\deg": "deg", r"\gcd": "mcd", r"\sup": "sup",
    r"\inf": "ínf", r"\Pr": "Pr",
    # Espacios y delimitadores
    r"\,": " ", r"\;": " ", r"\:": " ", r"\!": "",
    r"\quad": "  ", r"\qquad": "    ",
    r"\left": "", r"\right": "",
    r"\big": "", r"\Big": "", r"\bigg": "", r"\Bigg": "",
    r"\bigl": "", r"\bigr": "", r"\Bigl": "", r"\Bigr": "",
    r"\{": "{", r"\}": "}", r"\_": "_", r"\&": "&",
    r"\$": "$", r"\#": "#", r"\%": "%",
}

# Letras de doble trazo (mathbb)
_MATBB = {
    "R": "ℝ", "N": "ℕ", "Z": "ℤ", "Q": "ℚ", "C": "ℂ", "H": "ℍ",
    "P": "ℙ", "F": "𝔽", "E": "𝔼", "A": "𝔸",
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
    "p": ("⎛", "⎞", "⎝", "⎠"),
    "b": ("⎡", "⎤", "⎣", "⎦"),
    "v": ("│", "│", "│", "│"),
    "B": ("⎧", "⎫", "⎩", "⎭"),
    "V": ("‖", "‖", "‖", "‖"),
}


def _convertir_simbolos(latex: str) -> str:
    """Convierte símbolos LaTeX simples (sin matrices)."""
    texto = latex.strip()

    # 1. \text{...}, \operatorname{...}, \mathrm{...} → contenido tal cual
    texto = re.sub(
        r"\\(?:text|operatorname|mathrm|textbf|textit|mathit|mathsf|mathtt)\{([^{}]*)\}",
        r"\1", texto,
    )

    # 2. \text pegado a palabra sin llaves (ej. \textAcción) → palabra sin \text
    texto = re.sub(
        r"\\text([A-Za-zÁÉÍÓÚáéíóúÑñÜü][A-Za-zÁÉÍÓÚáéíóúÑñÜüíóú]*)",
        r"\1", texto,
    )

    # 3. \mathbb{X} → doble trazo
    texto = re.sub(
        r"\\mathbb\{([A-Z])\}",
        lambda m: _MATBB.get(m.group(1), m.group(1)),
        texto,
    )

    # 4. \mathcal{X}, \mathbf{X}, \mathsf{X}, \mathtt{X}, \mathit{X} → X
    texto = re.sub(
        r"\\(?:mathcal|mathbf|mathsf|mathtt|mathit|mathfrak)\{([^{}]*)\}",
        r"\1", texto,
    )

    # 5. \frac{a}{b} → (a)/(b)
    texto = re.sub(
        r"\\frac\{([^{}]*)\}\{([^{}]*)\}", r"(\1)/(\2)", texto,
    )
    # 6. \sqrt{x} → √(x)
    texto = re.sub(r"\\sqrt\{([^{}]*)\}", r"√(\1)", texto)

    # 7. Reemplazos de comandos simples
    for comando, simbolo in _REEMPLAZOS.items():
        texto = texto.replace(comando, simbolo)

    # 8. Subíndices _{...} y _x
    texto = re.sub(
        r"_\{([^{}]*)\}",
        lambda m: m.group(1).translate(_SUB), texto,
    )
    texto = re.sub(
        r"_([0-9a-zA-Z])",
        lambda m: m.group(1).translate(_SUB), texto,
    )

    # 9. Superíndices ^{...} y ^x
    texto = re.sub(
        r"\^\{([^{}]*)\}",
        lambda m: m.group(1).translate(_SUP), texto,
    )
    texto = re.sub(
        r"\^([0-9a-zA-Z])",
        lambda m: m.group(1).translate(_SUP), texto,
    )

    # 10. Limpiar llaves sueltas y espacios múltiples
    texto = texto.replace("{", "").replace("}", "")
    texto = re.sub(r"[ \t]+", " ", texto)

    return texto.strip()


def _renderizar_matriz(match: re.Match) -> str:
    """Renderiza \\begin{pmatrix}...\\end{pmatrix} a Unicode multilínea."""
    env = match.group(1)
    contenido = match.group(2)

    filas_raw = [f.strip() for f in re.split(r"\\\\", contenido) if f.strip()]
    grid: list[list[str]] = []
    for fila in filas_raw:
        cols = [c.strip() for c in fila.split("&")]
        grid.append(cols)

    if not grid:
        return ""

    for i, fila in enumerate(grid):
        for j, celda in enumerate(fila):
            grid[i][j] = _convertir_simbolos(celda)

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
        r"\\text", r"\\arg", r"\\max", r"\\min", r"\\log",
        r"\\mathbb", r"\\mathcal", r"\\mathbf", r"\\operatorname",
    )
    return any(re.search(p, texto) for p in patrones)
