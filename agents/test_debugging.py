"""Tests : exécuteur de tests, couverture, agent de débogage, expérience de réparation."""
import json

import pytest

from . import evaluate_quality as eq
from . import evaluate_repair as er
from .debugging import run_debugging
from .llm_protocol import LLMResponse
from .pipeline import run_pipeline
from .test_runner import RunResult, run_pytest

ADDITION = eq.PROBLEMS[0]
GOOD = "def test_a():\n    assert addition(1, 2) == 3"
WRONG = "def test_a():\n    assert addition(1, 2) == 4"


class ScriptedLLM:
    """Renvoie les réponses dans l'ordre et garde les prompts reçus."""

    def __init__(self, *texts):
        self.texts, self.prompts = list(texts), []

    def generate(self, prompt, max_new_tokens=512, temperature=0.0):
        self.prompts.append(prompt)
        text = self.texts.pop(0) if self.texts else "RESUME"
        return LLMResponse(text, 20, 10, 1000, "scripted", "none")


# ---------- exécuteur ----------
def test_runner_reports_pass_fail_and_timeout():
    assert run_pytest(GOOD, ADDITION["code"]).passed
    failed = run_pytest(WRONG, ADDITION["code"])
    assert not failed.passed and "assert 3 == 4" in failed.output
    slow = run_pytest("def test_a():\n    while True:\n        pass", ADDITION["code"], timeout_s=3)
    assert slow.timed_out and not slow.passed
    assert not run_pytest("x = 1", ADDITION["code"]).passed  # aucun test = pas un succès


def test_coverage_counts_only_the_tested_code():
    code = 'def f(x):\n    """doc"""\n    if x:\n        return 1\n    return 2\n'
    half = run_pytest("def test_a():\n    assert f(1) == 1", code, coverage=True)
    full = run_pytest("def test_a():\n    assert f(1) == 1\n    assert f(0) == 2", code, coverage=True)
    assert half.coverage == 75.0   # def, if, return 1 sur 4 instructions (la docstring ne compte pas)
    assert full.coverage == 100.0
    assert run_pytest("def test_a():\n    assert f(1) == 1", code).coverage is None


# ---------- agent de débogage ----------
def test_passing_tests_cost_no_model_call():
    llm = ScriptedLLM()
    res = run_debugging(ADDITION["code"], GOOD, llm, run_pytest)
    assert json.loads(res.result)["status"] == "already_passing"
    assert llm.prompts == [] and res.tokens_in == 0


def test_failing_tests_are_repaired_with_the_pytest_error():
    llm = ScriptedLLM("```python\n" + GOOD + "\n```")
    res = run_debugging(ADDITION["code"], WRONG, llm, run_pytest)
    out = json.loads(res.result)
    assert out["status"] == "fixed" and out["rounds"] == 1 and out["tests"] == GOOD
    assert "assert 3 == 4" in llm.prompts[0]           # le modèle reçoit l'erreur réelle
    assert (res.tokens_in, res.tokens_out) == (20, 10)


def test_repair_gives_up_after_max_rounds_and_on_unusable_answers():
    llm = ScriptedLLM(WRONG, WRONG)
    out = json.loads(run_debugging(ADDITION["code"], WRONG, llm, run_pytest, max_rounds=2).result)
    assert out["status"] == "still_failing" and out["rounds"] == 2 and len(llm.prompts) == 2
    out = json.loads(run_debugging(ADDITION["code"], WRONG, ScriptedLLM("def test_a(:"), run_pytest).result)
    assert out["status"] == "repair_unusable" and out["tests"] == WRONG
    assert out["rounds"] == 1  # un appel au modèle a eu lieu même si sa réponse est inutilisable
    out = json.loads(run_debugging(ADDITION["code"], WRONG, ScriptedLLM("RIEN"), run_pytest, max_rounds=0).result)
    assert out["status"] == "still_failing"


def test_deleting_assertions_does_not_count_as_valid():
    """Un test vide passe, mais ne détecte pas le bug : il n'est donc pas « valide »."""
    out = json.loads(run_debugging(ADDITION["code"], WRONG, ScriptedLLM("def test_a():\n    pass"), run_pytest).result)
    assert out["status"] == "fixed"
    assert out["history"][-1]["assertions"] == 0
    assert not eq.check_tests(out["tests"], ADDITION)["valid"]


# ---------- pipeline ----------
def test_pipeline_repairs_generated_tests_only_through_the_given_runner():
    calls = []

    def runner(tests, code):
        calls.append(tests)
        return RunResult(passed=len(calls) > 1, output="1 failed")

    llm = ScriptedLLM("```python\n" + WRONG + "\n```", "```python\n" + GOOD + "\n```")
    res = run_pipeline("generate_tests", ADDITION["code"], "python", "single_agent", llm,
                       repair_rounds=2, runner=runner)
    assert res["result"]["tests"] == GOOD and "fixed" in res["result"]["summary"]
    assert [t["agent"] for t in res["trace"]] == ["generate_tests", "debugging"]
    assert res["metrics"]["llm_calls"] == 2


def test_pipeline_refuses_repair_without_runner_or_for_other_tasks():
    with pytest.raises(ValueError, match="runner"):
        run_pipeline("generate_tests", "x = 1", "python", "single_agent", ScriptedLLM(), repair_rounds=1)
    with pytest.raises(ValueError, match="runner"):
        run_pipeline("analyze", "x = 1", "python", "single_agent", ScriptedLLM(), repair_rounds=1, runner=run_pytest)


# ---------- expérience Q4 ----------
def test_repair_experiment_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setattr(eq, "PROBLEMS", eq.PROBLEMS[:2])
    monkeypatch.setattr(er, "PROBLEMS", eq.PROBLEMS[:2])
    fixed = {"addition": GOOD,
             "factorielle": "def test_a():\n    assert factorielle(5) == 120\n    assert factorielle(0) == 1"}
    bad = "def test_a():\n    assert addition(1, 2) == 4\n\ndef test_b():\n    assert factorielle(3) == 7"
    row = {"passes_correct": False, "valid": False, "tests": bad}
    source = tmp_path / "q3.json"
    source.write_text(json.dumps({"stub": False, "details": [
        {"name": p["name"], "single_agent": dict(row), "multi_agent": dict(row)} for p in eq.PROBLEMS]}))
    llm = ScriptedLLM(*[f"```python\n{fixed[p['name']]}\n```" for p in eq.PROBLEMS for _ in eq.MODES])
    out_path = tmp_path / "q4.json"
    summary = er.evaluate_repair(llm, str(source), str(out_path), max_rounds=1)
    # le fichier `bad` mélange deux fonctions : il échoue partout, puis chaque réponse corrige la bonne
    assert summary["single_agent"]["valid_before"] == 0
    assert json.loads(out_path.read_text())["max_rounds"] == 1
    assert summary["single_agent"]["extra_llm_calls"] == 2
    assert summary["single_agent"]["avg_coverage_after"] > 0


def test_repair_experiment_refuses_stub_data(tmp_path):
    source = tmp_path / "q3.json"
    source.write_text(json.dumps({"stub": True, "details": []}))
    with pytest.raises(ValueError, match="stub"):
        er.evaluate_repair(ScriptedLLM(), str(source), str(tmp_path / "out.json"))
