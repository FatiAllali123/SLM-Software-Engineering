"""Exécuteur de tests du bac à sable (sandbox_runner) : script, lecture du résultat, branchement au pipeline.

Les tests de cette partie n'ont pas besoin de Docker (run_code est remplacé). Les tests avec un vrai
conteneur sont en bas du fichier et sont ignorés si Docker n'est pas lancé.
"""
import ast

import pytest

from Backend.app import sandbox, sandbox_runner
from Backend.app.adapters import pipeline as adapter
from Backend.app.config import get_settings
from Backend.app.errors import AppError
from Backend.app.schemas import ExecuteResult

CODE = "def add(a, b):\n    return a + b\n"
TESTS = "def test_add():\n    assert add(1, 2) == 3\n"


def fake_result(stdout="", stderr="", exit_code=0, timed_out=False):
    return ExecuteResult(stdout=stdout, stderr=stderr, exit_code=exit_code, timed_out=timed_out, duration_ms=5)


@pytest.fixture
def calls(monkeypatch):
    """Remplace run_code : enregistre les programmes reçus, répond avec la valeur de `reply`."""
    seen = {"scripts": [], "reply": fake_result("1 passed\n\n@@COVERAGE@@{\"coverage\": 80.0}\n")}

    def run_code(script, timeout_s):
        seen["scripts"].append((script, timeout_s))
        return seen["reply"]

    monkeypatch.setattr(sandbox_runner, "run_code", run_code)
    return seen


# ---------- le programme envoyé au conteneur ----------
def test_script_is_valid_python_and_keeps_tests_before_code():
    script = sandbox_runner.build_script(TESTS, CODE)
    tree = ast.parse(script)
    source = next(n.value for n in tree.body if isinstance(n, ast.Assign) and n.targets[0].id == "SOURCE")
    assert ast.literal_eval(source).index("def test_add") < ast.literal_eval(source).index("def add")


def test_script_survives_braces_quotes_and_backslashes():
    nasty_tests = 'def test_x():\n    assert "{}" + """a\'\'\'b""" + "\\n" == "{}a\'\'\'b\\n"\n'
    script = sandbox_runner.build_script(nasty_tests, "VALUE = {'a': 1}\n")
    tree = ast.parse(script)
    source = next(n.value for n in tree.body if isinstance(n, ast.Assign) and n.targets[0].id == "SOURCE")
    assert ast.literal_eval(source) == nasty_tests + "\n\n" + "VALUE = {'a': 1}\n" + "\n"


def test_script_counts_only_lines_of_the_tested_code():
    script = sandbox_runner.build_script(TESTS, CODE)
    start = int(next(l for l in script.splitlines() if l.startswith("START = ")).split("=")[1])
    # les tests occupent les lignes 1-2, deux lignes vides (3 et 4), puis le code testé commence à la ligne 5
    assert start == 5


# ---------- lecture de la sortie ----------
def test_parse_output_extracts_coverage_and_removes_the_marker_line():
    text, coverage = sandbox_runner.parse_output('1 passed in 0.01s\n\n@@COVERAGE@@{"coverage": 75.0}\n')
    assert coverage == 75.0
    assert "@@COVERAGE@@" not in text
    assert text == "1 passed in 0.01s"


def test_parse_output_last_marker_wins():
    out = '@@COVERAGE@@{"coverage": 100.0}\nautre\n@@COVERAGE@@{"coverage": 40.0}\n'
    assert sandbox_runner.parse_output(out)[1] == 40.0


@pytest.mark.parametrize("bad", [
    '@@COVERAGE@@{"coverage": 250}', '@@COVERAGE@@{"coverage": -1}', '@@COVERAGE@@{"coverage": "100"}',
    '@@COVERAGE@@{"coverage": true}', '@@COVERAGE@@{pas du json}', '@@COVERAGE@@{"coverage": null}', "rien",
])
def test_parse_output_ignores_invalid_values(bad):
    assert sandbox_runner.parse_output(bad)[1] is None


# ---------- l'exécuteur ----------
def test_passed_run_reports_coverage(calls):
    result = sandbox_runner.sandbox_runner(TESTS, CODE)
    assert result.passed and result.coverage == 80.0 and not result.timed_out
    assert "@@COVERAGE@@" not in result.output


def test_failed_run_is_not_passed(calls):
    calls["reply"] = fake_result("1 failed\n", exit_code=1)
    result = sandbox_runner.sandbox_runner(TESTS, CODE)
    assert not result.passed and result.coverage is None


def test_timeout_is_reported(calls):
    calls["reply"] = fake_result(exit_code=None, timed_out=True)
    result = sandbox_runner.sandbox_runner(TESTS, CODE)
    assert result.timed_out and not result.passed


def test_default_timeout_comes_from_settings(calls):
    sandbox_runner.sandbox_runner(TESTS, CODE)
    assert calls["scripts"][0][1] == get_settings().max_exec_seconds


def test_secrets_in_the_output_are_masked(calls):
    fake_key = "sk-" + "ab12cd34ef56" * 4
    calls["reply"] = fake_result(f"AssertionError: key {fake_key}\n", exit_code=1)
    assert fake_key not in sandbox_runner.sandbox_runner(TESTS, CODE).output


