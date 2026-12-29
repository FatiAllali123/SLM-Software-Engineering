"""Serveur MCP (Model Context Protocol) pour les agents.

Expose cinq outils en LECTURE SEULE, limités au dossier du projet : lecture de fichiers, listage, historique git,
fichiers modifiés depuis une base, recherche dans la documentation. Rien n'est écrit, rien n'est exécuté, aucun accès réseau.
La logique de sécurité est dans safe_fs.py et repo_info.py (testées sans avoir besoin du paquet mcp).
Lancer :  python -m agents.mcp_server   (depuis la racine du dépôt)
"""
from typing import Annotated

from mcp.server.fastmcp import FastMCP

from .repo_info import changed_since, recent_commits, search_docs
from .safe_fs import AccessDenied, safe_list_files, safe_read_file

mcp = FastMCP("AgentTools")


def _guarded(function, argument) -> str:
    """Appelle une fonction de repo_info ; toute erreur devient un message générique, sans détail technique."""
    try:
        return function(argument) or "(aucun résultat)"
    except AccessDenied:
        return "Erreur : accès refusé."
    except FileNotFoundError:
        return "Erreur : information introuvable."
    except OSError:
        return "Erreur : lecture impossible."


@mcp.tool()
def read_file(path: Annotated[str, "Chemin RELATIF du fichier à lire"]) -> str:
    """Lit un fichier du projet (lecture seule ; fichiers sensibles exclus ; secrets masqués)."""
    try:
        return safe_read_file(path)
    except AccessDenied:
        return "Erreur : accès refusé."
    except FileNotFoundError:
        return "Erreur : fichier introuvable."
    except OSError:
        return "Erreur : lecture impossible."


@mcp.tool()
def list_files(directory: Annotated[str, "Dossier RELATIF à lister"] = ".") -> str:
    """Liste les fichiers d'un dossier du projet (lecture seule ; fichiers sensibles masqués)."""
    try:
        return safe_list_files(directory)
    except AccessDenied:
        return "Erreur : accès refusé."
    except FileNotFoundError:
        return "Erreur : dossier introuvable."
    except OSError:
        return "Erreur : lecture impossible."


@mcp.tool()
def git_log(count: Annotated[int, "Nombre de commits (1 à 30)"] = 10) -> str:
    """Derniers commits du dépôt local (lecture seule) : empreinte | date | auteur | titre."""
    return _guarded(recent_commits, count)


@mcp.tool()
def changed_files(base: Annotated[str, "Branche ou commit de base, par exemple origin/main"] = "origin/main") -> str:
    """Fichiers ajoutés ou modifiés depuis la base commune avec `base` (lecture seule ; noms seulement)."""
    return _guarded(changed_since, base)


@mcp.tool()
def search_documentation(query: Annotated[str, "Texte à chercher (2 à 100 caractères, sans casse)"]) -> str:
    """Cherche un texte dans les fichiers Markdown du projet (lecture seule ; secrets masqués)."""
    return _guarded(search_docs, query)


if __name__ == "__main__":
    mcp.run()
