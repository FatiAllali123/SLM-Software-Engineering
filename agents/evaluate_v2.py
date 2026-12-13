"""Évaluation v2 : génération de tests (single-agent contre multi-agent) puis correction, sur le jeu v2.

Variantes de prompt : "standard" (celui de Q3/Q4) et "guided" (règles explicites + faits extraits du code).
Chaque variante a son propre fichier de résultats, donc son propre « une seule fois » sur le jeu "test".

Protocole (à respecter) :
1. split="dev"  : pour essayer des changements. Autant de fois que nécessaire.
2. Figer le code et les prompts (commit), puis split="test" : UNE SEULE FOIS. Le script refuse de relancer
   si le fichier de résultats existe déjà (sauf force=True, à justifier dans le rapport).
3. Rapporter les résultats avec leur intervalle de confiance. Si une différence n'est pas démontrée
   (test des signes), l'écrire telle quelle.

Mesures par fonction : le test passe-t-il sur le code correct ? combien des 3 versions buggées détecte-t-il ?
Un test qui échoue sur le code correct vaut 0 (il ferait de fausses alertes).
"""
import hashlib
import inspect
import json
import subprocess
from collections.abc import Callable
from pathlib import Path

from . import prompts
from .debugging import run_debugging
from .eval_set_v2 import problems_for
from .eval_stats import sign_test, wilson_interval
from .evaluate_quality import MODES, TIMEOUT_S, _Recorder, _skeleton, check_runner
from .llm_client_stub import LLMClientStub
from .llm_protocol import LLMClient
from .pipeline import CONTEXT_MODES, reduce_context, reduce_context_doc, run_pipeline
from .provenance import code_fingerprints
from .test_runner import RunResult, run_pytest

Runner = Callable[[str, str], RunResult]
# Prompts réellement utilisés selon la variante (l'ordre fixe l'empreinte : "standard" garde celle du premier run dev)
PROMPT_NAMES = {
    "standard": ("ANALYSIS_PROMPT_TEMPLATE", "TEST_GENERATION_PROMPT_TEMPLATE", "ANALYSIS_CONTEXT_TEMPLATE",
                 "DEBUG_PROMPT_TEMPLATE"),
    "guided": ("ANALYSIS_PROMPT_TEMPLATE", "TEST_GENERATION_PROMPT_GUIDED", "ANALYSIS_CONTEXT_TEMPLATE",
               "DEBUG_PROMPT_TEMPLATE"),
    "guided2": ("ANALYSIS_PROMPT_TEMPLATE", "TEST_GENERATION_PROMPT_GUIDED2", "ANALYSIS_CONTEXT_TEMPLATE",
                "DEBUG_PROMPT_TEMPLATE"),
}


def _subprocess_runner(tests_code: str, target_code: str) -> RunResult:
    return run_pytest(tests_code, target_code, timeout_s=TIMEOUT_S)


def prompts_fingerprint(variant: str = "standard") -> str:
    """Empreinte des prompts utilisés : prouve que les prompts n'ont pas changé entre deux exécutions."""
    text = "\n".join(getattr(prompts, name) for name in PROMPT_NAMES[variant])
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def context_fingerprint() -> str:
    """Empreinte du code qui construit les contextes réduits : prouve qu'il n'a pas changé entre deux exécutions."""
    text = inspect.getsource(reduce_context) + inspect.getsource(reduce_context_doc)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def _git_commit() -> str:
    try:
        done = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                              timeout=10, check=False)
        return done.stdout.strip() or "inconnu"
    except (OSError, subprocess.SubprocessError):
        return "inconnu"


def score_tests(tests_code: str, problem: dict, runner: Runner = _subprocess_runner) -> dict:
    """Passe sur le code correct ? Combien de mutants détecte-t-il ?"""
    passes = runner(tests_code, problem["code"]).passed
    killed = sum(not runner(tests_code, mutant).passed for mutant in problem["mutants"]) if passes else 0
    total = len(problem["mutants"])
    return {
        "passes_correct": passes, "killed": killed, "mutants": total,
        "mutation_score": round(killed / total, 3) if passes else 0.0,
        "valid": passes and killed == total,
    }


def _summarize(rows: list[dict]) -> dict:
    n = len(rows)
    passes = sum(r["passes_correct"] for r in rows)
    valid = sum(r["valid"] for r in rows)
    return {
        "n": n,
        "passes_correct": passes, "passes_correct_ci95": wilson_interval(passes, n),
        "valid": valid, "valid_ci95": wilson_interval(valid, n),
        "mean_mutation_score": round(sum(r["mutation_score"] for r in rows) / n, 3) if n else 0.0,
    }


