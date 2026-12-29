"""Revue automatique d'une pull request, sans modèle : on regarde seulement les fichiers modifiés.

    python -m agents.pr_review --base origin/main [--head HEAD] [--format markdown|github|json] [--fail-on high]

Pour chaque fichier ajouté ou modifié :
- Dockerfile, workflow GitHub Actions, requirements.txt : les contrôles DevOps (agents/devops_checks.py) ;
- fichier .py : l'analyse statique (agents/static_checks.py) ;
- tout fichier texte : détection de secrets probables et signal d'injection de prompt (un signal, jamais un refus).

Le script ne fait que LIRE (git diff, lecture de fichiers) : il n'exécute ni ne modifie rien, et il n'affiche jamais le
contenu d'un secret. Dans les fichiers d'essai (tests, résultats, jeux d'évaluation, motifs de .pr-review-ignore), les alertes
graves sont plafonnées à « moyen » : ils contiennent de faux secrets ou du code fautif exprès ; ailleurs elles sont graves. Il complète la CI (tests + ruff), il ne remplace pas la relecture humaine.
"""
import argparse
import ast
import fnmatch
import json
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath

from .devops_checks import SEVERITY_RANK, detect_kind, run_devops_checks
from .injection_filter import InjectionFilter, PromptInjectionError
from .security import SecretFilter
from .static_checks import run_static_checks

MAX_FILE_BYTES = 1_000_000
MAX_FILES = 200
MAX_FINDINGS_SHOWN = 100
_REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/@^~{}-]*$")
_WORKFLOW = re.compile(r"(^|/)\.github/workflows/[^/]+\.ya?ml$")
_REQUIREMENTS = re.compile(r"(^|/)requirements[^/]*\.txt$")
_DOCKERFILE = re.compile(r"(^|/)(Dockerfile[^/]*|[^/]*\.dockerfile)$", re.IGNORECASE)


class ReviewError(Exception):
    """Erreur d'utilisation (référence git invalide, git absent...)."""


def _finding(path: str, line: int | None, severity: str, rule: str, message: str) -> dict:
    return {"file": path, "line": line, "severity": severity, "rule": rule,
            "message": SecretFilter.sanitize(message)[0]}


IGNORE_FILE = ".pr-review-ignore"
_FIXTURE_DIRS = {"tests", "test", "data", "docs", "fixtures", "results"}


def _is_fixture(path: str, patterns: list[str]) -> bool:
    """Fichier qui contient exprès de faux secrets ou du code fautif (tests, résultats, jeux d'évaluation)."""
    pure = PurePosixPath(path)
    return (pure.name.startswith(("test_", "eval_set")) or bool(_FIXTURE_DIRS & set(pure.parts[:-1]))
            or any(fnmatch.fnmatch(path, pattern) for pattern in patterns))


def load_ignore_patterns(cwd: Path) -> list[str]:
    """Motifs (un par ligne, # = commentaire) de fichiers traités comme des fichiers d'essai : alertes plafonnées à « moyen »."""
    try:
        lines = (cwd / IGNORE_FILE).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    return [ln.strip() for ln in lines if ln.strip() and not ln.strip().startswith("#")]


