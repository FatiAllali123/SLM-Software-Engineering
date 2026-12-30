import csv

import pytest

from agents.evaluate_bug_detection import evaluate, items, score_grading, scores
from agents.llm_protocol import LLMResponse


class AlwaysBug:
    def generate(self, prompt, max_new_tokens=512, temperature=0.0):
        return LLMResponse("VERDICT: BUG\nparce que.", 1, 1, 1, "faux", "none")


def test_dataset_is_balanced_fixed_and_really_differs():
    rows = items()
    assert len(rows) == 40 and sum(r["bug"] for r in rows) == 20
    assert rows == items()
    by_name: dict = {}
    for row in rows:
        by_name.setdefault(row["name"], set()).add(row["code"])
    assert all(len(codes) == 2 for codes in by_name.values())


def test_scores():
    result = scores([True, True, False, False], [True, False, True, False])
    assert (result["precision"], result["recall"], result["f1"]) == (50.0, 50.0, 50.0)


def test_evaluate_counts_the_detector_and_the_baseline():
    report = evaluate(AlwaysBug())
    assert report["summary"]["détecteur (modèle)"] == report["summary"]["référence : toujours bug"]
    assert report["summary"]["référence : toujours bug"]["f1"] == 66.7


def test_manual_grades_are_checked_and_scored(tmp_path):
    report = {"rows": [{"id": 1, "bug": True}, {"id": 2, "bug": False}]}
    path = tmp_path / "notes.csv"
    path.write_text("id;reponse_agent;bug_signale\n1;oui;1\n2;non;0\n", encoding="utf-8-sig")  # format Excel français
    assert score_grading(path, report)["f1"] == 100.0
    with path.open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle).writerows([["id", "reponse_agent", "bug_signale"], [1, "x", ""], [2, "y", "0"]])
    with pytest.raises(SystemExit, match=r"\[1\]"):
        score_grading(path, report)
