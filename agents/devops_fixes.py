"""Aide au déploiement : corrections proposées, patch à relire et plan de déploiement.

Tout est calculé à partir des problèmes trouvés par devops_checks.py, jamais par le modèle, et RIEN n'est exécuté ni
appliqué : l'agent propose, une personne relit puis applique. Une correction n'est proposée automatiquement que si
elle est sûre et ne demande aucune information en plus (ajouter --no-cache-dir, remplacer ADD par COPY...). Quand il
faut un choix humain (quelle version de l'image ? quel commit ?), la proposition est de type « to_complete » : elle
explique quoi chercher et comment, sans inventer de valeur.

Le résultat s'ajoute à `deployment_readiness` (suggested_fixes, suggested_patch, deployment_plan). Les valeurs
secrètes éventuelles sont masquées dans tout ce qui est renvoyé.
"""
import difflib
import re
from typing import Any

from .devops_checks import _USES, _logical_lines
from .security import SecretFilter

MAX_FIXES = 30
MAX_TO_COMPLETE = 10
MAX_PATCH_CHARS = 20000
LATEST_RUNNERS = {"ubuntu-latest": "ubuntu-24.04", "windows-latest": "windows-2022", "macos-latest": "macos-14"}
PATCH_NAMES = {"dockerfile": "Dockerfile", "workflow": "workflow.yml", "requirements": "requirements.txt"}


def _clean(text: str | None) -> str | None:
    return None if text is None else SecretFilter.sanitize(text)[0]


def _fix(rules: list[str], line: int | None, action: str, before: str | None, after: str | None, note: str) -> dict:
    return {"rules": rules, "line": line, "action": action, "before": _clean(before), "after": _clean(after),
            "note": note}


def _continues(lines: list[str], number: int) -> bool:
    """Vrai si l'instruction s'étend sur plusieurs lignes (\\) : on ne propose alors pas de réécriture automatique."""
    return lines[number - 1].rstrip().endswith("\\")


# ---------------------------------------------------------------- Dockerfile
def _docker_line(line: str, rules: set[str]) -> str:
    new = line
    if "DF003" in rules:
        new = re.sub(r"^(\s*)ADD\b", r"\1COPY", new, flags=re.IGNORECASE)
    if "DF005" in rules:
        new = re.sub(r"\b(apt(?:-get)?\s+install)\b", r"\1 --no-install-recommends", new, count=1)
    if "DF007" in rules:
        new = re.sub(r"\b(pip3?\s+install)\b", r"\1 --no-cache-dir", new, count=1)
    if "DF006" in rules and not new.rstrip().endswith(("&&", "||", ";")):
        new = new.rstrip() + " && rm -rf /var/lib/apt/lists/*"
    return new


def _docker_edits(text: str, findings: list[dict]) -> tuple[list[dict], list[dict]]:
    lines = text.splitlines()
    edits: list[dict] = []
    manual: list[dict] = []
    by_line: dict[int, set[str]] = {}
    for f in findings:
        if f["rule"] in ("DF003", "DF005", "DF006", "DF007") and f["line"]:
            by_line.setdefault(f["line"], set()).add(f["rule"])
    for number, rules in sorted(by_line.items()):
        if number > len(lines) or _continues(lines, number):
            continue
        after = _docker_line(lines[number - 1], rules)
        if after != lines[number - 1]:
            edits.append({"line": number, "kind": "replace", "text": after, "order": 0,
                          "fix": _fix(sorted(rules), number, "replace", lines[number - 1], after,
                                      "Correction sûre, sans information à ajouter.")})
    for f in findings:
        if f["rule"] == "DF002":
            edit = _user_edit(text, lines, f)
            if edit:
                edits.append(edit)
            else:
                manual.append(_fix(["DF002"], f["line"], "to_complete", None, None,
                                   "Créer un utilisateur sans privilèges plus haut dans le Dockerfile, puis remplacer "
                                   "USER root par cet utilisateur (vérifier les droits sur les fichiers copiés)."))
        elif f["rule"] == "DF001" and f["line"]:
            image = next((t for t in lines[f["line"] - 1].split()[1:] if not t.startswith("--")), "image")
            base = image.split("@")[0].split(":")[0]
            manual.append(_fix(["DF001"], f["line"], "to_complete", lines[f["line"] - 1], None,
                               f"Choisir une version précise, par exemple « {base}:<version> » ou "
                               f"« {base}@sha256:<empreinte> » (docker buildx imagetools inspect {base}:<version> "
                               "donne l'empreinte)."))
        elif f["rule"] == "DF009":
            manual.append(_fix(["DF009"], None, "to_complete", None, None,
                               "Ajouter un HEALTHCHECK adapté au service, par exemple : HEALTHCHECK --interval=30s "
                               "CMD <commande qui vérifie que le service répond>."))
    return edits, manual