def _compare(single: list[dict], multi: list[dict]) -> dict:
    """Comparaison par paires sur le score de détection."""
    wins_single = sum(s["mutation_score"] > m["mutation_score"] for s, m in zip(single, multi, strict=True))
    wins_multi = sum(m["mutation_score"] > s["mutation_score"] for s, m in zip(single, multi, strict=True))
    return {"single_better": wins_single, "multi_better": wins_multi,
            "ties": len(single) - wins_single - wins_multi, "sign_test_p": sign_test(wins_single, wins_multi)}


def evaluate_v2(
    llm: LLMClient | None = None,
    split: str = "dev",
    repair_rounds: int = 2,
    output_path: str | None = None,
    force: bool = False,
    runner: Runner | None = None,
    prompt_variant: str = "standard",
    context_mode: str = "full",
) -> dict:
    if prompt_variant not in PROMPT_NAMES:
        raise ValueError(f"Variante de prompt inconnue : {prompt_variant}")
    if context_mode not in CONTEXT_MODES:
        raise ValueError(f"Mode de contexte inconnu : {context_mode}")
    stub = llm is None
    runner = runner or _subprocess_runner
    if runner is _subprocess_runner:
        check_runner()
    if stub:
        llm = LLMClientStub()
        print("⚠️ Utilisation du Stub (les chiffres sont simulés).")
    suffix = ("" if prompt_variant == "standard" else f"_{prompt_variant}") + (
        "" if context_mode == "full" else f"_ctx_{context_mode}")
    output = Path(output_path or (f"results/v2_{split}{suffix}_stub.json" if stub
                                  else f"app/docs/data/v2_{split}{suffix}.json"))
    if split == "test" and output.exists() and not force:
        raise FileExistsError(
            f"{output} existe déjà : le jeu 'test' ne se lance qu'une seule fois. "
            "Si tu relances, utilise force=True et explique pourquoi dans le rapport.")

    problems = problems_for(split)
    details = []
    for problem in problems:
        print(f"Traitement de {problem['name']}...")
        skeleton = _skeleton(problem["code"])
        entry = {"name": problem["name"], "skeleton": score_tests(skeleton, problem, runner)}
        if repair_rounds > 0:  # bras de contrôle : squelette sans génération, puis la même boucle de correction
            debug = run_debugging(problem["code"], skeleton, llm, runner, repair_rounds)
            outcome = json.loads(debug.result)
            entry["skeleton_repair"] = {
                "after": score_tests(outcome["tests"], problem, runner), "repair_status": outcome["status"],
                "repair_rounds": outcome["rounds"], "repaired_tests": outcome["tests"],
                "repair_input_tokens": debug.tokens_in, "repair_output_tokens": debug.tokens_out,
                "repair_latency_ms": int(debug.latency_s * 1000)}
        for mode in MODES:
            recorder = _Recorder(llm)
            res = run_pipeline("generate_tests", problem["code"], "python", mode, recorder,
                               context_mode=context_mode, prompt_variant=prompt_variant)
            tests = res["result"]["tests"]
            row = {"before": score_tests(tests, problem, runner), "from_model": tests != skeleton,
                   "tests": tests, "raw_outputs": recorder.outputs, **res["metrics"]}
            if repair_rounds > 0:
                debug = run_debugging(problem["code"], tests, llm, runner, repair_rounds)
                outcome = json.loads(debug.result)
                row["after"] = score_tests(outcome["tests"], problem, runner)
                row.update(repair_status=outcome["status"], repair_rounds=outcome["rounds"],
                           repaired_tests=outcome["tests"], repair_history=outcome["history"],
                           repair_input_tokens=debug.tokens_in, repair_output_tokens=debug.tokens_out,
                           repair_latency_ms=int(debug.latency_s * 1000))
            entry[mode] = row
        details.append(entry)

    summary = {"skeleton": _summarize([d["skeleton"] for d in details])}
    for mode in MODES:
        rows = [d[mode] for d in details]
        mode_summary = {"before": _summarize([r["before"] for r in rows]),
                        "from_model": sum(r["from_model"] for r in rows)}
        for key in ("llm_calls", "input_tokens", "output_tokens", "latency_ms"):
            mode_summary[f"avg_{key}"] = round(sum(r[key] for r in rows) / len(rows), 1) if rows else 0.0
        if repair_rounds > 0:
            mode_summary["after"] = _summarize([r["after"] for r in rows])
            mode_summary["repaired"] = sum(r["repair_status"] == "fixed" for r in rows)
            mode_summary["repair_extra_calls"] = sum(r["repair_rounds"] for r in rows)
            mode_summary["repair_extra_tokens"] = sum(r["repair_input_tokens"] + r["repair_output_tokens"]
                                                      for r in rows)
            mode_summary["repair_extra_latency_s"] = round(sum(r["repair_latency_ms"] for r in rows) / 1000, 1)
        summary[mode] = mode_summary
    if repair_rounds > 0:
        rows = [d["skeleton_repair"] for d in details]
        summary["skeleton_repair"] = {
            "after": _summarize([r["after"] for r in rows]),
            "repaired": sum(r["repair_status"] == "fixed" for r in rows),
            "repair_extra_calls": sum(r["repair_rounds"] for r in rows),
            "repair_extra_tokens": sum(r["repair_input_tokens"] + r["repair_output_tokens"] for r in rows),
            "repair_extra_latency_s": round(sum(r["repair_latency_ms"] for r in rows) / 1000, 1)}
    comparison = {"before": _compare([d["single_agent"]["before"] for d in details],
                                     [d["multi_agent"]["before"] for d in details])}
    if repair_rounds > 0:
        comparison["after"] = _compare([d["single_agent"]["after"] for d in details],
                                       [d["multi_agent"]["after"] for d in details])

    _print_table(summary, comparison, len(details), repair_rounds)
    report = {"split": split, "n_problems": len(details), "n_mutants": sum(len(p["mutants"]) for p in problems),
              "prompt_version": prompts.PROMPT_VERSION, "prompt_variant": prompt_variant,
              "context_mode": context_mode, "context_sha256": context_fingerprint(), "code_sha256": code_fingerprints(),
              "prompts_sha256": prompts_fingerprint(prompt_variant),
              "git_commit": _git_commit(), "repair_rounds": repair_rounds, "stub": stub,
              "summary": summary, "comparison": comparison, "details": details}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n✅ Détails sauvegardés dans {output} (commit {report['git_commit']}, "
          f"prompts {report['prompts_sha256']}, variante {prompt_variant}, contexte {context_mode})")
    return report


