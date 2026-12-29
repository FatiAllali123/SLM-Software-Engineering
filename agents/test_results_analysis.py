import json

import pytest

from .eval_set_v2 import problems_for
from .results_analysis import analyse, classify


@pytest.mark.parametrize("passed, output, timed_out, expected", [
    (True, "1 passed", False, "passe"),
    (False, "", True, "délai"),
    (False, "E   SyntaxError: invalid syntax", False, "erreur de syntaxe"),
    (False, "no tests ran in 0.01s", False, "aucun test"),
    (False, "E       AssertionError: assert 3 == 4", False, "valeur attendue fausse"),
    (False, "E   assert 'a' == 'b'", False, "valeur attendue fausse"),
    (False, "E       NameError: name 'f' is not defined", False, "exception ou nom inconnu"),
    (False, "E       TypeError: unsupported", False, "exception ou nom inconnu"),
    (False, "something unexpected", False, "autre"),
])
def test_classify_gives_one_cause_per_failure(passed, output, timed_out, expected):
    assert classify(passed, output, timed_out) == expected


def test_analyse_replays_the_stored_tests_and_measures_coverage(tmp_path):
    problem = problems_for("test")[0]
    tests = problem["reference_tests"]
    wrong = "def test_faux():\n    assert False\n"
    entry = {
        "name": problem["name"], "skeleton": {},
        "single_agent": {"tests": wrong, "repaired_tests": tests},
        "multi_agent": {"tests": tests, "repaired_tests": tests},
        "skeleton_repair": {"repaired_tests": tests},
    }
    path = tmp_path / "report.json"
    path.write_text(json.dumps({"split": "test", "prompt_variant": "standard", "git_commit": "x", "details": [entry]}),
                    encoding="utf-8")
    out = tmp_path / "analysis.json"
    summary = analyse(str(path), str(out))["summary"]
    assert summary["single_agent / avant correction"]["causes"] == {"valeur attendue fausse": 1}
    assert summary["single_agent / avant correction"]["taux_contradiction"] == 100.0
    assert summary["single_agent / après correction"]["passent_sur_code_correct"] == 1
    assert summary["single_agent / après correction"]["couverture_moyenne_des_fichiers_qui_passent"] == 100.0
    assert summary["skeleton / avant correction"]["contredisent_la_reference"] is None
    assert json.loads(out.read_text(encoding="utf-8"))["summary"] == summary
