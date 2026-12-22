"""Analyse de dépôt via MCP : lit les fichiers par le serveur MCP puis passe chacun dans le pipeline.

Chaque fichier passe par les mêmes protections qu'une requête normale (filtre d'injection,
masquage des secrets). Un fichier refusé est listé dans `errors`, il n'arrête pas l'analyse.
"""
import logging
import re

from .exceptions import AgentInvalidInputError
from .injection_filter import PromptInjectionError
from .llm_protocol import LLMClient
from .mcp_client import MCPError, list_files, read_file
from .pipeline import run_pipeline

logger = logging.getLogger("repo_analyzer")


REQUIREMENTS_NAME = re.compile(r"^requirements[\w.\-]*\.txt$", re.IGNORECASE)
DOCKERFILE_NAME = re.compile(r"^dockerfile$", re.IGNORECASE)  # nom exact, comme dans safe_fs.ALLOWED_NAMES
WORKFLOWS_DIR = ".github/workflows"
SEVERITY_ORDER = {"ok": 0, "warnings": 1, "blocking": 2}


def _devops_candidates(directory: str) -> tuple[list[str], list[dict]]:
    """Fichiers DevOps lisibles par le serveur MCP dans `directory` : Dockerfile, requirements*.txt et, à la racine, les workflows.

    Le serveur MCP n'autorise que certaines extensions et le nom exact « Dockerfile » (safe_fs.py) : un fichier
    « Dockerfile.dev » est refusé et n'est donc pas lu."""
    paths, errors = [], []
    try:
        names = list_files(directory)
    except MCPError as e:
        return [], [{"file": directory, "error": f"Impossible de lister les fichiers : {e}"}]
    prefix = "" if directory == "." else f"{directory}/"
    paths += [f"{prefix}{n}" for n in names if REQUIREMENTS_NAME.match(n) or DOCKERFILE_NAME.match(n)]
    if directory == ".":
        try:
            workflows = list_files(WORKFLOWS_DIR)
        except MCPError:
            workflows = []  # pas de dossier de workflows : ce n'est pas une erreur
        paths += [f"{WORKFLOWS_DIR}/{n}" for n in workflows if n.lower().endswith((".yml", ".yaml"))]
    return paths, errors


def analyze_devops_files(llm: LLMClient, directories: tuple[str, ...] = (".",), max_files: int = 10) -> dict:
    """Analyse DevOps du dépôt : Dockerfile et requirements*.txt des dossiers demandés, workflows GitHub Actions.

    Lecture seule par MCP, puis chaque fichier passe par le pipeline (filtre d'injection, masquage des secrets,
    liste blanche d'outils). Un fichier refusé est listé dans `errors`, il n'arrête pas l'analyse."""
    paths, errors = [], []
    for directory in directories:
        found, problems = _devops_candidates(directory)
        paths += found
        errors += problems
    paths = paths[:max_files]
    if not paths and not errors:
        return {"error": "Aucun fichier DevOps (requirements*.txt, workflow GitHub Actions) trouvé."}

    results, reasons = [], set()
    for path in paths:
        try:
            outcome = run_pipeline("devops", read_file(path), "devops", "single_agent", llm)
        except MCPError as e:
            errors.append({"file": path, "error": str(e)})
        except PromptInjectionError:
            errors.append({"file": path, "error": "fichier refusé : injection de prompt détectée"})
            logger.warning("Injection détectée dans %s", path)
        except AgentInvalidInputError as e:
            errors.append({"file": path, "error": str(e)})
        else:
            analysis = outcome["result"]
            reasons.update(outcome["approval_reasons"])
            results.append({
                "file": path, "kind": analysis["kind"], "verdict": analysis["verdict"],
                "findings_count": len(analysis["findings"]), "findings": analysis["findings"],
                "deployment_readiness": analysis["deployment_readiness"],
                "summary": analysis["summary"][:200],
            })
    worst = max((r["verdict"] for r in results), key=SEVERITY_ORDER.get, default="ok")
    return {
        "files_analyzed": len(results),
        "findings_total": sum(r["findings_count"] for r in results),
        "verdict": worst,
        "ready": all(r["deployment_readiness"]["ready"] for r in results) if results else False,
        "needs_approval": bool(reasons),
        "approval_reasons": sorted(reasons),
        "results": results,
        "errors": errors,
    }


def analyze_repository(directory: str, llm: LLMClient, max_files: int = 10) -> dict:
    """Analyse au plus `max_files` fichiers Python d'un dossier du dépôt."""
    try:
        py_files = [f for f in list_files(directory) if f.endswith(".py")][:max_files]
    except MCPError as e:
        return {"error": f"Impossible de lister les fichiers : {e}"}
    if not py_files:
        return {"error": "Aucun fichier Python trouvé dans le dossier."}

    results, errors = [], []
    for file_name in py_files:
        path = file_name if directory == "." else f"{directory}/{file_name}"
        try:
            outcome = run_pipeline("analyze", read_file(path), "python", "single_agent", llm)
        except MCPError as e:
            errors.append({"file": file_name, "error": str(e)})
        except PromptInjectionError:
            errors.append({"file": file_name, "error": "fichier refusé : injection de prompt détectée"})
            logger.warning("Injection détectée dans %s", file_name)
        except AgentInvalidInputError as e:
            errors.append({"file": file_name, "error": str(e)})
        else:
            analysis = outcome["result"]
            results.append({
                "file": file_name,
                "status": "ok",
                "issues_count": len(analysis["issues"]),
                "summary": analysis["summary"][:200],
            })
    return {
        "files_analyzed": len(results),
        "issues_total": sum(r["issues_count"] for r in results),
        "results": results,
        "errors": errors,
    }
