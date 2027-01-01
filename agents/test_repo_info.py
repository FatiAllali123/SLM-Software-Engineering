"""Outils MCP d'information sur le dépôt : lecture seule, limités au projet, secrets masqués."""
import subprocess
from pathlib import Path

import pytest

from .mcp_client import MCPError, changed_files, git_log, search_documentation
from .repo_info import MAX_COMMITS, MAX_MATCHES, changed_since, recent_commits, search_docs
from .safe_fs import AccessDenied, mask_free_text, safe_read_file

SECRET = "abcdef1234567890abcdef"


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=Testeur", "-c", "commit.gpgsign=false", *args],
                   cwd=repo, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "README.md").write_text("# Projet\nLe filtre d'injection est a deux niveaux.\n", encoding="utf-8")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "premier commit")
    git(tmp_path, "checkout", "-q", "-b", "feature")
    (tmp_path / "nouveau.py").write_text("x = 1\n", encoding="utf-8")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", f"ajout, API_KEY={SECRET}")
    return tmp_path


def test_recent_commits_lists_hash_date_author_subject_and_masks_secrets(repo):
    out = recent_commits(5, repo)
    lines = out.splitlines()
    assert len(lines) == 2 and "premier commit" in lines[1] and "Testeur" in lines[0]
    assert SECRET not in out


def test_recent_commits_count_is_clamped_and_must_be_an_int(repo):
    assert len(recent_commits(0, repo).splitlines()) == 1
    assert len(recent_commits(10_000, repo).splitlines()) <= MAX_COMMITS
    for bad in ("5", None, True, 2.5):
        with pytest.raises(AccessDenied):
            recent_commits(bad, repo)


def test_changed_since_lists_only_changed_files(repo):
    assert changed_since("main", repo) == "nouveau.py"


def test_changed_since_rejects_option_like_and_odd_references(repo):
    for bad in ("--output=/tmp/x", "-p", "main; rm -rf /", "a b", "", "x" * 101, None):
        with pytest.raises(AccessDenied):
            changed_since(bad, repo)


def test_unknown_reference_is_a_generic_not_found(repo):
    with pytest.raises(FileNotFoundError):
        changed_since("origin/inexistante", repo)


def test_outside_a_git_repository_is_a_generic_not_found(tmp_path):
    with pytest.raises(FileNotFoundError):
        recent_commits(3, tmp_path)


def test_search_docs_finds_lines_case_insensitively_with_file_and_line(repo):
    assert search_docs("INJECTION", repo) == "README.md:2: Le filtre d'injection est a deux niveaux."
    assert search_docs("absent du tout", repo) == ""


def test_search_docs_is_not_a_regex_and_validates_the_query(repo):
    assert search_docs(".*", repo) == ""
    for bad in ("", "a", "x" * 101, "a\x00b", None, 5):
        with pytest.raises(AccessDenied):
            search_docs(bad, repo)


def test_search_docs_masks_secrets_skips_blocked_folders_and_caps_results(repo):
    (repo / "docs").mkdir()
    (repo / "docs" / "notes.md").write_text(f"API_KEY = '{SECRET}'\n" + "mot-cle\n" * 50, encoding="utf-8")
    (repo / "node_modules").mkdir()
    (repo / "node_modules" / "x.md").write_text("mot-cle caché\n", encoding="utf-8")
    out = search_docs("API_KEY", repo)
    assert SECRET not in out and "docs/notes.md:1" in out
    many = search_docs("mot-cle", repo).splitlines()
    assert len(many) == MAX_MATCHES and all("node_modules" not in line for line in many)


def test_search_docs_ignores_symbolic_links_to_outside_files(repo, tmp_path_factory):
    outside = tmp_path_factory.mktemp("dehors") / "secret.md"
    outside.write_text("mot-secret-externe\n", encoding="utf-8")
    try:
        (repo / "lien.md").symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("liens symboliques indisponibles")
    assert search_docs("mot-secret-externe", repo) == ""


# ---- de bout en bout, à travers le vrai serveur MCP, sur le dépôt courant (lecture seule)
def test_mcp_search_documentation_round_trip():
    assert any("agents" in line.lower() for line in search_documentation("agents"))


def test_mcp_rejects_a_bad_query_with_a_generic_error():
    with pytest.raises(MCPError) as error:
        search_documentation("a")
    assert "search_documentation" in str(error.value) and "Traceback" not in str(error.value)


def test_mcp_git_log_and_changed_files_never_crash():
    try:
        assert isinstance(git_log(3), list)
        assert isinstance(changed_files("HEAD"), list)
    except MCPError as exc:  # pas de dépôt git (archive téléchargée) : message générique attendu
        assert "introuvable" in str(exc)


# ---- secrets au milieu d'une phrase
def test_free_text_masking_catches_mid_sentence_secrets_but_not_ordinary_words():
    assert SECRET not in mask_free_text(f"voici ma clé : API_KEY={SECRET}, merci")
    assert SECRET not in mask_free_text(f"Le token: {SECRET} expire demain")
    assert SECRET not in mask_free_text(f"password = '{SECRET}' (exemple)")
    ordinary = "Le token est renouvelé chaque jour, max_tokens=512 et api_key=api_key."
    assert mask_free_text(ordinary) == ordinary


def test_read_file_masks_mid_line_secrets_in_prose_files_only(tmp_path):
    (tmp_path / "notes.md").write_text(f"Pour tester, mettre API_KEY={SECRET} puis relancer.\n", encoding="utf-8")
    (tmp_path / "code.py").write_text("x = 1  # voir API_KEY=nombre_1234567890\n", encoding="utf-8")
    assert SECRET not in safe_read_file("notes.md", tmp_path)
    assert safe_read_file("code.py", tmp_path) == "x = 1  # voir API_KEY=nombre_1234567890\n"


def test_search_docs_masks_before_truncating_so_no_partial_secret_leaks(repo):
    (repo / "long.md").write_text("mot-long " + "x" * 140 + f" API_KEY={SECRET}\n", encoding="utf-8")
    out = search_docs("mot-long", repo)
    assert SECRET[:8] not in out and len(out.split(": ", 1)[1]) <= 160
