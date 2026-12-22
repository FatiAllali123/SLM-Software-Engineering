"""Tests d'intégration pour l'analyse de dépôt via MCP."""
import os

import pytest

from .llm_client_stub import LLMClientStub
from .mcp_client import MCPError, list_files, read_file
from .repo_analyzer import analyze_repository


def test_mcp_client_list_files():
    """Vérifie que le client MCP peut lister les fichiers."""
    files = list_files(".")
    # MCP renvoie "agents/" pour les dossiers, donc on vérifie avec le slash
    assert "agents/" in files or ".gitignore" in files


def test_mcp_client_read_file():
    """Vérifie que le client MCP peut lire un fichier."""
    test_file = "test_mcp_integration_temp.txt"
    with open(test_file, "w", encoding="utf-8") as f:
        f.write("Contenu via MCP")
    
    try:
        content = read_file(test_file)
        assert "Contenu via MCP" in content
    finally:
        os.remove(test_file)


def test_mcp_client_security():
    """Vérifie que le client MCP bloque les accès interdits."""
    with pytest.raises(MCPError):
        read_file("../secret.txt")


def test_analyze_repository(tmp_path):
    """Vérifie que l'analyse de dépôt fonctionne avec MCP."""
    # Créer un faux dépôt DANS la racine du projet (pour que MCP y ait accès)
    test_dir = "test_repo_temp"
    os.makedirs(test_dir, exist_ok=True)
    (tmp_path / "test_file.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    # On copie le fichier dans le dossier du projet
    import shutil
    shutil.copy(tmp_path / "test_file.py", f"{test_dir}/test_file.py")
    
    try:
        llm = LLMClientStub()
        result = analyze_repository(test_dir, llm)
        
        assert "files_analyzed" in result
        assert result["files_analyzed"] >= 1
    finally:
        # Nettoyage
        shutil.rmtree(test_dir)