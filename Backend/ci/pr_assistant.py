"""Assistant de pull request (CI/CD) : analyse DÉTERMINISTE des fichiers modifiés par une pull request.

Ce qu'il fait, sans modèle de langage et sans jamais exécuter le code de la pull request :
  - Dockerfile, workflows GitHub Actions et requirements.txt : les règles DevOps de l'agent de D
    (agents/devops_checks.py), plus la liste de contrôle « avant déploiement » (aide, pas décision) ;
  - fichiers Python : analyse statique de D (agents/static_checks.py : complexité, motifs à risque),
    docstrings manquantes (aide à la documentation) ;
  - tous les fichiers texte : recherche de secrets avec le filtre du backend. Le message donne le FICHIER et
    la LIGNE, jamais la valeur.
Il écrit un résumé en Markdown (commentaire de la pull request et résumé du job) et peut faire échouer le job
quand un problème grave est trouvé (--fail-on high).

Pourquoi sans modèle : le modèle de 2,4 Go ne tient pas dans un job GitHub Actions gratuit, et un modèle qui lit
du code venu d'une pull request est exposé à l'injection de prompt. Les tests sont lancés par ci.yml ; ce job
n'exécute rien venant de la pull request (il ne lit que du texte).

    python -m Backend.ci.pr_assistant --base <sha> --head <sha> --output resume.md --fail-on high
"""
import argparse
import ast
import re
import subprocess  # nosec B404 - seulement `git diff` avec une liste d'arguments, jamais de shell
import sys
from dataclasses import dataclass, field
from pathlib import Path

from agents.devops_checks import RULES, deployment_readiness, run_devops_checks, verdict_for
from agents.devops_fixes import deployment_assistance
from agents.static_checks import function_metrics, run_static_checks
from Backend.app.secret_filter import mask_secrets

MARKER = "<!-- slm-pr-assistant -->"
MAX_FILES = 200
MAX_FILE_BYTES = 500_000
MAX_LISTED_FINDINGS = 30
MAX_PATCH_CHARS = 3000          # un commentaire GitHub est limité à 65 536 caractères
MAX_COMMENT_CHARS = 60_000
SEVERITY_RANK = {"low": 0, "medium": 1, "high": 2}
SEVERITY_LABEL = {"high": "grave", "medium": "moyen", "low": "faible"}
_SAFE_PATH = re.compile(r"[^A-Za-z0-9_./\- ]")
_SHA = re.compile(r"^[0-9a-fA-F]{7,64}$")
TEXT_SUFFIXES = {".py", ".md", ".txt", ".yml", ".yaml", ".json", ".toml", ".cfg", ".ini", ".env", ".ts", ".tsx",
                 ".js", ".sh", ".sql", ".html", ".css", ".dockerfile", ""}


@dataclass
class Finding:
    path: str
    line: int | None
    severity: str
    rule: str
    message: str


@dataclass
class Report:
    files: list = field(default_factory=list)          # (chemin, type, nombre de problèmes)
    findings: list = field(default_factory=list)
    skipped: list = field(default_factory=list)        # (chemin, raison)
    readiness: dict = field(default_factory=dict)      # chemin -> aide au déploiement
    doc_gaps: dict = field(default_factory=dict)       # chemin -> fonctions et classes sans docstring
    complexity: dict = field(default_factory=dict)     # chemin -> (complexité maximale, fonction)

    def count(self, severity: str) -> int:
        return sum(1 for f in self.findings if f.severity == severity)


def safe_path(path: str) -> str:
    """Un nom de fichier vient de l'auteur de la pull request : on ne garde que des caractères simples."""
    return _SAFE_PATH.sub("?", path)[:200]


def kind_of(path: str) -> str:
    name = Path(path).name
    lowered = name.lower()
    if lowered == "dockerfile" or lowered.startswith("dockerfile.") or lowered.endswith(".dockerfile"):
        return "dockerfile"
    if path.startswith(".github/workflows/") and lowered.endswith((".yml", ".yaml")):
        return "workflow"
    if re.fullmatch(r"requirements[\w.\-]*\.txt", lowered):
        return "requirements"
    if lowered.endswith(".py"):
        return "python"
    return "text" if Path(path).suffix.lower() in TEXT_SUFFIXES else "other"


def _read(root: Path, relative: str):
    """Texte du fichier, ou (None, raison). Jamais de lien symbolique, jamais hors du dépôt, taille limitée."""
    target = root / relative
    try:
        if target.is_symlink():
            return None, "lien symbolique ignoré"
        resolved = target.resolve()
        if root.resolve() not in resolved.parents:
            return None, "hors du dépôt"
        if not resolved.is_file():
            return None, "fichier absent"
        if resolved.stat().st_size > MAX_FILE_BYTES:
            return None, "fichier trop gros"
        return resolved.read_text(encoding="utf-8", errors="replace"), None
    except OSError:
        return None, "illisible"


