"""Contrôles DevOps déterministes : Dockerfile, workflow GitHub Actions, requirements.txt, journal CI.

Comme pour l'analyse de code, ces contrôles FONT FOI : le modèle ne fait que résumer (voir devops.py).
Aucune dépendance en plus : les fichiers sont lus ligne par ligne, sans analyseur YAML.
Rien n'est jamais exécuté, et aucun message ne recopie la valeur d'un secret.

Chaque problème a la même forme que ceux de l'analyse de code :
    {"line": int | None, "severity": "low" | "medium" | "high", "category": str, "rule": str,
     "message": str, "recommendation": str}
`line` est le numéro de ligne dans le fichier analysé (None si le problème concerne tout le fichier).
"""
import re

KINDS = ("dockerfile", "workflow", "requirements", "ci_log")
KIND_LABELS = {
    "dockerfile": "Dockerfile",
    "workflow": "workflow GitHub Actions",
    "requirements": "fichier requirements.txt",
    "ci_log": "journal d'exécution CI",
}
SEVERITY_RANK = {"low": 0, "medium": 1, "high": 2}
MAX_LOG_FINDINGS = 10  # un journal peut contenir des centaines de lignes en échec

# règle : (gravité, catégorie, recommandation). Le message précis est écrit au moment de la détection.
RULES: dict[str, tuple[str, str, str]] = {
    # --- Dockerfile ---
    "DF001": ("medium", "reliability", "Fixer une version précise de l'image (ou son empreinte sha256) pour que la construction soit reproductible."),
    "DF002": ("medium", "security", "Ajouter une instruction USER avec un utilisateur sans privilèges avant CMD ou ENTRYPOINT."),
    "DF003": ("low", "quality", "Utiliser COPY ; réserver ADD aux archives locales à extraire."),
    "DF004": ("high", "security", "Télécharger le script, vérifier son empreinte, puis l'exécuter : ne jamais envoyer un téléchargement directement dans un shell."),
    "DF005": ("low", "quality", "Ajouter --no-install-recommends à apt-get install."),
    "DF006": ("low", "quality", "Nettoyer dans le même RUN : rm -rf /var/lib/apt/lists/*."),
    "DF007": ("low", "quality", "Ajouter --no-cache-dir à pip install pour alléger l'image."),
    "DF008": ("high", "security", "Ne jamais écrire un secret dans l'image : le passer à l'exécution (variable d'environnement, secret du service)."),
    "DF009": ("low", "reliability", "Ajouter un HEALTHCHECK pour les services de longue durée."),
    "DF010": ("medium", "reliability", "Fixer chaque paquet avec == (règle du groupe : versions figées)."),
    # --- workflow GitHub Actions ---
    "GH001": ("medium", "security", "Épingler l'action sur l'empreinte complète d'un commit (40 caractères hexadécimaux)."),
    "GH002": ("medium", "security", "Déclarer permissions: au niveau du workflow, avec le minimum nécessaire (contents: read)."),
    "GH003": ("medium", "security", "Éviter pull_request_target ; s'il est indispensable, ne jamais récupérer ni exécuter le code de la pull request."),
    "GH004": ("high", "security", "Passer la valeur par une variable d'environnement (env:) et la lire comme $VAR dans le script."),
    "GH005": ("low", "reliability", "Ajouter timeout-minutes à chaque job pour éviter les exécutions bloquées."),
    "GH006": ("low", "reliability", "Retirer continue-on-error : un échec ignoré cache un problème réel."),
    "GH007": ("medium", "security", "Passer le secret par env: au lieu de l'insérer dans le script ; ne jamais l'afficher."),
    "GH008": ("low", "reliability", "Utiliser une version précise du système (par exemple ubuntu-24.04) pour une exécution reproductible."),
    "GH009": ("medium", "reliability", "Fixer chaque paquet installé avec == (règle du groupe : versions figées)."),
    "GH010": ("high", "security", "Télécharger le script, vérifier son empreinte, puis l'exécuter."),
    "GH011": ("high", "security", "Remplacer write-all par les seules permissions nécessaires."),
    # --- requirements.txt ---
    "RQ001": ("medium", "reliability", "Fixer la version exacte avec == (règle du groupe : versions figées)."),
    "RQ002": ("medium", "security", "Épingler la dépendance Git sur l'empreinte complète d'un commit (@<40 caractères hexadécimaux>)."),
    "RQ003": ("medium", "security", "Éviter --extra-index-url : un paquet portant le même nom sur un autre dépôt peut être installé à sa place."),
    "RQ004": ("high", "security", "Utiliser une adresse https:// ; une adresse http:// permet de modifier les paquets en transit."),
    "RQ005": ("medium", "security", "Retirer --trusted-host : la vérification du certificat est désactivée."),
    # --- journal CI ---
    "LG001": ("high", "test", "Reproduire le test en local, lire l'erreur, corriger le code ou l'attente du test."),
    "LG002": ("medium", "quality", "Corriger l'erreur de style signalée (ruff check --fix peut en corriger une partie)."),
    "LG003": ("medium", "reliability", "Ajouter la dépendance manquante dans requirements.txt avec une version figée."),
    "LG004": ("high", "reliability", "Vérifier le nom et la version du paquet, et sa compatibilité avec la version de Python utilisée."),
    "LG005": ("medium", "reliability", "Chercher l'étape lente ou bloquée ; augmenter le délai seulement si c'est justifié."),
    "LG006": ("medium", "reliability", "Lire le message d'erreur du journal, il indique l'étape en échec."),
}


