"""Convert LaTeX math (as produced by MinerU) into readable plain text."""
import re

SYMBOLS = {
    "alpha": "alpha", "beta": "beta", "gamma": "gamma", "delta": "delta",
    "epsilon": "epsilon", "varepsilon": "epsilon", "theta": "theta",
    "lambda": "lambda", "mu": "mu", "sigma": "sigma", "pi": "pi",
    "phi": "phi", "omega": "omega", "tau": "tau", "rho": "rho",
    "cdot": "*", "times": "x", "leq": "<=", "le": "<=", "geq": ">=",
    "ge": ">=", "neq": "!=", "approx": "~", "in": " in ", "to": "->",
    "rightarrow": "->", "infty": "infinity", "pm": "+/-", "sum": "sum",
    "prod": "prod", "log": "log", "max": "max", "min": "min",
    "exp": "exp", "ldots": "...", "dots": "...", "cdots": "...",
    "quad": " ", "qquad": " ", "mid": "|", "ell": "l",
}
TEXT_CMDS = r"(?:text|mathrm|mathbf|mathit|mathcal|operatorname|mbox|rm|bf)"


def _script(m):
    op, body = m.group(1), m.group(2).strip()
    if " " in body and all(len(t) == 1 for t in body.split()):
        body = body.replace(" ", "")          # "d r o p" -> "drop"
    if re.fullmatch(r"[\w.]+", body):
        return op + body
    return f"{op}({body})"


def _math(s):
    s = re.sub(r"\\begin\s*\{[^}]*\}(\s*\{[^}]*\})?|\\end\s*\{[^}]*\}", " ", s)
    s = s.replace("\\\\", " ; ")
    s = re.sub(r"\\tag\{([^}]*)\}", r"   (\1)", s)
    s = re.sub(r"\\(?:left|right|big|Big)\b\s*", "", s)
    for _ in range(4):                          # nested braces, inside-out
        s = re.sub(r"\\" + TEXT_CMDS + r"\s*\{([^{}]*)\}", r"\1", s)
        s = re.sub(r"\\(?:d?frac)\s*\{([^{}]*)\}\s*\{([^{}]*)\}",
                   lambda m: f"({m.group(1).strip()})/({m.group(2).strip()})",
                   s)
        s = re.sub(r"\\sqrt\s*\{([^{}]*)\}",
                   lambda m: f"sqrt({m.group(1).strip()})", s)
        s = re.sub(r"([_^])\s*\{([^{}]*)\}", _script, s)
    s = re.sub(r"([_^])\s*(\w)", r"\1\2", s)
    s = re.sub(r"\\([A-Za-z]+)",
               lambda m: SYMBOLS.get(m.group(1), m.group(1)), s)
    s = re.sub(r"\\[;,! ]", " ", s)
    s = s.replace("{", "").replace("}", "").replace("\\", "")
    s = re.sub(r"(?<=\d)\s+(?=[\d.]\b)|(?<=\.)\s+(?=\d)", "", s)  # 0 . 1
    for _ in range(2):                          # "p o s" -> "pos"
        s = re.sub(r"(?<![A-Za-z0-9])((?:[a-z]\s+){2,}[a-z])(?![A-Za-z0-9])",
                   lambda m: re.sub(r"\s+", "", m.group(1)), s)
    s = re.sub(r"\s+([,.;)\]])", r"\1", s)
    s = re.sub(r"([(\[])\s+", r"\1", s)
    s = re.sub(r"\s*([_^])\s*", r"\1", s)
    return re.sub(r"[ \t]+", " ", s).strip()


def latex_to_text(text):
    if not text:
        return text
    delimiters = (
        (r"\$\$(.+?)\$\$", re.S),
        (r"\\\[(.+?)\\\]", re.S),
        (r"\\\((.+?)\\\)", re.S),
        (r"\$(.+?)\$", re.S),
    )
    for pattern, flags in delimiters:
        text = re.sub(pattern, lambda m: _math(m.group(1)), text, flags=flags)
    return text


def clean_chunk_text(chunk):
    """Plain-text version of a chunk's content (equation chunks are
    pure LaTeX with no $ delimiters)."""
    body = chunk.get("content") or chunk["metadata"].get("caption") or ""
    if chunk["type"] == "equation":
        return _math(body)
    return latex_to_text(body)
