"""Tests : modes de contexte (full, reduced, reduced_doc), ablation, comparaison avec étiquettes de contexte."""
import ast
import json

import pytest

from . import evaluate_v2 as ev
from .compare_runs import compare_reports, label
from .eval_set_v2 import V2_PROBLEMS, trusted_runner
from .evaluate_ablation import check_against_reference, evaluate_ablation
from .llm_protocol import LLMResponse
from .pipeline import CONTEXT_MODES, reduce_context, reduce_context_doc, run_pipeline

CLAMP = next(p for p in V2_PROBLEMS if p["name"] == "clamp")["code"]
BODY = "raise ValueError(\"bas doit être inférieur ou égal à haut\")"  # une ligne du corps de clamp
DOC = "Ramène x dans l'intervalle [bas, haut]."


class RecLLM:
    def __init__(self):
        self.prompts = []

    def generate(self, prompt, max_new_tokens=512, temperature=0.0):
        self.prompts.append(prompt)
        return LLMResponse("RESUME", 10, 5, 1, "rec", "none")


def test_reduced_doc_keeps_signature_and_docstring_but_not_the_body():
    text = reduce_context_doc(CLAMP)
    assert "def clamp(x, bas, haut):" in text and DOC in text and "..." in text
    assert BODY not in text and "return x" not in text
    assert reduce_context(CLAMP) == "def clamp(x, bas, haut): ..."  # « reduced » est resté tel quel


def test_every_reduction_of_the_v2_set_is_valid_python():
    for problem in V2_PROBLEMS:
        ast.parse(reduce_context_doc(problem["code"]))
        ast.parse(reduce_context(problem["code"]))


def test_reduced_doc_handles_odd_input():
    assert reduce_context_doc("x = 1") == "# Aucune fonction trouvée"
    assert reduce_context_doc("def (") == "def ("  # code invalide : rendu tel quel
    tricky = 'def f(a):\n    """Dit \\"""x\\""" ici."""\n    return a\n'
    ast.parse(reduce_context_doc(tricky))


@pytest.mark.parametrize("mode", ["single_agent", "multi_agent"])
@pytest.mark.parametrize("context", CONTEXT_MODES)
def test_the_model_only_sees_the_chosen_context(mode, context):
    llm = RecLLM()
    run_pipeline("generate_tests", CLAMP, "python", mode, llm, context_mode=context)
    seen = "\n".join(llm.prompts)  # en multi-agent : l'analyse ET les tests
    assert (BODY in seen) == (context == "full")
    assert (DOC in seen) == (context in ("full", "reduced_doc"))


def test_unknown_context_mode_is_refused_instead_of_silently_meaning_full():
    with pytest.raises(ValueError, match="contexte"):
        run_pipeline("generate_tests", CLAMP, "python", "single_agent", RecLLM(), context_mode="reduit")
    with pytest.raises(ValueError, match="contexte"):
        ev.evaluate_v2(None, split="dev", context_mode="reduit", runner=trusted_runner)


def test_static_analysis_always_sees_the_full_code():
    code = 'def f(a):\n    """doc"""\n    return eval(a)\n'
    for context in CONTEXT_MODES:
        res = run_pipeline("review", code, "python", "single_agent", RecLLM(), context_mode=context)
        assert "eval" in json.dumps(res["result"], ensure_ascii=False), context


def test_context_builders_are_frozen_so_the_ablation_stays_reproducible():
    """Empreinte du code de `reduce_context` et `reduce_context_doc` au moment du pré-enregistrement."""
    assert ev.context_fingerprint() == "b1780d0570f6"


def test_evaluate_v2_records_context_and_uses_its_own_file(tmp_path):
    output = tmp_path / "v2_dev_ctx_reduced.json"
    llm = RecLLM()
    report = ev.evaluate_v2(llm, split="dev", repair_rounds=0, output_path=str(output), runner=trusted_runner,
                            context_mode="reduced")
    saved = json.loads(output.read_text(encoding="utf-8"))
    assert saved["context_mode"] == "reduced" and saved["context_sha256"] == ev.context_fingerprint()
    assert report["prompts_sha256"] == ev.prompts_fingerprint("standard")  # le contexte ne change pas les prompts
    assert not any(BODY in prompt for prompt in llm.prompts)