def _finding(rule: str, line: int | None, message: str, severity: str | None = None) -> dict:
    default_severity, category, fix = RULES[rule]
    return {"line": line, "severity": severity or default_severity, "category": category, "rule": rule,
            "message": message, "recommendation": fix}


# ---------------------------------------------------------------- détection du type de fichier
_REQ_LINE = re.compile(
    r"^(?:-[-\w]+(?:[ =]\S.*)?|[A-Za-z0-9][A-Za-z0-9._-]*(?:\[[^\]]+\])?\s*(?:(?:[<>=!~]=?=?)\s*[^\s,;]+"
    r"(?:\s*,\s*(?:[<>=!~]=?=?)\s*[^\s,;]+)*)?(?:\s*;.*)?|git\+\S+|https?://\S+|\.{0,2}/\S+)$")
_LOG_MARKERS = re.compile(
    r"(?m)^(?:FAILED |ERROR: |##\[error\]|={3,}.*(?:passed|failed|error).*={3,}$|.*Traceback \(most recent call last\)"
    r"|\S+\.py:\d+:\d+: [A-Z]+\d+ |.*(?:ModuleNotFoundError|ImportError|Timeout))")


def detect_kind(text: str) -> str | None:
    """Reconnaît le type de fichier d'après son contenu (aucun nom de fichier n'est nécessaire)."""
    # un commentaire commence par #, sauf les marqueurs des journaux GitHub Actions (##[error], ##[group]…)
    lines = [ln.strip() for ln in text.splitlines()
             if ln.strip() and (not ln.strip().startswith("#") or ln.strip().startswith("##["))]
    if not lines:
        return None
    if re.search(r"(?m)^jobs\s*:", text) and re.search(r"(?m)^\s*(?:runs-on|steps)\s*:", text):
        return "workflow"
    if any(re.match(r"(?i)FROM\s+\S+", ln) for ln in lines):
        return "dockerfile"
    if all(_REQ_LINE.match(re.sub(r"\s+#.*$", "", ln)) for ln in lines):
        return "requirements"
    if _LOG_MARKERS.search(text):
        return "ci_log"
    return None


# ---------------------------------------------------------------- aides communes
_PIPE_TO_SHELL = re.compile(r"\b(?:curl|wget)\b[^|;&\n]*\|\s*(?:sudo\s+)?(?:ba|z)?sh\b")
_OPTIONS_WITH_VALUE = {"-r", "-c", "-e", "--requirement", "--constraint", "--editable", "-i", "--index-url",
                       "--extra-index-url", "--target", "-t", "--prefix", "--root", "--find-links", "-f",
                       "--platform", "--python-version", "--implementation", "--abi", "--cache-dir", "--proxy"}
_SELF_PACKAGES = {"pip", "setuptools", "wheel"}


