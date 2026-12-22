import os

import pytest

from agents import safe_fs
from agents.safe_fs import AccessDenied, safe_list_files, safe_read_file

FAKE_KEY = "sk-" + "abcdefghij" * 3          # faux secret fabriqué à l'exécution


@pytest.fixture()
def root(tmp_path):
    (tmp_path / "notes.md").write_text("bonjour", encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.py").write_text("print('ok')\n", encoding="utf-8")
    (tmp_path / ".env").write_text("API_KEY = 'abc'\n", encoding="utf-8")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("[remote]", encoding="utf-8")
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "audit.json").write_text("{}", encoding="utf-8")
    (tmp_path / "cle.pem").write_text("secret", encoding="utf-8")
    (tmp_path / "binaire.bin").write_bytes(b"\x00\x01")
    (tmp_path / "gros.txt").write_text("a" * (safe_fs.MAX_BYTES + 1), encoding="utf-8")
    return tmp_path


def test_reads_allowed_files(root):
    assert safe_read_file("notes.md", root) == "bonjour"
    assert safe_read_file("src/app.py", root).startswith("print")


@pytest.mark.parametrize("path", [
    "../secret.txt", "src/../../secret.txt", "..\\secret.txt",
    "/etc/passwd", "\\Windows\\win.ini", "\\\\serveur\\partage\\x.txt",
    "C:\\Windows\\win.ini", "C:/Windows/win.ini", "C:win.ini", "c:\\users\\x\\.ssh\\id_rsa",
    "~/notes.md", "", "a\x00b.md",
])
def test_paths_outside_the_project_are_refused(root, path):
    with pytest.raises(AccessDenied):
        safe_read_file(path, root)


@pytest.mark.parametrize("path", [".env", ".git/config", "data/audit.json", "cle.pem", "binaire.bin"])
def test_sensitive_files_and_unknown_extensions_are_refused(root, path):
    with pytest.raises(AccessDenied):
        safe_read_file(path, root)


def test_symlink_pointing_outside_is_refused(root, tmp_path_factory):
    outside = tmp_path_factory.mktemp("dehors")
    (outside / "secret.txt").write_text("hors du projet", encoding="utf-8")
    try:
        os.symlink(outside / "secret.txt", root / "lien.txt")
    except (OSError, NotImplementedError):
        pytest.skip("liens symboliques non disponibles ici")
    with pytest.raises(AccessDenied):
        safe_read_file("lien.txt", root)


def test_file_too_large_is_refused(root):
    with pytest.raises(AccessDenied):
        safe_read_file("gros.txt", root)


def test_missing_file(root):
    with pytest.raises(FileNotFoundError):
        safe_read_file("absent.md", root)


def test_secrets_are_masked_in_what_is_returned(root):
    (root / "config.py").write_text(f'KEY = "x"\nOPENAI = "{FAKE_KEY}"\npassword = "hunter2-demo"\n', encoding="utf-8")
    text = safe_read_file("config.py", root)
    assert FAKE_KEY not in text and "hunter2-demo" not in text
    assert "[SECRET" in text


def test_denial_message_never_contains_the_requested_path(root):
    with pytest.raises(AccessDenied) as error:
        safe_read_file("C:\\Users\\fatima\\.ssh\\id_rsa", root)
    assert "fatima" not in str(error.value) and ".ssh" not in str(error.value)


def test_list_files_hides_sensitive_entries(root):
    names = safe_list_files(".", root).split("\n")
    assert "notes.md" in names and "src/" in names
    for hidden in (".env", ".git/", "data/", ".git", "data"):
        assert hidden not in names


def test_list_files_refuses_outside_and_sensitive_directories(root):
    for directory in ("..", "/", "C:\\", ".git", "data"):
        with pytest.raises(AccessDenied):
            safe_list_files(directory, root)


def test_list_files_is_capped(root):
    many = root / "beaucoup"
    many.mkdir()
    for i in range(safe_fs.MAX_ENTRIES + 50):
        (many / f"f{i:04d}.md").write_text("x", encoding="utf-8")
    assert len(safe_list_files("beaucoup", root).split("\n")) == safe_fs.MAX_ENTRIES


def test_dockerfile_is_readable_and_its_secrets_are_masked(root):
    (root / "Dockerfile").write_text("FROM python:3.11-slim\nENV API_KEY=abcdef1234567890abcdef\n", encoding="utf-8")
    text = safe_read_file("Dockerfile", root)
    assert "FROM python:3.11-slim" in text
    assert "abcdef1234567890abcdef" not in text


def test_files_that_only_look_like_a_dockerfile_are_refused(root):
    (root / "Dockerfile.exe").write_bytes(b"MZ")
    with pytest.raises(AccessDenied):
        safe_read_file("Dockerfile.exe", root)


@pytest.mark.parametrize("name", ["Dockerfile.dev", "Dockerfile.prod", "MonDockerfile", "Dockerfile2"])
def test_only_the_exact_dockerfile_name_is_allowed(root, name):
    (root / name).write_text("FROM python:3.11-slim\n", encoding="utf-8")
    with pytest.raises(AccessDenied):
        safe_read_file(name, root)


def test_dockerfile_is_listed_and_the_exact_name_is_case_insensitive(root):
    (root / "Dockerfile").write_text("FROM python:3.11-slim\n", encoding="utf-8")
    assert "Dockerfile" in safe_list_files(".", root).split("\n")
    (root / "src" / "dockerfile").write_text("FROM python:3.11-slim\n", encoding="utf-8")
    assert safe_read_file("src/dockerfile", root).startswith("FROM")