def changed_files(base: str, head: str, cwd: Path) -> list[str]:
    """Fichiers ajoutés, copiés, modifiés ou renommés entre la base commune et `head` (les suppressions sont ignorées)."""
    for ref in (base, head):
        if not _REF.match(ref):
            raise ReviewError(f"référence git invalide : {ref!r}")
    try:
        done = subprocess.run(["git", "diff", "--name-only", "--diff-filter=ACMR", "-z", f"{base}...{head}", "--"],
                              cwd=cwd, capture_output=True, text=True, check=False, timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ReviewError(f"git est inutilisable : {exc}") from exc
    if done.returncode != 0:
        raise ReviewError("git diff a échoué (la base existe-t-elle ? sinon : git fetch, ou checkout avec "
                          f"fetch-depth: 0) : {done.stderr.strip()[:200]}")
    return [name for name in done.stdout.split("\0") if name]


def review_file(path: str, text: str, patterns: list[str] | None = None) -> list[dict]:
    """Problèmes d'un fichier, d'après son nom et son contenu."""
    fixture = _is_fixture(path, patterns or [])
    findings: list[dict] = []
    kind = None
    if _WORKFLOW.search(path) or _REQUIREMENTS.search(path) or _DOCKERFILE.search(path):
        kind = detect_kind(text)
    if kind:
        for f in run_devops_checks(text, kind)[0]:
            findings.append(_finding(path, f["line"], f["severity"], f["rule"], f["message"]))
    if path.endswith(".py"):
        try:
            tree = ast.parse(text)
        except SyntaxError as exc:
            findings.append(_finding(path, exc.lineno, "high", "PY000", "Erreur de syntaxe : le fichier ne se charge pas."))
        else:
            for issue in run_static_checks(tree):
                severity = "medium" if fixture and issue["severity"] == "high" else issue["severity"]
                findings.append(_finding(path, issue["line"], severity, f"PY:{issue['category']}", issue["message"]))
    if SecretFilter.sanitize(text)[1]:
        severity = "medium" if fixture else "high"
        findings.append(_finding(path, None, severity, "SEC001",
                                 "Secret ou donnée personnelle probable (jeton, mot de passe, clé, adresse e-mail) : à retirer et, si c'est un secret, à renouveler"
                                 + (" ; fichier de test, vérifier que c'est une fausse valeur." if severity == "medium" else ".")))
    try:
        InjectionFilter.scan(text)
    except PromptInjectionError:
        findings.append(_finding(path, None, "low", "INJ001",
                                 "Texte qui s'adresse à une IA ou tente de la détourner : à relire (simple signal)."))
    return findings


def review(base: str, head: str, cwd: Path) -> dict:
    files = changed_files(base, head, cwd)
    findings: list[dict] = []
    skipped: list[dict] = []
    patterns = load_ignore_patterns(cwd)
    for name in files[:MAX_FILES]:
        path = cwd / name
        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                skipped.append({"file": name, "reason": "plus de 1 Mo"})
                continue
            raw = path.read_bytes()
        except OSError as exc:
            skipped.append({"file": name, "reason": f"illisible ({type(exc).__name__})"})
            continue
        if b"\0" in raw:
            skipped.append({"file": name, "reason": "fichier binaire"})
            continue
        findings += review_file(name, raw.decode("utf-8", errors="replace"), patterns)
    skipped += [{"file": name, "reason": f"au-delà de {MAX_FILES} fichiers"} for name in files[MAX_FILES:]]
    findings.sort(key=lambda f: (-SEVERITY_RANK[f["severity"]], f["file"], f["line"] or 0, f["rule"]))
    counts = {level: sum(f["severity"] == level for f in findings) for level in ("high", "medium", "low")}
    return {"base": base, "head": head, "files_reviewed": len(files) - len(skipped), "files_total": len(files),
            "skipped": skipped, "counts": counts, "findings": findings}


# ---------------------------------------------------------------- sorties
def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").replace("\r", " ")


def to_markdown(report: dict) -> str:
    c = report["counts"]
    lines = ["## Revue automatique de la pull request (sans modèle)", "",
             (f"{report['files_reviewed']} fichier(s) relus sur {report['files_total']} modifié(s) : "
              f"**{c['high']} grave(s)**, {c['medium']} moyen(s), {c['low']} faible(s).")]
    if not report["findings"]:
        lines += ["", "Aucun problème détecté par les contrôles automatiques. La relecture humaine reste nécessaire."]
    else:
        lines += ["", "| Gravité | Fichier | Ligne | Règle | Message |", "|---|---|---|---|---|"]
        for f in report["findings"][:MAX_FINDINGS_SHOWN]:
            lines.append(f"| {f['severity']} | `{_cell(f['file'])}` | {f['line'] or '-'} | {f['rule']} | {_cell(f['message'])} |")
        if len(report["findings"]) > MAX_FINDINGS_SHOWN:
            lines.append(f"\n… et {len(report['findings']) - MAX_FINDINGS_SHOWN} autre(s) non affiché(s).")
    if report["skipped"]:
        lines += ["", "Fichiers non relus : " + ", ".join(f"`{_cell(s['file'])}` ({s['reason']})" for s in report["skipped"][:20])]
    lines += ["", ("_Contrôles déterministes sur les fichiers modifiés : ils complètent les tests et la relecture "
                   "humaine, ils ne les remplacent pas._")]
    return "\n".join(lines) + "\n"


def _escape(text: str) -> str:
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def to_github(report: dict) -> str:
    level = {"high": "error", "medium": "warning", "low": "notice"}
    out = []
    for f in report["findings"]:
        where = f"file={_escape(f['file']).replace(',', '%2C').replace(':', '%3A')}" + (f",line={f['line']}" if f["line"] else "")
        out.append(f"::{level[f['severity']]} {where},title={f['rule']}::{_escape(f['message'])}")
    return "\n".join(out) + ("\n" if out else "")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m agents.pr_review",
                                     description="Revue déterministe des fichiers modifiés d'une pull request.")
    parser.add_argument("--base", required=True, help="branche de base, par exemple origin/main")
    parser.add_argument("--head", default="HEAD", help="commit à relire (défaut : HEAD)")
    parser.add_argument("--format", choices=("markdown", "github", "json"), default="markdown")
    parser.add_argument("--fail-on", choices=("high", "medium", "low", "never"), default="high",
                        help="gravité minimale qui fait échouer la commande (défaut : high)")
    args = parser.parse_args(argv)
    try:
        report = review(args.base, args.head, Path.cwd())
    except ReviewError as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 2
    print({"markdown": to_markdown, "github": to_github,
           "json": lambda r: json.dumps(r, ensure_ascii=False, indent=2)}[args.format](report), end="")
    if args.fail_on == "never":
        return 0
    limit = SEVERITY_RANK[args.fail_on]
    return 1 if any(SEVERITY_RANK[f["severity"]] >= limit for f in report["findings"]) else 0


if __name__ == "__main__":
    sys.exit(main())