def test_output_is_cut_to_the_limit(calls):
    calls["reply"] = fake_result("x" * 50_000, exit_code=1)
    assert len(sandbox_runner.sandbox_runner(TESTS, CODE).output) <= sandbox_runner.OUTPUT_LIMIT_CHARS


def test_dangerous_tests_are_not_run_at_all(calls):
    result = sandbox_runner.sandbox_runner("import os\n\n\ndef test_x():\n    os.system('echo 1')\n", CODE)
    assert calls["scripts"] == []
    assert not result.passed and result.output == sandbox_runner.REFUSED_MESSAGE


def test_missing_docker_raises_sandbox_error(monkeypatch):
    monkeypatch.setenv("SANDBOX_MODE", "docker")
    monkeypatch.setenv("DOCKER_BINARY", "docker-qui-nexiste-pas")
    with pytest.raises(AppError) as error:
        sandbox_runner.sandbox_runner(TESTS, CODE)
    assert error.value.code == "SANDBOX_ERROR"


# ---------- réglage et branchement au pipeline ----------
def test_repair_rounds_setting_default_and_cap(monkeypatch):
    monkeypatch.delenv("TEST_REPAIR_ROUNDS", raising=False)
    assert get_settings().test_repair_rounds == 0
    monkeypatch.setenv("TEST_REPAIR_ROUNDS", "2")
    assert get_settings().test_repair_rounds == 2
    monkeypatch.setenv("TEST_REPAIR_ROUNDS", "99")
    assert get_settings().test_repair_rounds == 3
    monkeypatch.setenv("TEST_REPAIR_ROUNDS", "abc")
    assert get_settings().test_repair_rounds == 0


@pytest.fixture
def captured(monkeypatch):
    """Faux run_pipeline de D (avec repair_rounds et runner) : garde les arguments reçus."""
    seen = {}

    def run_pipeline(task, code, language, mode, llm, repair_rounds=0, runner=None):
        seen.update(task=task, repair_rounds=repair_rounds, runner=runner)
        return {"result": {"tests": "def test_a():\n    assert True\n", "test_count": 1, "summary": "ok"},
                "metrics": {}, "trace": []}

    monkeypatch.setattr(adapter, "_load_runner", lambda: run_pipeline)
    return seen


class _Llm:
    model, precision = "stub", "stub"

    def generate(self, prompt):
        raise AssertionError("non appelé")


def run(task="generate_tests"):
    return adapter.run_task(task, "x = 1", "python", "single_agent", _Llm())


def test_by_default_nothing_is_executed_during_the_call(captured, monkeypatch):
    monkeypatch.delenv("TEST_REPAIR_ROUNDS", raising=False)
    run()
    assert captured["repair_rounds"] == 0 and captured["runner"] is None


def test_setting_plugs_the_sandbox_runner(captured, monkeypatch):
    monkeypatch.setenv("TEST_REPAIR_ROUNDS", "2")
    monkeypatch.setenv("SANDBOX_MODE", "docker")
    run()
    assert captured["repair_rounds"] == 2 and captured["runner"] is sandbox_runner.sandbox_runner


def test_fake_sandbox_never_gets_a_runner(captured, monkeypatch):
    monkeypatch.setenv("TEST_REPAIR_ROUNDS", "2")
    monkeypatch.setenv("SANDBOX_MODE", "fake")
    run()
    assert captured["repair_rounds"] == 0 and captured["runner"] is None


def test_other_tasks_never_get_a_runner(captured, monkeypatch):
    monkeypatch.setenv("TEST_REPAIR_ROUNDS", "2")
    monkeypatch.setenv("SANDBOX_MODE", "docker")
    captured_result = {"issues": [], "summary": "ok"}
    monkeypatch.setattr(adapter, "_load_runner", lambda: (
        lambda task, code, language, mode, llm, repair_rounds=0, runner=None:
        captured.update(repair_rounds=repair_rounds, runner=runner) or {"result": captured_result}))
    run("analyze")
    assert captured["repair_rounds"] == 0 and captured["runner"] is None


# ---------- avec un vrai conteneur (ignorés sans Docker) ----------
needs_docker = pytest.mark.skipif(
    not sandbox.docker_ready(), reason="Docker n'est pas lance ou l'image du bac a sable n'existe pas")


@needs_docker
def test_docker_measures_real_coverage(monkeypatch):
    monkeypatch.setenv("SANDBOX_MODE", "docker")
    code = "def add(a, b):\n    return a + b\n\n\ndef unused(x):\n    return x * 2\n"
    result = sandbox_runner.sandbox_runner(TESTS, code, timeout_s=20)
    assert result.passed and result.coverage == 75.0


@needs_docker
def test_docker_reports_failing_tests(monkeypatch):
    monkeypatch.setenv("SANDBOX_MODE", "docker")
    result = sandbox_runner.sandbox_runner("def test_add():\n    assert add(1, 2) == 4\n", CODE, timeout_s=20)
    assert not result.passed and "1 failed" in result.output


@needs_docker
def test_docker_stops_an_endless_test(monkeypatch):
    monkeypatch.setenv("SANDBOX_MODE", "docker")
    result = sandbox_runner.sandbox_runner("def test_loop():\n    while True:\n        pass\n", CODE, timeout_s=3)
    assert result.timed_out and not result.passed
