"""Maintenabilité et dette technique des fichiers Python, sans modèle et sans exécuter le code.

Indice de maintenabilité : radon (0 à 100 ; rang A au-dessus de 19, B de 10 à 19, C en dessous de 10).
Complexité et imbrication : les mesures de `static_checks`. La « dette » est une liste de signaux comptés
(fonctions complexes, longues ou trop imbriquées, marqueurs TODO), pas une estimation en heures.

Usage : python -m agents.maintainability [dossier ...] [--markdown rapport.md] [--json rapport.json]
"""
import argparse
import ast
import io
import json
import re
import sys
import tokenize
from pathlib import Path

from radon.metrics import mi_rank, mi_visit
from radon.raw import analyze

from .safe_fs import BLOCKED_DIRS
from .static_checks import cyclomatic_complexity, max_nesting

MAX_COMPLEXITY = 10
MAX_LINES = 60
MAX_DEPTH = 4
MAX_BYTES = 500_000
_MARKER = re.compile(r"#.*\b(TODO|FIXME|HACK|XXX)\b")


def _markers(code: str) -> list[int]:
    """Lignes des vrais commentaires TODO/FIXME (le même mot dans une chaîne n'est pas compté)."""
    tokens = tokenize.generate_tokens(io.StringIO(code).readline)
    return [t.start[0] for t in tokens if t.type == tokenize.COMMENT and _MARKER.search(t.string)]


def measure_code(code: str) -> dict:
    """Mesures d'un fichier Python. Lève SyntaxError si le code n'est pas analysable."""
    tree = ast.parse(code)
    raw = analyze(code)
    index = mi_visit(code, multi=True)
    signals = []
    functions = 0
    worst = 0
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        functions += 1
        complexity = cyclomatic_complexity(node)
        worst = max(worst, complexity)
        length = node.end_lineno - node.lineno + 1
        depth = max_nesting(node)
        for value, limit, label in ((complexity, MAX_COMPLEXITY, "complexité"), (length, MAX_LINES, "lignes"),
                                    (depth, MAX_DEPTH, "imbrication")):
            if value > limit:
                signals.append({"line": node.lineno, "function": node.name,
                                "signal": f"{label} {value} (seuil {limit})"})
    signals += [{"line": line, "function": "", "signal": "marqueur TODO/FIXME"} for line in _markers(code)]
    return {"maintainability_index": round(index, 1), "rank": mi_rank(index), "sloc": raw.sloc,
            "comments": raw.comments, "functions": functions, "max_complexity": worst, "signals": signals}


def python_files(paths: list[str]):
    for given in paths:
        base = Path(given)
        candidates = [base] if base.is_file() else sorted(base.rglob("*.py"))
        for path in candidates:
            parts = path.relative_to(base).parts[:-1] if path != base else ()
            if path.suffix != ".py" or path.is_symlink() or any(p.lower() in BLOCKED_DIRS for p in parts):
                continue
            if any(p.startswith(".venv") for p in parts) or path.stat().st_size > MAX_BYTES:
                continue
            yield path


def measure_paths(paths: list[str]) -> dict:
    files, skipped = {}, []
    for path in python_files(paths):
        try:
            files[path.as_posix()] = measure_code(path.read_text(encoding="utf-8-sig"))
        except (SyntaxError, ValueError, tokenize.TokenError):
            skipped.append(path.as_posix())
    ranks = {rank: sum(m["rank"] == rank for m in files.values()) for rank in "ABC"}
    mean = sum(m["maintainability_index"] for m in files.values()) / len(files) if files else 0.0
    summary = {"files": len(files), "mean_maintainability_index": round(mean, 1), "ranks": ranks,
               "sloc": sum(m["sloc"] for m in files.values()),
               "debt_signals": sum(len(m["signals"]) for m in files.values()), "skipped": skipped}
    return {"summary": summary, "files": files}


def to_markdown(report: dict, top: int = 10) -> str:
    s = report["summary"]
    ranks = s["ranks"]
    intro = (f"{s['files']} fichiers Python, {s['sloc']} lignes de code, indice moyen "
             f"{s['mean_maintainability_index']}/100, rangs A/B/C : {ranks['A']}/{ranks['B']}/{ranks['C']}, "
             f"{s['debt_signals']} signaux de dette.")
    lines = ["# Maintenabilité et dette technique", "", intro,
             "", "| Fichier | Indice | Rang | Complexité max | Signaux |", "|---|---|---|---|---|"]
    worst = sorted(report["files"].items(), key=lambda item: (item[1]["maintainability_index"], item[0]))
    lines += [f"| {name} | {m['maintainability_index']} | {m['rank']} | {m['max_complexity']} | "
              f"{len(m['signals'])} |" for name, m in worst[:top]]
    if s["skipped"]:
        lines += ["", "Non analysés : " + ", ".join(s["skipped"])]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Maintenabilité et dette technique (Python).")
    parser.add_argument("paths", nargs="*", default=["."])
    parser.add_argument("--markdown")
    parser.add_argument("--json")
    args = parser.parse_args(argv)
    missing = [p for p in args.paths if not Path(p).exists()]
    if missing:
        print("Introuvable : " + ", ".join(missing), file=sys.stderr)
        return 2
    report = measure_paths(args.paths)
    text = to_markdown(report)
    if args.markdown:
        Path(args.markdown).write_text(text, encoding="utf-8")
    if args.json:
        Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
