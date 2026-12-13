"""Tests : mesure finale (une seule fois), coût par tâche, empreintes du code."""
import json

import pytest

from . import evaluate_final as final
from . import prompts
from .cost import cost_per_task, cost_usd, energy_wh_max
from .eval_set_v2 import trusted_runner
from .provenance import FROZEN_FILES, changed_since, code_fingerprints


def _row(score):
    return {"passes_correct": score > 0, "mutation_score": score, "valid": score == 1.0}


def _report(pipeline_scores, skeleton_scores, latency_ms=9000.0, repair_s=20.0):
    details = [{"name": f"f{i}", "single_agent": {"after": _row(p)}, "multi_agent": {"after": _row(p)},
                "skeleton_repair": {"after": _row(s)}}
               for i, (p, s) in enumerate(zip(pipeline_scores, skeleton_scores, strict=True))]
    mode = {"avg_latency_ms": latency_ms, "repair_extra_latency_s": repair_s}
    return {"n_problems": len(details), "details": details,
            "summary": {"single_agent": mode, "multi_agent": dict(mode), "skeleton_repair": {"repair_extra_latency_s": 10.0}}}


# ---------- coût (formule de A) ----------
def test_cost_formula_matches_the_one_of_a():
    assert cost_usd(3600) == pytest.approx(0.35) and cost_usd(1800, price=1.0) == pytest.approx(0.5)
    assert energy_wh_max(3600) == pytest.approx(70)


def test_cost_per_task_adds_the_repair_time_per_function():
    costs = cost_per_task(_report([0.3] * 4, [0.0] * 4, latency_ms=8000.0, repair_s=20.0), price=0.36)
    single = costs["single_agent"]
    assert single["generation"]["latency_s"] == 8.0
    assert single["avec_correction"]["latency_s"] == 13.0  # 8 s + 20 s / 4 fonctions
    assert single["avec_correction"]["cost_usd"] == pytest.approx(13 / 3600 * 0.36, abs=1e-6)
    assert costs["skeleton_repair"]["avec_correction"]["latency_s"] == 2.5


def test_cost_without_repair_has_only_the_generation_stage():
    report = _report([0.3, 0.3], [0.0, 0.0])
    for mode in ("single_agent", "multi_agent"):
        del report["summary"][mode]["repair_extra_latency_s"]
    del report["summary"]["skeleton_repair"]
    assert list(cost_per_task(report)["single_agent"]) == ["generation"]


# ---------- génération + correction contre squelette + correction ----------
def test_pipeline_vs_skeleton_counts_wins_and_gives_a_p_value():
    result = final.pipeline_vs_skeleton(_report([0.67, 0.33, 0.33, 0.0, 1.0], [0.33, 0.33, 0.0, 0.0, 0.33]), "single_agent")
    assert (result["pipeline_better"], result["skeleton_better"], result["ties"]) == (3, 0, 2)
    assert result["sign_test_p"] == 0.25 and result["mean_pipeline"] > result["mean_skeleton"]


# ---------- gel ----------
def test_unknown_variant_and_missing_model_are_refused(tmp_path):
    with pytest.raises(ValueError, match="Variante"):
        final.evaluate_final(None, "guided", output_dir=str(tmp_path), allow_stub=True)
    with pytest.raises(ValueError, match="vrai modèle"):
        final.evaluate_final(None, "standard", output_dir=str(tmp_path))


def test_changed_prompts_block_the_final_measurement(tmp_path, monkeypatch):
    monkeypatch.setattr(prompts, "TEST_GENERATION_PROMPT_TEMPLATE", prompts.TEST_GENERATION_PROMPT_TEMPLATE + " ")
    with pytest.raises(RuntimeError, match="pré-enregistrement"):
        final.evaluate_final(None, "standard", output_dir=str(tmp_path), allow_stub=True)
    assert not list(tmp_path.glob("*.json"))


def test_pinned_fingerprints_match_the_current_code():
    final.check_frozen("standard")
    final.check_frozen("guided2")


def test_final_run_happens_once_and_records_the_code_fingerprints(tmp_path):
    result = final.evaluate_final(None, "standard", output_dir=str(tmp_path), runner=trusted_runner, allow_stub=True)
    saved = json.loads((tmp_path / "v2_test.json").read_text(encoding="utf-8"))
    assert saved["split"] == "test" and saved["n_problems"] == 20 and saved["code_sha256"] == code_fingerprints()
    assert set(result["costs"]) == {"single_agent", "multi_agent", "skeleton_repair"}
    with pytest.raises(FileExistsError):
        final.evaluate_final(None, "standard", output_dir=str(tmp_path), runner=trusted_runner, allow_stub=True)
    final.evaluate_final(None, "guided2", output_dir=str(tmp_path), runner=trusted_runner, allow_stub=True)
    assert (tmp_path / "v2_test_guided2.json").exists()  # chaque variante a son fichier et son « une seule fois »


# ---------- empreintes du code ----------
def test_fingerprints_cover_the_frozen_files_and_ignore_line_endings(tmp_path):
    for name in FROZEN_FILES:
        (tmp_path / name).write_text("x = 1\n", encoding="utf-8")
    unix = code_fingerprints(tmp_path)
    for name in FROZEN_FILES:
        (tmp_path / name).write_bytes(b"x = 1\r\n")  # fins de ligne Windows
    assert code_fingerprints(tmp_path) == unix and set(unix) == set(FROZEN_FILES)


def test_changed_since_names_the_modified_file(tmp_path):
    for name in FROZEN_FILES:
        (tmp_path / name).write_text("x = 1\n", encoding="utf-8")
    report = {"code_sha256": code_fingerprints(tmp_path)}
    assert changed_since(report, tmp_path) == []
    (tmp_path / "pipeline.py").write_text("x = 2\n", encoding="utf-8")
    changes = changed_since(report, tmp_path)
    assert len(changes) == 1 and changes[0].startswith("pipeline.py")
    assert "produit avant ce suivi" in changed_since({}, tmp_path)[0]