def _user_edit(text: str, lines: list[str], finding: dict) -> dict | None:
    """Ajoute un utilisateur sans privilèges avant le dernier CMD/ENTRYPOINT (cas : aucune instruction USER)."""
    if "USER root" in finding["message"]:
        return None
    logical = _logical_lines(text)
    last_from = max((n for n, entry in logical if entry.split(None, 1)[0].upper() == "FROM"), default=None)
    if last_from is None:
        return None
    image = lines[last_from - 1].lower()
    start = next((n for n, entry in reversed(logical)
                  if n > last_from and entry.split(None, 1)[0].upper() in ("CMD", "ENTRYPOINT")), None)
    create = ("RUN adduser -D -u 10001 app" if "alpine" in image
              else "RUN useradd --create-home --uid 10001 app")
    block = f"# Utilisateur sans privilèges (vérifier les droits sur les fichiers copiés)\n{create}\nUSER app"
    note = "Le conteneur ne s'exécute plus en root. Vérifier que l'utilisateur peut lire les fichiers de l'application."
    if start is None:
        return {"line": len(lines), "kind": "insert_after", "text": block, "order": 1,
                "fix": _fix(["DF002"], len(lines), "insert", None, block, note)}
    return {"line": start, "kind": "insert_before", "text": block, "order": 1,
            "fix": _fix(["DF002"], start, "insert", None, block, note)}


# ---------------------------------------------------------------- workflow
def _workflow_edits(text: str, findings: list[dict]) -> tuple[list[dict], list[dict]]:
    lines = text.splitlines()
    edits: list[dict] = []
    manual: list[dict] = []
    rules = {f["rule"] for f in findings}
    jobs_at = next((n for n, ln in enumerate(lines, 1) if re.match(r"^jobs\s*:", ln)), None)
    if "GH002" in rules and jobs_at:
        block = "permissions:\n  contents: read\n"
        edits.append({"line": jobs_at, "kind": "insert_before", "text": block, "order": 1,
                      "fix": _fix(["GH002"], jobs_at, "insert", None, block.rstrip("\n"),
                                  "Droits minimaux pour tout le workflow ; n'ajouter d'autres droits que pour un job qui "
                                  "en a besoin.")})
    for f in findings:
        number = f["line"]
        if f["rule"] == "GH005" and number and number <= len(lines):
            line = "    timeout-minutes: 15"
            edits.append({"line": number, "kind": "insert_after", "text": line, "order": 1,
                          "fix": _fix(["GH005"], number, "insert", None, line,
                                      "Durée maximale de 15 minutes, à ajuster selon le job.")})
        elif f["rule"] == "GH006" and number:
            new = re.sub(r"continue-on-error\s*:\s*true", "continue-on-error: false", lines[number - 1])
            edits.append({"line": number, "kind": "replace", "text": new, "order": 0,
                          "fix": _fix(["GH006"], number, "replace", lines[number - 1], new,
                                      "Un échec de cette étape fera échouer le workflow, ce qui est le but.")})
        elif f["rule"] == "GH011" and number:
            indent = re.match(r"\s*", lines[number - 1]).group()
            new = f"{indent}permissions:\n{indent}  contents: read"
            edits.append({"line": number, "kind": "replace", "text": new, "order": 0,
                          "fix": _fix(["GH011"], number, "replace", lines[number - 1], new,
                                      "Ajouter ensuite les seuls droits d'écriture réellement nécessaires.")})
        elif f["rule"] == "GH001" and number and len(manual) < MAX_TO_COMPLETE:
            found = _USES.match(lines[number - 1])
            action = found.group(1) if found else "<action>@<version>"
            name, _, ref = action.partition("@")
            manual.append(_fix(["GH001"], number, "to_complete", lines[number - 1], None,
                               f"Remplacer « {action} » par « {name}@<empreinte du commit> # {ref or '<version>'} ». "
                               f"L'empreinte s'obtient avec : gh api repos/{name}/commits/{ref or '<version>'} "
                               "--jq .sha"))
    for number, line in enumerate(lines, 1):
        match = re.match(r"^(\s*runs-on\s*:\s*)(\S+-latest)\b(.*)$", line)
        if match and match.group(2) in LATEST_RUNNERS:
            new = f"{match.group(1)}{LATEST_RUNNERS[match.group(2)]}{match.group(3)}"
            edits.append({"line": number, "kind": "replace", "text": new, "order": 0,
                          "fix": _fix(["GH008"], number, "replace", line, new,
                                      "Version du système fixée : l'exécution ne change plus sans prévenir.")})
    return edits, manual


