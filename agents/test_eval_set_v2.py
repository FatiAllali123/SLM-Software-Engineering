"""Tests du jeu v2, des statistiques et du script d'évaluation v2."""
import pytest

from . import evaluate_v2 as ev
from . import prompts
from .eval_set_v2 import V2_PROBLEMS, problems_for, trusted_runner, verify_eval_set
from .eval_stats import sign_test, wilson_interval
from .test_runner import run_pytest


def test_the_eval_set_is_valid():
    """Chaque test de référence passe sur le code correct et échoue sur CHAQUE mutant."""
    assert verify_eval_set() == []


def test_eval_set_size_and_split():
    assert len(V2_PROBLEMS) == 30
    assert len(problems_for("dev")) == 10
    assert len(problems_for("test")) == 20
    assert len(problems_for("all")) == 30
    assert sum(len(p["mutants"]) for p in V2_PROBLEMS) == 90
    assert len({p["name"] for p in V2_PROBLEMS}) == 30
    assert {p["name"] for p in problems_for("dev")}.isdisjoint(p["name"] for p in problems_for("test"))


def test_unknown_split_is_refused():
    with pytest.raises(ValueError):
        problems_for("train")


@pytest.mark.parametrize("name", ["clamp", "Pile", "CompteBancaire"])
def test_reference_tests_also_work_in_a_subprocess(name):
    """Même verdict avec le vrai exécuteur (sous-processus) qu'avec l'exécuteur interne."""
    problem = next(p for p in V2_PROBLEMS if p["name"] == name)
    assert run_pytest(problem["reference_tests"], problem["code"], timeout_s=30).passed
    for mutant in problem["mutants"]:
        assert not run_pytest(problem["reference_tests"], mutant, timeout_s=30).passed


def test_score_of_a_strong_test_suite():
    problem = next(p for p in V2_PROBLEMS if p["name"] == "clamp")
    score = ev.score_tests(problem["reference_tests"], problem, trusted_runner)
    assert score == {"passes_correct": True, "killed": 3, "mutants": 3, "mutation_score": 1.0, "valid": True}


def test_empty_test_detects_nothing():
    problem = next(p for p in V2_PROBLEMS if p["name"] == "clamp")
    score = ev.score_tests("def test_a():\n    pass", problem, trusted_runner)
    assert score["passes_correct"] and score["killed"] == 0 and not score["valid"]


def test_test_that_fails_on_correct_code_scores_zero():
    problem = next(p for p in V2_PROBLEMS if p["name"] == "clamp")
    score = ev.score_tests("def test_a():\n    assert clamp(5, 0, 10) == 99", problem, trusted_runner)
    assert not score["passes_correct"] and score["mutation_score"] == 0.0 and score["killed"] == 0


def test_wilson_interval():
    assert wilson_interval(0, 10) == (0.0, 27.8)
    assert wilson_interval(5, 10) == (23.7, 76.3)
    assert wilson_interval(0, 0) == (0.0, 0.0)


def test_sign_test():
    assert sign_test(0, 0) == 1.0
    assert sign_test(3, 3) == 1.0
    assert sign_test(0, 5) == 0.0625
    assert sign_test(0, 10) == 0.002


def test_fingerprint_changes_when_a_prompt_changes(monkeypatch):
    before = ev.prompts_fingerprint()
    assert before == ev.prompts_fingerprint()
    monkeypatch.setattr(prompts, "DEBUG_PROMPT_TEMPLATE", prompts.DEBUG_PROMPT_TEMPLATE + " modifié")
    assert ev.prompts_fingerprint() != before


def test_test_split_runs_only_once(tmp_path):
    output = tmp_path / "v2_test.json"
    output.write_text("{}", encoding="utf-8")
    with pytest.raises(FileExistsError):
        ev.evaluate_v2(None, split="test", output_path=str(output), runner=trusted_runner)


def test_evaluate_v2_end_to_end_with_stub(tmp_path):
    output = tmp_path / "v2_dev.json"
    report = ev.evaluate_v2(None, split="dev", repair_rounds=1, output_path=str(output), runner=trusted_runner)
    assert output.exists()
    assert report["stub"] and report["n_problems"] == 10 and report["n_mutants"] == 30
    assert set(report["summary"]) == {"skeleton", "skeleton_repair", "single_agent", "multi_agent"}
    assert report["details"][0]["skeleton_repair"]["repair_status"] in {"already_passing", "fixed", "still_failing",
                                                                         "repair_unusable"}
    assert "after" in report["summary"]["single_agent"]
    assert report["comparison"]["before"]["ties"] + report["comparison"]["before"]["single_better"] \
        + report["comparison"]["before"]["multi_better"] == 10
    assert len(report["prompts_sha256"]) == 12
