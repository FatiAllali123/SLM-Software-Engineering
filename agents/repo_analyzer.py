"""Analyse de dépôt via MCP : lit les fichiers par le serveur MCP puis passe chacun dans le pipeline.

Chaque fichier passe par les mêmes protections qu'une requête normale (filtre d'injection,
masquage des secrets). Un fichier refusé est listé dans `errors`, il n'arrête pas l'analyse.
"""
import logging

from .exceptions import AgentInvalidInputError
from .injection_filter import PromptInjectionError
from .llm_protocol import LLMClient
from .mcp_client import MCPError, list_files, read_file
from .pipeline import run_pipeline

logger = logging.getLogger("repo_analyzer")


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