def _secret_lines(text: str) -> list:
    """Numéros de ligne où le filtre de secrets a masqué quelque chose (jamais la valeur)."""
    masked = mask_secrets(text)
    if masked.count == 0:
        return []
    original, cleaned = text.splitlines(), masked.text.splitlines()
    lines = [i + 1 for i, (a, b) in enumerate(zip(original, cleaned)) if a != b]
    return lines or [None]


def _python_findings(path: str, text: str, report: Report) -> list:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return [Finding(path, None, "high", "PY000", "Le fichier Python ne peut pas être analysé (erreur de syntaxe).")]
    found = [Finding(path, i["line"], i["severity"], "PY-" + i["category"], i["message"])
             for i in run_static_checks(tree)]
    metrics = function_metrics(tree)
    if metrics:
        worst = max(metrics, key=lambda m: m["complexity"])
        report.complexity[path] = (worst["complexity"], worst["name"])
    gaps = [n.name for n in ast.walk(tree)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and not n.name.startswith("_") and ast.get_docstring(n) is None]
    if gaps:
        report.doc_gaps[path] = sorted(set(gaps))[:10]
    return found


def is_test_file(path: str) -> bool:
    name = Path(path).name.lower()
    return name.startswith("test_") or name.endswith(("_test.py", ".test.ts", ".test.tsx")) or "/tests/" in f"/{path}"


def _adapt_for_tests(path: str, found: list) -> list:
    """Dans un fichier de test : pas de rappel de docstring, et un « secret » est le plus souvent une valeur factice
    (gravité moyenne : à relire, sans bloquer la fusion)."""
    if not is_test_file(path):
        return found
    adapted = []
    for f in found:
        if "docstring" in f.message:
            continue
        if f.rule == "SECRET":
            f = Finding(f.path, f.line, "medium", "SECRET-TEST",
                        "Secret probable dans un fichier de test (valeur non affichée) : vérifier qu'il est factice.")
        adapted.append(f)
    return adapted


def analyze_files(root: Path, paths: list) -> Report:
    report = Report()
    for relative in paths[:MAX_FILES]:
        kind = kind_of(relative)
        if kind == "other":
            report.skipped.append((safe_path(relative), "type non analysé"))
            continue
        text, reason = _read(root, relative)
        shown = safe_path(relative)
        if text is None:
            report.skipped.append((shown, reason))
            continue
        found: list = []
        if kind in ("dockerfile", "workflow", "requirements"):
            issues, _ = run_devops_checks(text, kind)
            found += [Finding(shown, i["line"], i["severity"], i["rule"], i["message"]) for i in issues]
            try:
                extra = deployment_assistance(text, kind, issues)    # correction proposée (agent de D)
            except Exception:    # noqa: BLE001 - l'aide est un plus : sa panne ne doit pas bloquer l'analyse
                extra = {}
            report.readiness[shown] = {**deployment_readiness(kind, issues), **extra}
        elif kind == "python":
            found += _python_findings(shown, text, report)
        for line in _secret_lines(text):
            found.append(Finding(shown, line, "high", "SECRET",
                                 "Secret probable dans ce fichier (valeur non affichée) : le retirer et le révoquer."))
        found = _adapt_for_tests(shown, found)
        report.findings += found
        report.files.append((shown, kind, len(found)))
    if len(paths) > MAX_FILES:
        report.skipped.append((f"{len(paths) - MAX_FILES} fichier(s) de plus", "au-delà de la limite de 200"))
    report.findings.sort(key=lambda f: (-SEVERITY_RANK[f.severity], f.path, f.line or 0))
    return report


def _cell(text: str) -> str:
    """Texte sûr dans un tableau Markdown : pas de HTML, de barre verticale, de retour à la ligne."""
    return (str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace("|", "\\|").replace("\n", " ").replace("`", "'"))[:300]


def _fenced(text: str) -> str:
    """Texte placé dans un bloc de code : il vient du fichier de la pull request, donc il ne doit pas pouvoir
    refermer le bloc (trois accents graves) ni être trop long."""
    return text.replace("`" * 3, "'" * 3)[:MAX_PATCH_CHARS].rstrip()