def unpinned_pip_packages(command: str) -> list[str]:
    """Paquets d'une commande `pip install ...` qui ne sont pas figés avec ==."""
    unpinned: list[str] = []
    for found in re.finditer(r"(?:python3?\s+-m\s+)?pip3?\s+install\b([^&;|\n]*)", command):
        tokens = found.group(1).split()
        skip_next = False
        for token in (tok.strip("\"'") for tok in tokens):
            if skip_next:
                skip_next = False
                continue
            if token in _OPTIONS_WITH_VALUE:
                skip_next = True
                continue
            if token.startswith(("-", "$")):  # option ou variable (les guillemets sont déjà retirés)
                continue
            name = re.split(r"[<>=!~\[;@]", token, maxsplit=1)[0].lower()
            if name in _SELF_PACKAGES or "://" in token or token.startswith((".", "/")) or token.endswith((".whl", ".txt")):
                continue
            if "==" in token and not token.endswith(".*"):
                continue
            if "@" in token:  # paquet @ adresse
                continue
            unpinned.append(name or token)
    return unpinned


def _logical_lines(text: str) -> list[tuple[int, str]]:
    """Lignes logiques (continuations avec \\ rassemblées), avec le numéro de la première ligne physique."""
    result: list[tuple[int, str]] = []
    buffer, start = "", None
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip()
        if start is None and (not line.strip() or line.lstrip().startswith("#")):
            continue
        if start is None:
            start = number
        if line.endswith("\\"):
            buffer += line[:-1] + " "
            continue
        buffer += line
        result.append((start, buffer.strip()))
        buffer, start = "", None
    if buffer and start is not None:
        result.append((start, buffer.strip()))
    return result


# ---------------------------------------------------------------- Dockerfile
_SECRET_NAME = re.compile(r"(?i)(?:password|passwd|secret|token|api_?key|private_?key)")
_MASK_MARKER = "[SECRET"


def _env_pairs(arguments: str) -> list[tuple[str, str]]:
    if "=" in arguments.split(None, 1)[0]:
        return [(m.group(1), m.group(2)) for m in re.finditer(r"(\w+)=(\"[^\"]*\"|'[^']*'|\S+)", arguments)]
    parts = arguments.split(None, 1)
    return [(parts[0], parts[1])] if len(parts) == 2 else []


def check_dockerfile(text: str) -> list[dict]:
    findings: list[dict] = []
    stages: list[dict] = []  # une entrée par FROM : {"line", "name", "instructions": [(ligne, instruction, arguments)]}
    stage_names: set[str] = set()
    has_pip_cache_env = bool(re.search(r"(?im)^\s*ENV\s+PIP_NO_CACHE_DIR\b", text))
    for number, logical in _logical_lines(text):
        word, _, arguments = logical.partition(" ")
        instruction = word.upper()
        if instruction == "FROM":
            parts = [p for p in arguments.split() if not p.startswith("--")]
            image = parts[0] if parts else ""
            name = parts[2].lower() if len(parts) >= 3 and parts[1].upper() == "AS" else ""
            stages.append({"line": number, "name": name, "instructions": []})
            if name:
                stage_names.add(name)
            previous_stage = image.lower() in stage_names and image.lower() != name
            if image and image != "scratch" and "$" not in image and not previous_stage and "@sha256:" not in image:
                tag = image.rsplit(":", 1)[1] if ":" in image.rsplit("/", 1)[-1] else ""
                if tag in ("", "latest"):
                    findings.append(_finding("DF001", number, f"Image de base sans version précise : {image}."))
            continue
        if not stages:  # instructions avant le premier FROM (ARG de construction) : rien à contrôler
            continue
        stages[-1]["instructions"].append((number, instruction, arguments))
        if instruction in ("ENV", "ARG") and arguments.strip():
            for name, value in _env_pairs(arguments):
                value = value.strip("\"'")
                if value and not value.startswith("$") and (_SECRET_NAME.search(name) or _MASK_MARKER in value):
                    findings.append(_finding("DF008", number, f"Secret probable écrit dans l'image : {name}."))
        if instruction == "ADD":
            source = next((t for t in arguments.split() if not t.startswith("--")), "")
            if not source.startswith(("http://", "https://")) and not re.search(r"\.(?:tar(?:\.\w+)?|tgz)$", source):
                findings.append(_finding("DF003", number, f"ADD utilisé pour copier un fichier local : {source}."))
        if instruction == "RUN":
            if _PIPE_TO_SHELL.search(arguments):
                findings.append(_finding("DF004", number, "Un téléchargement est envoyé directement dans un shell."))
            if re.search(r"\bapt(?:-get)?\s+install\b", arguments) and "--no-install-recommends" not in arguments:
                findings.append(_finding("DF005", number, "apt-get install sans --no-install-recommends."))
            if re.search(r"\bapt(?:-get)?\s+(?:update|install)\b", arguments) and not re.search(
                    r"rm\s+-rf\s+/var/lib/apt/lists|apt-get\s+clean", arguments):
                findings.append(_finding("DF006", number, "Les listes de paquets apt ne sont pas nettoyées dans ce RUN."))
            if re.search(r"\bpip3?\s+install\b", arguments) and "--no-cache-dir" not in arguments and not has_pip_cache_env:
                findings.append(_finding("DF007", number, "pip install sans --no-cache-dir."))
            unpinned = unpinned_pip_packages(arguments)
            if unpinned:
                findings.append(_finding("DF010", number, "Paquets non figés : " + ", ".join(unpinned[:5]) + "."))
    if stages:
        final = stages[-1]
        users = [(n, a.strip()) for n, i, a in final["instructions"] if i == "USER"]
        if not users:
            findings.append(_finding("DF002", final["line"], "Aucune instruction USER : le conteneur s'exécute en root."))
        elif users[-1][1].split(":")[0] in ("root", "0"):
            findings.append(_finding("DF002", users[-1][0], "Le conteneur s'exécute en root (USER root)."))
        runs_service = any(i in ("CMD", "ENTRYPOINT") for _, i, _ in final["instructions"])
        if runs_service and not any(i == "HEALTHCHECK" for s in stages for _, i, _ in s["instructions"]):
            findings.append(_finding("DF009", None, "Aucun HEALTHCHECK dans le Dockerfile."))
    return findings