def _fmt(block: dict) -> str:
    low, high = block["valid_ci95"]
    return (f"{block['passes_correct']}/{block['n']} | {block['valid']}/{block['n']} [{low:.0f}–{high:.0f} %] "
            f"| {block['mean_mutation_score']:.2f}")


def _print_table(summary: dict, comparison: dict, n: int, repair_rounds: int) -> None:
    print(f"\n| Mode | Passe sur le code correct | Détecte les 3 bugs [IC 95 %] | Score de détection moyen "
          f"| Appels | Tokens in / out | Latence (ms) |   (sur {n} fonctions)")
    print("|---|---|---|---|---|---|---|")
    print(f"| squelette sans modèle | {_fmt(summary['skeleton'])} | - | - | - |")
    for mode in MODES:
        s = summary[mode]
        print(f"| {mode} | {_fmt(s['before'])} | {s['avg_llm_calls']} | {s['avg_input_tokens']} / "
              f"{s['avg_output_tokens']} | {s['avg_latency_ms']} |")
        if repair_rounds > 0:
            print(f"| {mode} + correction | {_fmt(s['after'])} | +{s['repair_extra_calls']} appels au total "
                  f"| +{s['repair_extra_tokens']} tokens | +{s['repair_extra_latency_s']} s |")
    if "skeleton_repair" in summary:
        s = summary["skeleton_repair"]
        print(f"| squelette + correction (sans génération) | {_fmt(s['after'])} | +{s['repair_extra_calls']} appels au total "
              f"| +{s['repair_extra_tokens']} tokens | +{s['repair_extra_latency_s']} s |")
    c = comparison["before"]
    print(f"\nSingle contre multi (score de détection, par fonction) : single meilleur {c['single_better']}, "
          f"multi meilleur {c['multi_better']}, égalités {c['ties']}, test des signes p = {c['sign_test_p']}")
    if c["sign_test_p"] > 0.05:
        print("→ Différence non démontrée (p > 0,05) : ne pas conclure qu'un mode est meilleur.")


if __name__ == "__main__":
    evaluate_v2()
