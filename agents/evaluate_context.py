"""Contexte complet contre réduit pour les agents d'analyse, de revue et de documentation.

La génération de tests a déjà son ablation (`evaluate_ablation`). Ici les sorties sont du texte : il n'y a pas de
score de qualité automatique. Hypothèses fixées avant le premier lancement avec le modèle :
- H1 : le contexte réduit (signatures seules) baisse les tokens d'entrée ;
- H2 : il fait aussi citer au modèle des noms absents du code plus souvent (indice d'invention, pas un taux
  d'hallucination : seuls les noms entre `accents graves` sont vérifiés).
L'agent de documentation n'appelle le modèle que pour les fonctions sans docstring : pour lui seul, les docstrings
sont retirées du code (dans les deux contextes).
Les sorties complètes sont gardées pour une relecture humaine.

Usage : LLM_BACKEND=auto python -m agents.evaluate_context     (sans modèle : --stub, chiffres simulés)
"""
import argparse
import ast
import builtins
import json
import keyword
import re
import sys
from pathlib import Path

from .eval_set_v2 import problems_for
from .llm_protocol import LLMClient
from .pipeline import run_pipeline

TASKS = ("analyze", "review", "documentation")
CONTEXTS = ("full", "reduced")
_QUOTED = re.compile(r"`([A-Za-z_]\w*)(?:\(\))?`")
_WORD = re.compile(r"[A-Za-z_]\w*")


def unknown_names(output: str, code: str) -> list[str]:
    """Noms cités entre accents graves qui n'existent ni dans le code complet ni dans Python."""
    known = set(_WORD.findall(code)) | set(dir(builtins)) | set(keyword.kwlist)
    return sorted(set(_QUOTED.findall(output)) - known)


def without_docstrings(code: str) -> str:
    tree = ast.parse(code)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and ast.get_docstring(node):
            node.body = node.body[1:] or [ast.Pass()]
    return ast.unparse(tree)


class _Recorder:
    def __init__(self, llm: LLMClient):
        self.llm, self.outputs, self.model = llm, [], ""

    def generate(self, prompt: str, *args, **kwargs):
        response = self.llm.generate(prompt, *args, **kwargs)
        self.outputs.append(response.text)
        self.model = getattr(response, "model_name", "")
        return response


def evaluate(llm: LLMClient, split: str = "test") -> dict:
    rows = []
    for problem in problems_for(split):
        print(f"Traitement de {problem['name']}…", flush=True)
        for task in TASKS:
            for context in CONTEXTS:
                recorder = _Recorder(llm)
                code = without_docstrings(problem["code"]) if task == "documentation" else problem["code"]
                metrics = run_pipeline(task, code, "python", "single_agent", recorder,
                                       context_mode=context)["metrics"]
                output = "\n".join(recorder.outputs)
                rows.append({"name": problem["name"], "task": task, "context": context,
                             "input_tokens": metrics["input_tokens"], "output_tokens": metrics["output_tokens"],
                             "latency_ms": metrics["latency_ms"], "cites_function": problem["name"] in output,
                             "unknown_names": unknown_names(output, problem["code"]), "output": output,
                             "model": recorder.model})
    summary = []
    for task in TASKS:
        for context in CONTEXTS:
            group = [r for r in rows if r["task"] == task and r["context"] == context]
            mean = {key: round(sum(r[key] for r in group) / len(group), 1)
                    for key in ("input_tokens", "output_tokens", "latency_ms")}
            summary.append({"task": task, "context": context, "n": len(group), **mean,
                            "cites_function": sum(r["cites_function"] for r in group),
                            "with_unknown_names": sum(bool(r["unknown_names"]) for r in group)})
    return {"split": split, "models": sorted({r["model"] for r in rows if r["model"]}), "summary": summary, "rows": rows}


def to_markdown(report: dict) -> str:
    lines = ["# Contexte complet contre réduit (analyse, revue, documentation)", "",
             f"Modèle : {', '.join(report['models'])}. Jeu : {report['split']}.", "",
             "| Agent | Contexte | Tokens entrée | Tokens sortie | Latence (ms) | Cite la fonction | Nom inconnu |",
             "|---|---|---|---|---|---|---|"]
    lines += [f"| {s['task']} | {s['context']} | {s['input_tokens']} | {s['output_tokens']} | {s['latency_ms']} | "
              f"{s['cites_function']}/{s['n']} | {s['with_unknown_names']}/{s['n']} |" for s in report["summary"]]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Ablation du contexte pour trois agents.")
    parser.add_argument("--stub", action="store_true", help="faux modèle : vérifie que le script tourne")
    parser.add_argument("--output", help="fichier .json ; un .md du même nom est aussi écrit")
    parser.add_argument("--force", action="store_true", help="écraser un résultat existant (à justifier)")
    args = parser.parse_args(argv)
    from models.factory import get_llm_client
    output = Path(args.output or ("results/context_agents_stub.json" if args.stub
                                  else "app/docs/data/context_agents.json"))
    if output.exists() and not (args.stub or args.force):
        raise SystemExit(f"{output} existe déjà : --force pour relancer, et dis pourquoi dans le rapport.")
    llm = get_llm_client("stub" if args.stub else None)
    report = evaluate(llm)
    if not args.stub and any("stub" in name.lower() for name in report["models"]):
        raise SystemExit("C'est le faux modèle qui a répondu : définis LLM_BACKEND=auto.")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    output.with_suffix(".md").write_text(to_markdown(report), encoding="utf-8")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(to_markdown(report))


if __name__ == "__main__":
    main()
