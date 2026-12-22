"""Serveur MCP (Model Context Protocol) pour les agents.

Expose deux outils en LECTURE SEULE (lecture de fichiers, listage) limités au dossier du projet.
La logique de sécurité est dans safe_fs.py (testée sans avoir besoin du paquet mcp).
Lancer :  python -m agents.mcp_server   (depuis la racine du dépôt)
"""
from typing import Annotated

from mcp.server.fastmcp import FastMCP

from .safe_fs import AccessDenied, safe_list_files, safe_read_file

mcp = FastMCP("AgentTools")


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


if __name__ == "__main__":
    mcp.run()