# ---------------------------------------------------------------- workflow GitHub Actions
_UNTRUSTED = re.compile(
    r"\$\{\{[^}]*(?:github\.event\.[\w.\[\]*'\"-]*?(?:title|body|message|name|ref|label|email|branch)\b"
    r"|github\.head_ref)[^}]*\}\}")
_USES = re.compile(r"^\s*-?\s*uses\s*:\s*['\"]?([^\s'\"#]+)")
_FULL_SHA = re.compile(r"^[0-9a-f]{40}$")
_OFFICIAL_OWNERS = {"actions", "github"}


def _run_blocks(lines: list[str]) -> list[tuple[int, str]]:
    """Lignes de scripts (`run:`) du workflow, avec leur numéro de ligne."""
    blocks: list[tuple[int, str]] = []
    index = 0
    while index < len(lines):
        found = re.match(r"^(\s*)(-\s+)?run\s*:\s*(.*)$", lines[index])
        if not found:
            index += 1
            continue
        indent, rest = len(found.group(1)) + len(found.group(2) or ""), found.group(3).strip()
        if rest and rest[0] not in "|>":
            blocks.append((index + 1, rest))
            index += 1
            continue
        index += 1
        while index < len(lines) and (not lines[index].strip() or len(lines[index]) - len(lines[index].lstrip()) > indent):
            if lines[index].strip():
                blocks.append((index + 1, lines[index].strip()))
            index += 1
    return blocks


