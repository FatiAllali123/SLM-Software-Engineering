"""Tests de la variante de prompt "guided", de la comparaison de deux exécutions et de l'empreinte des prompts."""
import ast
import json

import pytest

from . import evaluate_v2 as ev
from .compare_runs import compare_runs
from .eval_set_v2 import V2_PROBLEMS, trusted_runner
from .llm_protocol import LLMResponse
from .pipeline import run_pipeline
from .test_generation import code_facts, run_test_generation

CLAMP = next(p for p in V2_PROBLEMS if p["name"] == "clamp")["code"]
FIZZBUZZ = next(p for p in V2_PROBLEMS if p["name"] == "fizzbuzz")["code"]
COMPTE = next(p for p in V2_PROBLEMS if p["name"] == "CompteBancaire")["code"]


class RecLLM:
    def __init__(self):
        self.prompts = []

    def generate(self, prompt, max_new_tokens=512, temperature=0.0):
        self.prompts.append(prompt)
        return LLMResponse("RESUME du code : une fonction simple.", 10, 5, 1, "rec", "none")


def test_facts_list_exceptions_and_say_none_when_there_are_none():
    facts = code_facts(ast.parse(CLAMP))
    assert "clamp(x, bas, haut)" in facts and "exceptions levées : ValueError" in facts
    assert "exceptions levées : aucune" in code_facts(ast.parse(FIZZBUZZ))


def test_facts_cover_class_methods():
    facts = code_facts(ast.parse(COMPTE))
    assert "CompteBancaire.__init__(solde) : exceptions levées : ValueError" in facts
    assert "CompteBancaire.deposer(montant)" in facts and "CompteBancaire.retirer(montant)" in facts


def test_guided_prompt_contains_rules_and_facts_but_no_skeleton():
    llm = RecLLM()
    run_test_generation(CLAMP, llm, variant="guided")
    prompt = llm.prompts[0]
    assert "N'invente aucune erreur" in prompt and "exceptions levées : ValueError" in prompt
    assert "TODO" not in prompt and "squelette" not in prompt


def test_standard_prompt_is_the_default_and_differs_from_guided():
    standard, guided = RecLLM(), RecLLM()
    run_test_generation(CLAMP, standard)
    run_test_generation(CLAMP, guided, variant="guided")
    assert "squelette" in standard.prompts[0] and standard.prompts[0] != guided.prompts[0]


def test_unknown_variant_is_refused():
    with pytest.raises(ValueError):
        run_test_generation(CLAMP, RecLLM(), variant="inconnue")
    with pytest.raises(ValueError):
        run_pipeline("generate_tests", CLAMP, "python", "single_agent", RecLLM(), prompt_variant="inconnue")


@pytest.mark.parametrize("mode", ["single_agent", "multi_agent"])
def test_variant_reaches_the_test_agent_in_both_modes(mode):
    llm = RecLLM()
    run_pipeline("generate_tests", CLAMP, "python", mode, llm, prompt_variant="guided")
    assert "N'invente aucune erreur" in llm.prompts[-1]
    if mode == "multi_agent":
        assert "RESUME" in llm.prompts[-1]  # l'analyse est toujours transmise


def test_standard_fingerprint_is_the_one_of_the_first_dev_run():
    """Prouve que les prompts "standard" n'ont pas changé depuis la mesure du 12 décembre (commit a1530b4)."""
    assert ev.prompts_fingerprint("standard") == "e2b99169406f"
    assert ev.prompts_fingerprint("guided") != ev.prompts_fingerprint("standard")


def _fake_run(path, variant, scores):
    entries = []
    for number, score in enumerate(scores):
        row = {"passes_correct": score > 0, "mutation_score": score, "valid": score == 1.0}
        entries.append({"name": f"f{number}", "single_agent": {"before": row, "after": row},
                        "multi_agent": {"before": row, "after": row}})
    path.write_text(json.dumps({"split": "dev", "prompt_variant": variant, "details": entries}), encoding="utf-8")
    return str(path)


def test_compare_runs_counts_wins_ties_and_p_value(tmp_path):
    a = _fake_run(tmp_path / "a.json", "standard", [0.0, 0.33, 0.33, 0.67, 1.0])
    b = _fake_run(tmp_path / "b.json", "guided", [0.33, 0.67, 0.33, 0.67, 1.0])
    result = compare_runs(a, b)
    assert result["a"] == "standard" and result["b"] == "guided" and result["n"] == 5
    single = result["single_agent"]
    assert (single["b_better"], single["a_better"], single["ties"]) == (2, 0, 3)
    assert single["sign_test_p"] == 0.5 and single["mean_score_b"] > single["mean_score_a"]


def test_compare_runs_refuses_different_function_sets(tmp_path):
    a = _fake_run(tmp_path / "a.json", "standard", [0.0, 1.0])
    b = _fake_run(tmp_path / "b.json", "guided", [0.0, 1.0, 0.5])
    with pytest.raises(ValueError):
        compare_runs(a, b)


def test_evaluate_v2_records_variant_and_uses_its_own_file(tmp_path):
    output = tmp_path / "v2_dev_guided.json"
    report = ev.evaluate_v2(None, split="dev", repair_rounds=0, output_path=str(output), runner=trusted_runner,
                            prompt_variant="guided")
    assert report["prompt_variant"] == "guided" and report["prompts_sha256"] == ev.prompts_fingerprint("guided")
    assert json.loads(output.read_text(encoding="utf-8"))["prompt_variant"] == "guided"
    with pytest.raises(ValueError):
        ev.evaluate_v2(None, split="dev", prompt_variant="inconnue", runner=trusted_runner)


def test_guided2_only_changes_the_anti_truncation_rules():
    from .prompts import TEST_GENERATION_PROMPT_GUIDED, TEST_GENERATION_PROMPT_GUIDED2
    llm = RecLLM()
    run_test_generation(CLAMP, llm, variant="guided2")
    prompt = llm.prompts[0]
    assert "ne recopie pas leur code" in prompt and "au plus 8 assertions" in prompt
    assert "N'invente aucune erreur" in prompt and "exceptions levées : ValueError" in prompt  # règles 1 à 4 intactes
    first_four = lambda text: text.split("5. ")[0]
    assert first_four(TEST_GENERATION_PROMPT_GUIDED) == first_four(TEST_GENERATION_PROMPT_GUIDED2)
    assert TEST_GENERATION_PROMPT_GUIDED2 != TEST_GENERATION_PROMPT_GUIDED


def test_guided_prompt_is_frozen_so_the_first_guided_run_stays_reproducible():
    """Empreinte du premier run « guided » (commit 7e5e50f) : ce prompt ne doit plus changer."""
    assert ev.prompts_fingerprint("guided") == "53eb3d5f5e76"
    assert ev.prompts_fingerprint("guided2") not in {ev.prompts_fingerprint("guided"), ev.prompts_fingerprint("standard")}
