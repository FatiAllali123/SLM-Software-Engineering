from mcp.server.fastmcp import FastMCP
import os

# On crée le serveur MCP
mcp = FastMCP("AgentTools")

@mcp.tool()
def read_file(path: str) -> str:
    """Lit le contenu d'un fichier en toute sécurité (lecture seule)."""
    # Sécurité : on interdit la lecture en dehors du dossier du projet
    if ".." in path or path.startswith("/") or path.startswith("\\"):
        return "Erreur : Accès refusé (tentative de sortie du dossier)."
    
    if not os.path.exists(path):
        return f"Erreur : Le fichier '{path}' n'existe pas."
    
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        return f"Erreur de lecture : {str(e)}"

@mcp.tool()
def list_files(directory: str = ".") -> str:
    """Liste les fichiers d'un dossier (lecture seule)."""
    if ".." in directory or directory.startswith("/") or directory.startswith("\\"):
        return "Erreur : Accès refusé."
    
    try:
        files = os.listdir(directory)
        return "\n".join(files)
    except Exception as e:
        return f"Erreur : {str(e)}"

if __name__ == "__main__":
    # Lance le serveur MCP
    mcp.run()