def check_workflow(text: str) -> list[dict]:
    findings: list[dict] = []
    lines = text.splitlines()
    code_lines = [(n, ln) for n, ln in enumerate(lines, 1) if not ln.lstrip().startswith("#")]
    for number, line in code_lines:
        found = _USES.match(line)
        if found:
            action = found.group(1)
            if action.startswith(("./", "docker://")):
                continue
            name, _, ref = action.partition("@")
            owner = name.split("/")[0].lower()
            if _FULL_SHA.match(ref):
                continue
            if ref.lower() in ("main", "master", "latest", "develop", "dev", "head") or not ref:
                findings.append(_finding("GH001", number, f"Action suivant une branche mobile : {action}.", "high"))
            elif owner in _OFFICIAL_OWNERS:
                findings.append(_finding("GH001", number, f"Action officielle non épinglée sur un commit : {action}.", "low"))
            else:
                findings.append(_finding("GH001", number, f"Action tierce non épinglée sur un commit : {action}."))
        if re.match(r"^\s*permissions\s*:\s*write-all\b", line):
            findings.append(_finding("GH011", number, "permissions: write-all accorde tous les droits d'écriture."))
        if re.match(r"^\s*continue-on-error\s*:\s*true\b", line):
            findings.append(_finding("GH006", number, "continue-on-error: true ignore les échecs de cette étape."))
    if not re.search(r"(?m)^\s*permissions\s*:", "\n".join(ln for _, ln in code_lines)):
        findings.append(_finding("GH002", None, "Aucun bloc permissions: : le jeton reçoit les droits par défaut."))
    target = next(((n, ln) for n, ln in code_lines if "pull_request_target" in ln), None)
    if target:
        dangerous = bool(re.search(r"github\.event\.pull_request\.head\.(?:sha|ref)|github\.head_ref", text))
        findings.append(_finding("GH003", target[0], "pull_request_target "
                                 + ("avec récupération du code de la pull request." if dangerous else "utilisé."),
                                 "high" if dangerous else None))
    first_latest = next(((n, ln) for n, ln in code_lines if re.match(r"^\s*runs-on\s*:\s*\S*-latest\b", ln)), None)
    if first_latest:
        findings.append(_finding("GH008", first_latest[0], "runs-on suit la dernière version du système (…-latest)."))
    for number, command in _run_blocks(lines):
        if command.startswith("#"):
            continue
        if _UNTRUSTED.search(command):
            findings.append(_finding("GH004", number, "Une valeur contrôlée par un tiers (titre, message, nom de branche…) "
                                     "est insérée dans un script."))
        if "${{" in command and "secrets." in command:
            echoed = bool(re.search(r"\becho\b", command))
            findings.append(_finding("GH007", number, "Un secret est inséré directement dans le script"
                                     + (" et affiché." if echoed else "."), "high" if echoed else None))
        if _PIPE_TO_SHELL.search(command):
            findings.append(_finding("GH010", number, "Un téléchargement est envoyé directement dans un shell."))
        unpinned = unpinned_pip_packages(command)
        if unpinned:
            findings.append(_finding("GH009", number, "Paquets non figés : " + ", ".join(unpinned[:5]) + "."))
    # timeout-minutes par job
    jobs_at = next((n for n, ln in enumerate(lines) if re.match(r"^jobs\s*:", ln)), None)
    if jobs_at is not None:
        jobs_end = next((n for n in range(jobs_at + 1, len(lines)) if re.match(r"^[^\s#]", lines[n])), len(lines))
        starts = [n for n in range(jobs_at + 1, jobs_end) if re.match(r"^  [\w-]+\s*:\s*$", lines[n])]
        for position, start in enumerate(starts):
            end = starts[position + 1] if position + 1 < len(starts) else jobs_end
            if not any(re.match(r"^\s+timeout-minutes\s*:", ln) for ln in lines[start:end]):
                findings.append(_finding("GH005", start + 1, f"Le job « {lines[start].strip().rstrip(':')} » n'a pas de timeout-minutes."))
    return sorted(findings, key=lambda f: (f["line"] is None, f["line"] or 0))


