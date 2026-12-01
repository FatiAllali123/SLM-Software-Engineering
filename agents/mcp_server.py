"""Serveur MCP (Model Context Protocol) pour les agents.

Expose des outils sécurisés en lecture seule (lecture de fichiers, listage)
que les agents peuvent appeler via le protocole MCP.
"""
import os
from typing import Annotated

from mcp.server.fastmcp import FastMCP

# On crée le serveur MCP avec un nom
mcp = FastMCP("AgentTools")


@mcp.tool()
def read_file(path: Annotated[str, "Chemin du fichier à lire"]) -> str:
    """Lit le contenu d'un fichier en toute sécurité (lecture seule)."""
    # Sécurité : on interdit la lecture en dehors du dossier du projet
    if ".." in path or path.startswith(("/", "\\")):
        return "Erreur : Accès refusé (tentative de sortie du dossier)."

    if not os.path.exists(path):
        return f"Erreur : Le fichier '{path}' n'existe pas."

    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        return f"Erreur de lecture : {e!s}"


@mcp.tool()
def list_files(directory: Annotated[str, "Dossier à lister"] = ".") -> str:
    """Liste les fichiers d'un dossier (lecture seule)."""
    if ".." in directory or directory.startswith(("/", "\\")):
        return "Erreur : Accès refusé."

    try:
        files = os.listdir(directory)
        return "\n".join(files)
    except Exception as e:
        return f"Erreur : {e!s}"


if __name__ == "__main__":
    # Lance le serveur MCP
    mcp.run()