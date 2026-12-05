"""Analyse de dépôt via MCP.

Ce module utilise le serveur MCP pour lister et lire les fichiers d'un dépôt,
puis appelle l'agent d'analyse sur chaque fichier Python.
"""
import logging

from .analysis import run_analysis
from .llm_protocol import LLMClient
from .mcp_client import MCPError, list_files, read_file

logger = logging.getLogger("repo_analyzer")


def analyze_repository(directory: str, llm: LLMClient, max_files: int = 10) -> dict:
    """Analyse un dépôt en utilisant MCP pour lire les fichiers."""
    results = []
    errors = []
    
    try:
        files = list_files(directory)
        py_files = [f for f in files if f.endswith(".py")][:max_files]
    except MCPError as e:
        return {"error": f"Impossible de lister les fichiers : {e}"}
    
    if not py_files:
        return {"error": "Aucun fichier Python trouvé dans le dossier."}
    
    for file_name in py_files:
        path = f"{directory}/{file_name}" if directory != "." else file_name
        try:
            content = read_file(path)
            analysis = run_analysis(content, llm)
            results.append({
                "file": file_name,
                "status": analysis.status,
                "issues_count": len(analysis.issues) if hasattr(analysis, 'issues') else 0,
                "summary": analysis.result[:200]
            })
        except MCPError as e:
            errors.append({"file": file_name, "error": str(e)})
            logger.warning(f"Erreur sur {file_name} : {e}")
    
    return {
        "files_analyzed": len(results),
        "results": results,
        "errors": errors
    }