def render(report: Report) -> str:
    high, medium, low = report.count("high"), report.count("medium"), report.count("low")
    verdict = "À corriger avant fusion" if high else ("Des points à relire" if medium else "Rien de grave détecté")
    out = [MARKER, "## Assistant de pull request", "",
           f"**Verdict : {verdict}** — {high} grave(s), {medium} moyen(s), {low} faible(s) "
           f"sur {len(report.files)} fichier(s) analysé(s).", ""]
    if report.files:
        out += ["| Fichier | Type | Problèmes |", "|---|---|---|"]
        out += [f"| `{_cell(p)}` | {k} | {n} |" for p, k, n in report.files]
        out.append("")
    if report.findings:
        out += ["### Problèmes", "", "| Gravité | Fichier | Ligne | Règle | Message |", "|---|---|---|---|---|"]
        for f in report.findings[:MAX_LISTED_FINDINGS]:
            out.append(f"| {SEVERITY_LABEL[f.severity]} | `{_cell(f.path)}` | {f.line or '—'} | {_cell(f.rule)} "
                       f"| {_cell(f.message)} |")
        if len(report.findings) > MAX_LISTED_FINDINGS:
            out.append(f"\n… et {len(report.findings) - MAX_LISTED_FINDINGS} autre(s) problème(s) non listé(s).")
        out.append("")
    for path, info in report.readiness.items():
        todo = [c for c in info["checklist"] if c["status"] != "ok"]
        out += [f"### Aide au déploiement : `{_cell(path)}`", "", f"{_cell(info['reason'])}", ""]
        out += [f"- {'⚠' if c['status'] == 'a_corriger' else '•'} {_cell(c['item'])}" for c in todo]
        for step in info["next_steps"][:3]:
            out.append(f"- Action ({step['rule']}) : {_cell(RULES[step['rule']][2])}")
        patch = info.get("suggested_patch")
        if patch:      # correction proposée par l'agent DevOps de D : à relire puis appliquer par une personne
            out += ["", "<details><summary>Correction proposée (à relire, rien n'est appliqué)</summary>", "",
                    "```diff", _fenced(patch), "```", "", "</details>"]
        out.append("")
    if report.complexity:
        out += ["### Qualité du code Python", "", "| Fichier | Complexité maximale | Fonction | Sans docstring |",
                "|---|---|---|---|"]
        for path, (value, name) in sorted(report.complexity.items()):
            gaps = ", ".join(report.doc_gaps.get(path, [])[:5]) or "—"
            out.append(f"| `{_cell(path)}` | {value}{' ⚠' if value > 10 else ''} | {_cell(name)} | {_cell(gaps)} |")
        out.append("")
    if report.skipped:
        out += ["<details><summary>Fichiers non analysés</summary>", ""]
        out += [f"- `{_cell(p)}` : {_cell(r)}" for p, r in report.skipped[:20]] + ["", "</details>", ""]
    out += ["---", "*Analyse déterministe (règles du projet, sans modèle) : elle ne remplace pas une relecture humaine. "
            "Les tests sont lancés par le workflow « CI ». Ce commentaire ne dit jamais la valeur d'un secret.*"]
    text = "\n".join(out) + "\n"
    if len(text) > MAX_COMMENT_CHARS:
        text = text[:MAX_COMMENT_CHARS] + "\n\n… (résumé tronqué : trop long pour un commentaire)\n"
    return text


def changed_files(root: Path, base: str, head: str) -> list:
    """Fichiers ajoutés ou modifiés entre deux commits (git, sans shell)."""
    if not (_SHA.match(base) and _SHA.match(head)):
        raise ValueError("Identifiants de commit invalides.")
    # B603/B607 : commande fixe, arguments en liste (jamais de shell), identifiants de commit validés ci-dessus
    done = subprocess.run(  # nosec B603 B607
        ["git", "diff", "--name-only", "--diff-filter=ACMR", "-z", f"{base}...{head}"],
        cwd=root, capture_output=True, check=True, timeout=60,
    )
    return [p for p in done.stdout.decode("utf-8", errors="replace").split("\0") if p]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--output", default="pr_summary.md")
    parser.add_argument("--fail-on", choices=("high", "none"), default="high")
    args = parser.parse_args(argv)
    root = Path.cwd()
    report = analyze_files(root, changed_files(root, args.base, args.head))
    Path(args.output).write_text(render(report), encoding="utf-8")
    print(f"{len(report.files)} fichier(s) analysé(s) : {report.count('high')} grave(s), "
          f"{report.count('medium')} moyen(s), {report.count('low')} faible(s).")
    return 1 if args.fail_on == "high" and report.count("high") else 0


if __name__ == "__main__":
    sys.exit(main())