# ---------------------------------------------------------------- requirements.txt
def _requirements_edits(text: str, findings: list[dict]) -> tuple[list[dict], list[dict]]:
    lines = text.splitlines()
    edits: list[dict] = []
    manual: list[dict] = []
    for f in findings:
        number = f["line"]
        if not number or number > len(lines):
            continue
        line = lines[number - 1]
        if f["rule"] == "RQ004" and "http://" in line:
            new = line.replace("http://", "https://")
            edits.append({"line": number, "kind": "replace", "text": new, "order": 0,
                          "fix": _fix(["RQ004"], number, "replace", line, new,
                                      "Vérifier que le serveur accepte https.")})
        elif f["rule"] == "RQ005" and line.strip().startswith("--trusted-host"):
            edits.append({"line": number, "kind": "delete", "text": "", "order": 0,
                          "fix": _fix(["RQ005"], number, "delete", line, None,
                                      "La vérification du certificat n'est plus désactivée.")})
        elif f["rule"] == "RQ001" and len(manual) < MAX_TO_COMPLETE:
            package = re.match(r"[A-Za-z0-9][A-Za-z0-9._-]*", line.strip())
            name = package.group() if package else "<paquet>"
            manual.append(_fix(["RQ001"], number, "to_complete", line, None,
                               f"Écrire « {name}==<version> ». La version installée s'obtient avec : "
                               f"pip freeze | grep -i {name}"))
        elif f["rule"] == "RQ002" and len(manual) < MAX_TO_COMPLETE:
            manual.append(_fix(["RQ002"], number, "to_complete", line, None,
                               "Ajouter à la fin de l'adresse « @<empreinte du commit de 40 caractères> »."))
    return edits, manual


# ---------------------------------------------------------------- patch
def apply_edits(lines: list[str], edits: list[dict]) -> list[str]:
    """Applique les modifications de la dernière ligne à la première, pour que les numéros restent valables."""
    out = list(lines)
    for edit in sorted(edits, key=lambda e: (e["line"], e["order"]), reverse=True):
        index = edit["line"] - 1
        new_lines = edit["text"].split("\n")
        if edit["kind"] == "replace":
            out[index:index + 1] = new_lines
        elif edit["kind"] == "delete":
            del out[index]
        elif edit["kind"] == "insert_before":
            out[index:index] = new_lines
        elif edit["kind"] == "insert_after":
            out[index + 1:index + 1] = new_lines
    return out


def _patch(lines: list[str], edits: list[dict], kind: str) -> str:
    if not edits:
        return ""
    name = PATCH_NAMES[kind]
    patched = apply_edits(lines, edits)
    diff = difflib.unified_diff([ln + "\n" for ln in lines], [ln + "\n" for ln in patched],
                                fromfile=f"a/{name}", tofile=f"b/{name}", n=2)
    text = _clean("".join(diff)) or ""
    if len(text) > MAX_PATCH_CHARS:
        text = text[:MAX_PATCH_CHARS] + "\n[...patch tronqué...]\n"
    return text