def test_default_context_is_full_and_keeps_the_original_file_name(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    ev.evaluate_v2(None, split="dev", repair_rounds=0, runner=trusted_runner)  # stub : fichier dans results/
    assert (tmp_path / "results" / "v2_dev_stub.json").exists()
    ev.evaluate_v2(None, split="dev", repair_rounds=0, runner=trusted_runner, context_mode="reduced_doc")
    assert (tmp_path / "results" / "v2_dev_ctx_reduced_doc_stub.json").exists()


def test_label_mentions_context_only_when_it_is_not_full():
    assert label({"prompt_variant": "standard"}) == "standard"
    assert label({"prompt_variant": "standard", "context_mode": "full"}) == "standard"
    assert label({"prompt_variant": "standard", "context_mode": "reduced"}) == "standard, contexte reduced"


def _fake(context, scores, tokens):
    details = []
    for number, (score, token) in enumerate(zip(scores, tokens, strict=True)):
        row = {"passes_correct": score > 0, "mutation_score": score, "valid": score == 1.0}
        part = {"before": row, "input_tokens": token}
        details.append({"name": f"f{number}", "single_agent": part, "multi_agent": part})
    return {"split": "dev", "prompt_variant": "standard", "context_mode": context, "details": details}


def test_compare_reports_gives_wins_and_input_token_averages():
    result = compare_reports(_fake("full", [0.33, 0.67, 1.0], [400, 400, 400]),
                             _fake("reduced", [0.0, 0.67, 0.33], [300, 320, 340]))
    single = result["single_agent"]
    assert result["b"] == "standard, contexte reduced"
    assert (single["a_better"], single["b_better"], single["ties"]) == (2, 0, 1)
    assert (single["avg_input_tokens_a"], single["avg_input_tokens_b"]) == (400.0, 320.0)


def test_ablation_runs_the_three_contexts_and_writes_one_file_each(tmp_path):
    result = evaluate_ablation(None, output_dir=str(tmp_path), runner=trusted_runner,
                               reference_path=str(tmp_path / "absent.json"))
    assert sorted(p.name for p in tmp_path.glob("*.json")) == [
        "v2_dev_ctx_full.json", "v2_dev_ctx_reduced.json", "v2_dev_ctx_reduced_doc.json"]
    assert set(result["comparisons"]) == {"reduced", "reduced_doc"}
    assert result["control"].startswith("Contrôle non fait")
    assert result["reports"]["reduced"]["repair_rounds"] == 0  # génération seule


def test_ablation_requires_the_full_reference_arm(tmp_path):
    with pytest.raises(ValueError, match="full"):
        evaluate_ablation(None, contexts=("reduced",), output_dir=str(tmp_path), runner=trusted_runner)


def test_control_confirms_or_flags_a_full_arm_that_differs_from_the_reference(tmp_path):
    report = ev.evaluate_v2(None, split="dev", repair_rounds=0, output_path=str(tmp_path / "ref.json"),
                            runner=trusted_runner)
    assert check_against_reference(report, str(tmp_path / "ref.json")).startswith("✅")
    tampered = json.loads((tmp_path / "ref.json").read_text(encoding="utf-8"))
    tampered["summary"]["single_agent"]["before"]["mean_mutation_score"] += 0.1
    (tmp_path / "bad.json").write_text(json.dumps(tampered), encoding="utf-8")
    assert check_against_reference(report, str(tmp_path / "bad.json")).startswith("⚠️")
    other = dict(tampered, prompts_sha256="autre")
    (tmp_path / "other.json").write_text(json.dumps(other), encoding="utf-8")
    assert "pas les mêmes prompts" in check_against_reference(report, str(tmp_path / "other.json"))