# ---------------------------------------------------------------- requirements.txt
def check_requirements(text: str) -> list[dict]:
    findings: list[dict] = []
    for number, raw in enumerate(text.splitlines(), 1):
        line = re.sub(r"\s+#.*$", "", raw.strip())
        if not line or line.startswith("#"):
            continue
        lowered = line.lower()
        if lowered.startswith(("-r", "-c", "--requirement", "--constraint")):
            continue
        if lowered.startswith("--extra-index-url"):
            findings.append(_finding("RQ003", number, "Dépôt de paquets supplémentaire déclaré (--extra-index-url)."))
            if "http://" in lowered:
                findings.append(_finding("RQ004", number, "Dépôt de paquets en http:// (sans chiffrement)."))
            continue
        if lowered.startswith(("--index-url", "-i ", "--find-links", "-f ")):
            if "http://" in lowered:
                findings.append(_finding("RQ004", number, "Dépôt de paquets en http:// (sans chiffrement)."))
            continue
        if lowered.startswith("--trusted-host"):
            findings.append(_finding("RQ005", number, "Vérification du certificat désactivée (--trusted-host)."))
            continue
        if line.startswith("-") and not lowered.startswith("-e"):
            continue
        spec = re.sub(r"^-e\s+", "", line)
        if spec.startswith("git+") or "@ git+" in spec:
            ref = spec.rsplit("@", 1)[1] if "@" in spec.split("://", 1)[-1] else ""
            if not _FULL_SHA.match(ref.split("#")[0]):
                findings.append(_finding("RQ002", number, f"Dépendance Git non épinglée sur un commit : {spec.split('#')[0][:80]}."))
            continue
        if spec.startswith((".", "/")) or "://" in spec:
            continue
        name = re.split(r"[<>=!~\[;\s]", spec, maxsplit=1)[0]
        base = spec.split(";")[0]
        pinned = re.search(r"(?<![<>!~=])==(?!=)\s*[^\s,;]+", base) and not re.search(r"==\s*[^\s,;]*\*", base)
        if not pinned:
            findings.append(_finding("RQ001", number, f"Version non figée : {name}."))
    return findings


# ---------------------------------------------------------------- journal CI
def check_log(text: str) -> tuple[list[dict], dict]:
    findings: list[dict] = []
    counts = {"failed_tests": 0, "lint_errors": 0}
    over: dict[str, int] = {}

    def add(rule: str, number: int, message: str, bucket: str) -> None:
        if sum(1 for f in findings if f["rule"] == rule) < MAX_LOG_FINDINGS:
            findings.append(_finding(rule, number, message))
        else:
            over[bucket] = over.get(bucket, 0) + 1

    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        failed = re.match(r"^FAILED\s+(\S+)(?:\s+-\s+(.*))?$", line)
        lint = re.match(r"^(\S+\.py):(\d+):(\d+):\s+([A-Z]+\d+)\s+(.*)$", line)
        if failed:
            counts["failed_tests"] += 1
            reason = (failed.group(2) or "").strip()[:100]
            add("LG001", number, f"Test en échec : {failed.group(1)}" + (f" ({reason})." if reason else "."), "tests en échec")
        elif lint:
            counts["lint_errors"] += 1
            add("LG002", number, f"{lint.group(4)} dans {lint.group(1)} ligne {lint.group(2)} : {lint.group(5)[:90]}", "erreurs de style")
        elif re.search(r"\b(?:ModuleNotFoundError|ImportError)\b", line):
            add("LG003", number, "Dépendance ou import introuvable : " + line[:120], "imports")
        elif re.match(r"^ERROR:\s+(?:Could not find a version|No matching distribution|Could not build wheels)", line):
            add("LG004", number, "Échec d'installation d'un paquet : " + line[7:120], "installations")
        elif re.search(r"(?i)\b(?:timed out|timeout(?:error)?)\b", line):
            add("LG005", number, "Délai dépassé : " + line[:120], "délais")
        elif line.startswith("##[error]"):
            add("LG006", number, "Erreur de l'étape : " + line[9:120], "erreurs d'étape")
    for bucket, extra in over.items():
        findings.append({"line": None, "severity": "low", "category": "test", "rule": "LG000",
                         "message": f"Et {extra} autre(s) {bucket} non détaillé(s).",
                         "recommendation": "Corriger les premiers, puis relancer."})
    stats = dict(counts)
    for key, pattern in (("passed", r"(\d+) passed"), ("failed", r"(\d+) failed"), ("errors", r"(\d+) errors?\b")):
        matches = re.findall(pattern, text)
        if matches:
            stats[key] = int(matches[-1])
    return findings, stats


# ---------------------------------------------------------------- point d'entrée
def run_devops_checks(text: str, kind: str) -> tuple[list[dict], dict]:
    """Renvoie (problèmes, statistiques). Les statistiques ne concernent que les journaux CI."""
    if kind == "dockerfile":
        return check_dockerfile(text), {}
    if kind == "workflow":
        return check_workflow(text), {}
    if kind == "requirements":
        return check_requirements(text), {}
    if kind == "ci_log":
        return check_log(text)
    raise ValueError(f"Type DevOps inconnu : {kind}")


