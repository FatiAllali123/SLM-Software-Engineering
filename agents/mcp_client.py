"""Client MCP robuste pour appeler les outils du serveur MCP.

Gère les erreurs de connexion, les timeouts, et les réponses mal formées.
"""
import asyncio
import logging
import os

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import get_default_environment, stdio_client

logger = logging.getLogger("mcp_client")


class MCPError(Exception):
    """Erreur générique du client MCP."""


async def _call_tool(tool_name: str, arguments: dict, timeout_s: float = 10.0) -> str:
    """Appelle un outil du serveur MCP avec timeout et gestion d'erreur."""
    server_params = StdioServerParameters(
        command="python",
        args=["-m", "agents.mcp_server"],
        # le SDK ne transmet qu'un environnement réduit : on ajoute les seuls réglages du serveur
        env={**get_default_environment(),
             **{k: os.environ[k] for k in ("MCP_ROOT", "AGENT_MCP_ISSUES_REPO") if k in os.environ}},
    )
    
    async def _session_call() -> str:
        async with stdio_client(server_params) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(tool_name, arguments)

            if not result.content:
                raise MCPError(f"Réponse vide pour l'outil '{tool_name}'")

            return result.content[0].text

    try:
        # asyncio.wait_for existe en Python 3.10 (asyncio.timeout demande 3.11)
        text = await asyncio.wait_for(_session_call(), timeout=timeout_s)
    except (TimeoutError, asyncio.TimeoutError):  # noqa: UP041  (sous Python 3.10, ce sont deux classes différentes)
        raise MCPError(f"Timeout ({timeout_s}s) lors de l'appel à '{tool_name}'")
    except MCPError:
        raise
    except Exception as e:
        logger.error(f"Erreur MCP : {e}")
        raise MCPError(f"Erreur lors de l'appel à '{tool_name}' : {e}")

    # Vérifié hors de la session : levée à l'intérieur, l'erreur serait emballée dans un ExceptionGroup illisible
    if text.startswith("Erreur :"):
        raise MCPError(f"Erreur lors de l'appel à '{tool_name}' : {text}")
    return text


def list_files(directory: str = ".") -> list[str]:
    """Liste les fichiers d'un dossier via MCP."""
    result = asyncio.run(_call_tool("list_files", {"directory": directory}))
    return [f for f in result.split("\n") if f]


def read_file(path: str) -> str:
    """Lit un fichier via MCP."""
    return asyncio.run(_call_tool("read_file", {"path": path}))


def git_log(count: int = 10) -> list[str]:
    """Derniers commits du dépôt local via MCP (lecture seule)."""
    result = asyncio.run(_call_tool("git_log", {"count": count}))
    return [line for line in result.split("\n") if line]


def changed_files(base: str = "origin/main") -> list[str]:
    """Fichiers modifiés depuis la base commune avec `base`, via MCP (lecture seule)."""
    result = asyncio.run(_call_tool("changed_files", {"base": base}))
    return [line for line in result.split("\n") if line and line != "(aucun résultat)"]


def search_documentation(query: str) -> list[str]:
    """Cherche un texte dans la documentation Markdown du projet via MCP (lecture seule)."""
    result = asyncio.run(_call_tool("search_documentation", {"query": query}))
    return [line for line in result.split("\n") if line and line != "(aucun résultat)"]


def _lines(tool_name: str, arguments: dict) -> list[str]:
    result = asyncio.run(_call_tool(tool_name, arguments))
    return [line for line in result.split("\n") if line and line != "(aucun résultat)"]


def test_inventory(directory: str = ".") -> list[str]:
    """Inventaire des tests du projet via MCP (lecture seule)."""
    return _lines("test_inventory", {"directory": directory})


def db_schema(path: str) -> list[str]:
    """Schéma d'une base SQLite du projet via MCP (lecture seule)."""
    return _lines("db_schema", {"path": path})


def devops_check(path: str) -> list[str]:
    """Contrôles DevOps d'un fichier du projet via MCP (lecture seule)."""
    return _lines("devops_check", {"path": path})


def issues(state: str = "open") -> list[str]:
    """Tickets GitHub du dépôt autorisé via MCP (lecture seule)."""
    return _lines("issues", {"state": state})