# ---------------------------------------------------------------- plan de déploiement
def _plan(kind: str, findings: list[dict]) -> list[dict]:
    blocking = sorted({f["rule"] for f in findings if f["severity"] == "high"})
    steps: list[dict] = []
    if blocking:
        steps.append({"action": "Corriger d'abord les problèmes graves : " + ", ".join(blocking) + ".", "commands": []})
    if kind == "dockerfile":
        steps += [
            {"action": "Construire l'image en local, avec une version précise.",
             "commands": ["docker build -t <nom>:<version> ."]},
            {"action": "Lancer le conteneur et vérifier qu'il démarre et répond.",
             "commands": ["docker run --rm -p <port>:<port> <nom>:<version>"]},
            {"action": "Rechercher les vulnérabilités connues dans les dépendances.",
             "commands": ["pip-audit -r requirements.txt"]},
            {"action": "Publier l'image avec une version précise (jamais « latest ») après relecture.", "commands": []},
        ]
    elif kind == "workflow":
        steps += [
            {"action": "Ouvrir une pull request depuis une branche de test et lire l'exécution du workflow.",
             "commands": []},
            {"action": "Vérifier que les droits du jeton (permissions) sont les seuls nécessaires.", "commands": []},
            {"action": "Relire les actions tierces et leurs versions avant la fusion.", "commands": []},
        ]
    elif kind == "requirements":
        steps += [
            {"action": "Vérifier que les versions figées s'installent ensemble, sans rien installer.",
             "commands": ["pip install --dry-run -r requirements.txt"]},
            {"action": "Rechercher les vulnérabilités connues.", "commands": ["pip-audit -r requirements.txt"]},
        ]
    else:  # journal CI
        steps += [
            {"action": "Reproduire l'étape en échec en local, avec la même commande que la CI.", "commands": []},
            {"action": "Corriger, puis relancer le workflow.", "commands": []},
        ]
    steps.append({"action": "Déployer seulement après validation humaine : l'assistant ne déploie rien.", "commands": []})
    return [{"step": n, **step} for n, step in enumerate(steps, 1)]


def _build(text: str, kind: str, findings: list[dict]) -> tuple[list[dict], list[dict]]:
    builders = {"dockerfile": _docker_edits, "workflow": _workflow_edits, "requirements": _requirements_edits}
    return builders[kind](text, findings) if kind in builders else ([], [])


def apply_fixes(text: str, kind: str, findings: list[dict]) -> str:
    """Texte après application des corrections sûres (pour relire ou tester ; le fichier d'origine n'est jamais écrit)."""
    edits, _ = _build(text, kind, findings)
    out = "\n".join(apply_edits(text.splitlines(), edits))
    return out + "\n" if text.endswith("\n") else out


def deployment_assistance(text: str, kind: str, findings: list[dict]) -> dict[str, Any]:
    """Corrections proposées, patch à relire et plan de déploiement. Ne modifie rien, n'exécute rien."""
    edits, manual = _build(text, kind, findings)
    fixes = sorted((e["fix"] for e in edits), key=lambda f: (f["line"] is None, f["line"] or 0))
    # Le patch est construit sur la version masquée du fichier : aucun secret ne sort, mais s'il y en avait,
    # les lignes de contexte ne correspondent plus au fichier réel (patch_masked) et il faut l'appliquer à la main.
    original = text.splitlines()
    masked = (_clean(text) or "").splitlines()
    patch_masked = masked != original
    base = masked if len(masked) == len(original) else original
    patch = _patch(base, edits, kind) if kind in PATCH_NAMES else ""
    return {"suggested_fixes": (fixes + manual)[:MAX_FIXES], "suggested_patch": patch, "patch_masked": patch_masked,
            "deployment_plan": _plan(kind, findings)}