# Liste de contrôle avant déploiement : chaque point regroupe les règles qui le concernent.
# AIDE seulement : l'agent ne déploie jamais, il dit ce qu'il faut corriger avant que l'humain décide.
READINESS_ITEMS: dict[str, list[tuple[str, tuple[str, ...]]]] = {
    "dockerfile": [
        ("Image de base figée (version ou empreinte)", ("DF001",)),
        ("Exécution sans droits administrateur", ("DF002",)),
        ("Aucun secret dans l'image", ("DF008",)),
        ("Aucun téléchargement exécuté directement", ("DF004",)),
        ("Paquets installés avec versions figées", ("DF010",)),
        ("Surveillance de l'état du service (HEALTHCHECK)", ("DF009",)),
        ("Image légère et propre", ("DF003", "DF005", "DF006", "DF007")),
    ],
    "workflow": [
        ("Actions épinglées sur un commit", ("GH001",)),
        ("Permissions minimales déclarées", ("GH002", "GH011")),
        ("Déclencheur sans risque (pull_request_target)", ("GH003",)),
        ("Aucune entrée non fiable dans un script", ("GH004",)),
        ("Aucun secret ni téléchargement exécuté dans un script", ("GH007", "GH010")),
        ("Exécution bornée et reproductible (délai, système figé)", ("GH005", "GH008")),
        ("Aucun échec ignoré", ("GH006",)),
        ("Paquets installés avec versions figées", ("GH009",)),
    ],
    "requirements": [
        ("Versions figées", ("RQ001",)),
        ("Dépendances Git épinglées sur un commit", ("RQ002",)),
        ("Sources de paquets sûres (https, pas d'index supplémentaire)", ("RQ003", "RQ004", "RQ005")),
    ],
    "ci_log": [
        ("Tests réussis", ("LG001",)),
        ("Style conforme", ("LG002",)),
        ("Dépendances installables", ("LG003", "LG004")),
        ("Aucun délai dépassé", ("LG005",)),
        ("Aucune erreur d'étape", ("LG006",)),
    ],
}
MAX_NEXT_STEPS = 5


def deployment_readiness(kind: str, findings: list[dict]) -> dict:
    """Aide au déploiement, calculée à partir des problèmes (jamais du modèle, jamais d'exécution).

    `ready` veut dire : aucun problème GRAVE détecté par CES règles. Ce n'est pas une preuve que le déploiement
    est sûr, seulement l'absence des problèmes que ces règles savent trouver."""
    by_rule: dict[str, list[dict]] = {}
    for finding in findings:
        by_rule.setdefault(finding["rule"], []).append(finding)
    checklist = []
    for label, rule_ids in READINESS_ITEMS[kind]:
        hits = [f for rule in rule_ids for f in by_rule.get(rule, [])]
        top = max((SEVERITY_RANK[f["severity"]] for f in hits), default=-1)
        status = "ok" if top < 0 else "a_surveiller" if top == 0 else "a_corriger"
        checklist.append({"item": label, "status": status, "rules": sorted({f["rule"] for f in hits})})
    ordered = sorted(by_rule, key=lambda rule: (-max(SEVERITY_RANK[f["severity"]] for f in by_rule[rule]), rule))
    next_steps = [{"rule": rule, "severity": max((f["severity"] for f in by_rule[rule]), key=SEVERITY_RANK.get),
                   "occurrences": len(by_rule[rule]), "action": RULES[rule][2]}
                  for rule in ordered if rule in RULES][:MAX_NEXT_STEPS]
    blocking = sum(1 for f in findings if f["severity"] == "high")
    return {
        "ready": blocking == 0,
        "reason": ("Aucun problème grave détecté par ces règles." if blocking == 0 else
                   f"{blocking} problème(s) grave(s) à corriger avant tout déploiement."),
        "checklist": checklist,
        "next_steps": next_steps,
    }


def verdict_for(findings: list[dict]) -> str:
    """Verdict déterministe : « blocking » (au moins un problème grave), « warnings » (moyens), sinon « ok »."""
    top = max((SEVERITY_RANK[f["severity"]] for f in findings), default=-1)
    return "blocking" if top == 2 else "warnings" if top == 1 else "ok"
