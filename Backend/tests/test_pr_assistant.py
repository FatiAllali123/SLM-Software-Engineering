"""Assistant de pull request (Backend/ci/pr_assistant.py) et son workflow GitHub Actions."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from Backend.ci import pr_assistant as pa

ROOT = Path(__file__).resolve().parents[2]


def fake_secret() -> str:
    return "sk-" + "ab12cd34ef56" * 4          # construit à l'exécution : aucun faux secret écrit dans le fichier


def write(root: Path, name: str, text: str) -> str:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return name


def analyze(tmp_path, files: dict):
    names = [write(tmp_path, n, t) for n, t in files.items()]
    return pa.analyze_files(tmp_path, names)


# ---------- types de fichiers ----------
@pytest.mark.parametrize("path,kind", [
    ("Dockerfile", "dockerfile"), ("Backend/sandbox_image/Dockerfile", "dockerfile"), ("api.Dockerfile", "dockerfile"),
    (".github/workflows/ci.yml", "workflow"), (".github/workflows/x.yaml", "workflow"),
    ("requirements.txt", "requirements"), ("models/requirements-dev.txt", "requirements"),
    ("a/b.py", "python"), ("README.md", "text"), ("logo.png", "other"), ("model.safetensors", "other"),
])
def test_kind_of(path, kind):
    assert pa.kind_of(path) == kind


# ---------- règles DevOps et qualité ----------
def test_dockerfile_findings_and_deployment_help(tmp_path):
    report = analyze(tmp_path, {"Dockerfile": "FROM python:latest\nUSER root\nCMD [\"python\"]\n"})
    assert {f.rule for f in report.findings} >= {"DF001", "DF002"}
    assert report.readiness["Dockerfile"]["next_steps"]
    assert "Aide au déploiement" in pa.render(report)


def test_clean_workflow_has_no_serious_problem(tmp_path):
    workflow = ("name: x\non: push\npermissions:\n  contents: read\njobs:\n  a:\n    runs-on: ubuntu-24.04\n"
                "    timeout-minutes: 5\n    steps:\n      - run: echo ok\n")
    report = analyze(tmp_path, {".github/workflows/x.yml": workflow})
    assert report.count("high") == 0


def test_python_complexity_eval_and_missing_docstrings(tmp_path):
    branches = "\n".join(f"    if x == {i}:\n        return {i}" for i in range(12))
    code = f"def big(x):\n{branches}\n    return eval(str(x))\n\n\nclass Open:\n    pass\n"
    report = analyze(tmp_path, {"app.py": code})
    messages = " ".join(f.message for f in report.findings)
    assert "eval" in messages and "complexité" in messages
    assert report.complexity["app.py"][0] > 10
    assert {"big", "Open"} <= set(report.doc_gaps["app.py"])


def test_invalid_python_is_reported_not_crashing(tmp_path):
    report = analyze(tmp_path, {"broken.py": "def (:\n"})
    assert [f.rule for f in report.findings] == ["PY000"]


# ---------- secrets ----------
def test_secret_is_found_with_file_and_line_but_never_the_value(tmp_path):
    secret = fake_secret()
    report = analyze(tmp_path, {"config.txt": f"a = 1\nTOKEN = '{secret}'\n"})
    hits = [f for f in report.findings if f.rule == "SECRET"]
    assert hits and hits[0].line == 2 and hits[0].severity == "high"
    markdown = pa.render(report)
    assert secret not in markdown and secret not in repr(report)


def test_secret_in_a_test_file_is_only_medium_and_docstring_hints_are_dropped(tmp_path):
    report = analyze(tmp_path, {"Backend/tests/test_x.py": f"KEY = '{fake_secret()}'\n\n\ndef test_a():\n    pass\n"})
    assert report.count("high") == 0
    assert any(f.rule == "SECRET-TEST" and f.severity == "medium" for f in report.findings)
    assert not any("docstring" in f.message for f in report.findings)


# ---------- sûreté du script ----------
def test_symlink_missing_file_and_big_file_are_skipped(tmp_path):
    write(tmp_path, "real.py", "x = 1\n")
    try:
        (tmp_path / "link.py").symlink_to(tmp_path / "real.py")
    except OSError:      # Windows sans droit administrateur : impossible de créer un lien symbolique
        pytest.skip("création de liens symboliques non autorisée sur ce poste")
    write(tmp_path, "big.py", "x = 1\n" + "#" * (pa.MAX_FILE_BYTES + 10))
    report = pa.analyze_files(tmp_path, ["link.py", "gone.py", "big.py"])
    reasons = dict(report.skipped)
    assert reasons["link.py"] == "lien symbolique ignoré"
    assert reasons["gone.py"] == "fichier absent" and reasons["big.py"] == "fichier trop gros"
    assert report.files == []


def test_path_outside_the_repository_is_refused(tmp_path):
    outside = tmp_path / "outside.py"
    outside.write_text("x = 1\n", encoding="utf-8")
    root = tmp_path / "repo"
    root.mkdir()
    report = pa.analyze_files(root, ["../outside.py"])
    assert dict(report.skipped)["../outside.py"] == "hors du dépôt"


def test_hostile_file_names_cannot_inject_markdown_or_html(tmp_path):
    evil = "a|b<img src=x onerror=1>`x.py"
    assert re.fullmatch(r"[A-Za-z0-9_./\- ?]*", pa.safe_path(evil))
    report = pa.Report(files=[(pa.safe_path(evil), "python", 0)],
                       findings=[pa.Finding(pa.safe_path(evil), 1, "low", "X", "message <b>gras</b> | colonne\nligne")])
    markdown = pa.render(report)
    assert "<img" not in markdown and "<b>" not in markdown and "message &lt;b&gt;" in markdown


def test_only_200_files_are_analyzed(tmp_path):
    names = [write(tmp_path, f"f{i}.txt", "x\n") for i in range(205)]
    report = pa.analyze_files(tmp_path, names)
    assert len(report.files) == 200 and any("au-delà" in r for _, r in report.skipped)


def test_report_lists_at_most_30_problems(tmp_path):
    code = "\n".join(f"def f{i}():\n    pass\n" for i in range(50))
    report = analyze(tmp_path, {"many.py": code})
    assert "non listé" in pa.render(report)


def test_markdown_starts_with_the_marker_used_to_update_the_comment(tmp_path):
    assert pa.render(analyze(tmp_path, {"a.txt": "ok\n"})).startswith(pa.MARKER)


# ---------- git ----------
@pytest.mark.skipif(shutil.which("git") is None, reason="git n'est pas installé")
def test_changed_files_and_exit_code_on_a_real_git_repository(tmp_path, monkeypatch):
    def git(*args):
        return subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True, text=True).stdout.strip()

    git("init", "-q")
    git("config", "user.email", "t@example.org")
    git("config", "user.name", "t")
    write(tmp_path, "keep.txt", "a\n")
    git("add", ".")
    git("commit", "-qm", "base")
    base = git("rev-parse", "HEAD")
    write(tmp_path, "Dockerfile", "FROM python:latest\n")
    write(tmp_path, "bad.txt", f"TOKEN = '{fake_secret()}'\n")
    git("add", ".")
    git("commit", "-qm", "head")
    head = git("rev-parse", "HEAD")

    assert sorted(pa.changed_files(tmp_path, base, head)) == ["Dockerfile", "bad.txt"]
    monkeypatch.chdir(tmp_path)
    out = tmp_path / "out.md"
    assert pa.main(["--base", base, "--head", head, "--output", str(out), "--fail-on", "high"]) == 1
    assert pa.main(["--base", base, "--head", head, "--output", str(out), "--fail-on", "none"]) == 0
    assert fake_secret() not in out.read_text(encoding="utf-8")


def test_commit_identifiers_are_validated():
    with pytest.raises(ValueError):
        pa.changed_files(ROOT, "--output=/tmp/x", "HEAD")
    with pytest.raises(ValueError):
        pa.changed_files(ROOT, "abc123; rm -rf /", "def456")


# ---------- le workflow ----------
WORKFLOW = (ROOT / ".github" / "workflows" / "assistant-pr.yml").read_text(encoding="utf-8")


def test_workflow_uses_pull_request_never_pull_request_target():
    assert re.search(r"^on:\s*\n\s+pull_request:", WORKFLOW, re.MULTILINE)
    assert "pull_request_target" not in re.sub(r"#.*", "", WORKFLOW)


def test_workflow_actions_are_pinned_and_permissions_minimal():
    uses = re.findall(r"uses:\s*(\S+)", WORKFLOW)
    assert uses and all(re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", u) for u in uses)
    permissions = re.search(r"^permissions:\n((?:  .+\n)+)", WORKFLOW, re.MULTILINE).group(1)
    assert set(re.findall(r"(\w[\w-]*):", permissions)) == {"contents", "pull-requests"}
    assert "contents: read" in permissions


def test_workflow_never_puts_pull_request_values_directly_in_a_command():
    for block in re.findall(r"run:\s*\|?\n?((?:\s{10,}.+\n?)+|[^\n]+)", WORKFLOW):
        assert "${{" not in block, block


# ---------- correction proposée (agent DevOps de D) ----------
def test_suggested_patch_from_the_devops_agent_is_shown_for_review(tmp_path):
    report = analyze(tmp_path, {"Dockerfile": "FROM python:3.11\nADD app.py /app/\nRUN pip install flask\n"})
    markdown = pa.render(report)
    assert "Correction proposée" in markdown
    assert "+COPY app.py /app/" in markdown


def test_patch_cannot_close_the_code_block_or_inject_markdown(tmp_path):
    hostile = "FROM python:3.11\nADD a.py /a/ # " + "`" * 3 + "\n\n## Titre injecté\n"
    markdown = pa.render(analyze(tmp_path, {"Dockerfile": hostile}))
    assert markdown.count("`" * 3) == 2          # une ouverture et une fermeture : celles de l'assistant


def test_comment_is_cut_before_the_github_limit():
    report = pa.Report(files=[("a.txt", "text", 0)] * 3000)
    assert len(pa.render(report)) <= pa.MAX_COMMENT_CHARS + 200


def test_a_failure_in_the_suggested_fixes_never_blocks_the_analysis(tmp_path, monkeypatch):
    def broken(text, kind, findings):
        raise RuntimeError("panne simulée dans l'aide au déploiement")

    monkeypatch.setattr(pa, "deployment_assistance", broken)
    report = analyze(tmp_path, {"Dockerfile": "FROM python:latest\n"})
    assert any(f.rule == "DF001" for f in report.findings)
    assert "Correction proposée" not in pa.render(report)
