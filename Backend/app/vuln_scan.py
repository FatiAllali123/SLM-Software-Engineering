"""Vulnérabilités dans le code produit par le modèle, avec Bandit (rang 5 : analyse du code généré).

Complète output_scan.py : output_scan repère les instructions DANGEREUSES (exécuter des commandes, ouvrir un réseau,
eval...) ; ici on cherche les FAILLES de programmation que le modèle peut écrire sans mauvaise intention
(`yaml.load`, `hashlib.md5`, `verify=False`, `shell=True`, `Flask(debug=True)`, `tempfile.mktemp`, Jinja sans
échappement...). Ce module ne lance rien : Bandit lit le code, il ne l'exécute pas.

Règles :
- Seuil : gravité HAUTE avec confiance au moins moyenne, ou gravité moyenne avec confiance haute. Les avertissements
  faibles (assert, random, mot de passe suspect...) sont ignorés : les tests générés sont pleins d'`assert`.
- Les commentaires `# nosec` écrits par le modèle sont IGNORÉS (sinon une faille se cacherait derrière).
- On ne renvoie jamais le code ni la ligne trouvée : seulement oui / non (et les identifiants de règles aux tests).
- Un doute grave => validation humaine (202, raison `vulnerable_generated_code`). Si Bandit plante sur un bloc,
  on se protège aussi. Si Bandit n'est pas installé : l'analyse est sautée et un avertissement est écrit
  (output_scan.py continue de protéger), pour ne pas bloquer toutes les réponses.
"""
import logging
import os
import tempfile
import threading

from .output_scan import (_FENCE, _PYTHON_TAGS, MAX_BLOCKS, MAX_DEPTH, MAX_SCANNED_CHARS)

logger = logging.getLogger("backend.vuln_scan")
logging.getLogger("bandit").setLevel(logging.ERROR)     # Bandit est bavard : seules ses erreurs nous intéressent

try:
    from bandit.core import config as _bandit_config
    from bandit.core import manager as _bandit_manager
except ImportError:      # pragma: no cover - testé en remplaçant la variable
    _bandit_config = _bandit_manager = None

REASON = "vulnerable_generated_code"
_RANK = {"UNDEFINED": 0, "LOW": 1, "MEDIUM": 2, "HIGH": 3}
_LOCK = threading.Lock()       # Bandit charge ses règles dans des variables partagées : un contrôle à la fois
_warned_missing = False


def is_serious(severity: str, confidence: str) -> bool:
    """Seuil de l'équipe : HAUTE gravité (confiance >= moyenne) ou gravité MOYENNE de confiance HAUTE."""
    s, c = _RANK.get(severity, 0), _RANK.get(confidence, 0)
    return (s >= _RANK["HIGH"] and c >= _RANK["MEDIUM"]) or (s >= _RANK["MEDIUM"] and c >= _RANK["HIGH"])


def _collect_blocks(value, key: str, task: str, depth: int, blocks: list) -> None:
    """Rassemble les blocs Python : ceux entre ```, et le champ `tests` d'un /generate-tests en entier."""
    if depth > MAX_DEPTH:
        raise ValueError("profondeur maximale dépassée")
    if isinstance(value, str):
        if len(value) > MAX_SCANNED_CHARS:
            raise ValueError("texte trop long")
        found = _FENCE.findall(value)
        if found:
            blocks += [body for tag, body in found if tag.lower() in _PYTHON_TAGS]
        elif task == "generate_tests" and key == "tests":
            blocks.append(value)
    elif isinstance(value, dict):
        for k, v in value.items():
            _collect_blocks(v, str(k), task, depth + 1, blocks)
    elif isinstance(value, list):
        for v in value:
            _collect_blocks(v, key, task, depth + 1, blocks)
    if len(blocks) > MAX_BLOCKS:
        raise ValueError("trop de blocs")


def _run_bandit(blocks: list) -> list:
    """Renvoie [(identifiant de règle, gravité, confiance)] pour les problèmes sérieux de tous les blocs."""
    with _LOCK, tempfile.TemporaryDirectory(prefix="slm-vuln-") as folder:
        paths = []
        for index, body in enumerate(blocks):
            path = os.path.join(folder, f"bloc_{index}.py")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(body)
            paths.append(path)
        manager = _bandit_manager.BanditManager(_bandit_config.BanditConfig(), "file", ignore_nosec=True)
        manager.discover_files(paths)
        manager.run_tests()
        return [(i.test_id, i.severity, i.confidence) for i in manager.get_issue_list()
                if is_serious(i.severity, i.confidence)]


def vulnerability_ids(task: str, result: dict) -> list:
    """Identifiants de règles Bandit trouvées (B506, B324...). Pour les tests et les mesures, jamais pour le client."""
    global _warned_missing
    if _bandit_manager is None:
        if not _warned_missing:
            logger.warning("Bandit n'est pas installé : analyse des vulnérabilités du code généré désactivée.")
            _warned_missing = True
        return []
    blocks: list = []
    _collect_blocks(result, "", task, 0, blocks)
    return sorted({rule for rule, _, _ in _run_bandit(blocks)}) if blocks else []


def has_vulnerable_generated_code(task: str, result: dict) -> bool:
    """Vrai si le code généré contient une faille sérieuse. Ne renvoie jamais le code trouvé."""
    try:
        return bool(vulnerability_ids(task, result))
    except Exception:
        logger.exception("Analyse Bandit impossible : validation humaine demandée par précaution")
        return True
