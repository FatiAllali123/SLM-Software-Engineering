"""E2 : contexte complet (F) contre contexte réduit (R), par agent.

Protocole : app/docs/PREREGISTRATION_E2_AGENTS.md. Aucun fichier surveillé n'est modifié.

    python -m agents.evaluate_e2 run            # vrai modèle (Run 1, bf16)
    python -m agents.evaluate_e2 run --stub     # essai à blanc, sans modèle
    python -m agents.evaluate_e2 score DOSSIER  # après la notation manuelle
"""
import argparse
import ast
import csv
import json
import random
from pathlib import Path

from .analysis import run_analysis
from .debugging import run_debugging
from .documentation import run_documentation
from .eval_set_v2 import problems_for
from .eval_stats import sign_test
from .evaluate_quality import check_runner
from .evaluate_v2 import _git_commit, _subprocess_runner, context_fingerprint, score_tests
from .hardening import guard_prompt_code
from .llm_client_stub import LLMClientStub
from .pipeline import reduce_context
from .provenance import code_fingerprints
from .review import run_review

SOURCE_TESTS = Path("app/docs/data/v2_test.json")
GRADED = ("analysis", "review", "documentation")
ARMS = ("F", "R")
SEED = 42


def strip_docstrings(code: str) -> str:
    tree = ast.parse(code)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and ast.get_docstring(node):
            node.body = node.body[1:] or [ast.Pass()]
    return ast.unparse(tree)


def remove_copies(tests: str, code: str) -> str:
    """Retire des tests les copies du code visé : sinon le bras R reverrait le corps des fonctions."""
    kinds = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    names = {n.name for n in ast.parse(code).body if isinstance(n, kinds)}
    try:
        tree = ast.parse(tests)
    except SyntaxError:
        return tests
    tree.body = [n for n in tree.body if not (isinstance(n, kinds) and n.name in names)]
    return ast.unparse(tree)


class ReducedCodeClient:
    """Bras R du débogage : remplace le code dans le prompt ; les tests tournent sur le code complet."""

    def __init__(self, llm, code: str):
        self.llm, self.code = llm, code

    def generate(self, prompt: str, max_new_tokens: int = 512, temperature: float = 0.0):
        if self.code not in prompt:
            raise ValueError("Code introuvable dans le prompt de débogage.")
        return self.llm.generate(prompt.replace(self.code, reduce_context(self.code), 1),
                                 max_new_tokens=max_new_tokens, temperature=temperature)


class Checked:
    """Vérifie la précision annoncée par le modèle à chaque appel."""

    def __init__(self, llm):
        self.llm = llm

    def generate(self, prompt: str, max_new_tokens: int = 512, temperature: float = 0.0):
        response = self.llm.generate(prompt, max_new_tokens=max_new_tokens, temperature=temperature)
        if response.precision not in ("bf16", "bfloat16"):
            raise RuntimeError(f"Précision {response.precision!r} : le protocole demande bf16 (GPU).")
        return response


def _graded_row(agent: str, problem: dict, arm: str, llm) -> dict:
    code = problem["code"]
    if agent == "documentation":
        code = strip_docstrings(code)
    reduced = reduce_context(code) if arm == "R" else None
    prompt_code = guard_prompt_code(reduced, code, False)
    run = {"analysis": run_analysis, "review": run_review, "documentation": run_documentation}[agent]
    response = run(code, llm, prompt_code=prompt_code)
    answer = response.result if agent == "documentation" else json.loads(response.result)["summary"]
    return {"agent": agent, "name": problem["name"], "arm": arm, "code": code, "answer": answer,
            "input_tokens": response.tokens_in, "output_tokens": response.tokens_out,
            "latency_s": response.latency_s}


def _debug_row(problem: dict, tests: str, arm: str, llm) -> dict:
    client = llm if arm == "F" else ReducedCodeClient(llm, problem["code"])
    response = run_debugging(problem["code"], tests, client, _subprocess_runner, 2)
    outcome = json.loads(response.result)
    return {"agent": "debugging", "name": problem["name"], "arm": arm, "status": outcome["status"],
            "tests": outcome["tests"], "score": score_tests(outcome["tests"], problem)["mutation_score"],
            "input_tokens": response.tokens_in, "output_tokens": response.tokens_out,
            "latency_s": response.latency_s}


def run(stub: bool, force: bool) -> Path:
    out = Path("results/e2_stub" if stub else "app/docs/data/e2")
    if (out / "raw.json").exists() and not (force or stub):
        raise SystemExit(f"{out} existe déjà : utilise --force et explique pourquoi dans le rapport.")
    check_runner()
    if stub:
        llm = LLMClientStub()
    else:
        from llm.backends.qwen_run1 import QwenRun1Backend
        from models.llm_client import RealLLMClient
        llm = Checked(RealLLMClient(QwenRun1Backend()))

    saved = {d["name"]: d["single_agent"] for d in json.loads(SOURCE_TESTS.read_text(encoding="utf-8"))["details"]}
    rows = []
    for problem in problems_for("test"):
        print(problem["name"], flush=True)
        for agent in GRADED:
            rows += [_graded_row(agent, problem, arm, llm) for arm in ARMS]
        start = saved[problem["name"]]
        if not start["before"]["passes_correct"]:
            tests = remove_copies(start["tests"], problem["code"])
            if not _subprocess_runner(tests, problem["code"]).passed:
                rows += [_debug_row(problem, tests, arm, llm) for arm in ARMS]

    out.mkdir(parents=True, exist_ok=True)
    meta = {"stub": stub, "git_commit": _git_commit(), "context_sha256": context_fingerprint(),
            "code_sha256": code_fingerprints(), "seed": SEED}
    (out / "raw.json").write_text(json.dumps({"meta": meta, "rows": rows}, ensure_ascii=False, indent=1),
                                  encoding="utf-8")

    graded = [(i, r) for i, r in enumerate(rows) if r["agent"] in GRADED]
    random.Random(SEED).shuffle(graded)
    with open(out / "notation_aveugle.csv", "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(["id", "agent", "fonction", "code", "reponse", "note"])
        for i, r in graded:
            answer = r["answer"]
            if answer.startswith(("=", "+", "-", "@")):  # évite qu'Excel lise une formule
                answer = "'" + answer
            writer.writerow([i, r["agent"], r["name"], r["code"], answer, ""])
    print(f"Terminé : {out}/raw.json et {out}/notation_aveugle.csv")
    return out


def score(out: Path, graded_csv: Path) -> None:
    rows = json.loads((out / "raw.json").read_text(encoding="utf-8"))["rows"]
    with open(graded_csv, newline="", encoding="utf-8-sig") as f:
        first = f.readline()
        f.seek(0)
        for line in csv.DictReader(f, delimiter=";" if ";" in first else ","):
            if line["note"].strip() not in ("0", "1", "2"):
                raise SystemExit(f"Note manquante ou invalide à l'id {line['id']} (attendu : 0, 1 ou 2).")
            rows[int(line["id"])]["score"] = int(line["note"]) / 2
    missing = sum("score" not in r for r in rows)
    if missing:
        raise SystemExit(f"{missing} réponses sans note.")

    table = ["| Agent | n | Tokens F | Tokens R | Entrée | Score F | Score R | p | Latence F/R (s) | R retenu ? |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for agent in (*GRADED, "debugging"):
        f_rows, r_rows = ([x for x in rows if x["agent"] == agent and x["arm"] == a] for a in ARMS)
        n = len(f_rows)
        if not n:
            continue
        mean = lambda xs, k: sum(x[k] for x in xs) / len(xs)
        tf, tr = mean(f_rows, "input_tokens"), mean(r_rows, "input_tokens")
        sf, sr = mean(f_rows, "score"), mean(r_rows, "score")
        pairs = list(zip(f_rows, r_rows, strict=True))
        better_f = sum(a["score"] > b["score"] for a, b in pairs)
        better_r = sum(b["score"] > a["score"] for a, b in pairs)
        p = sign_test(better_f, better_r)
        ratio = tr / tf if tf else 1.0
        keep = ratio <= 0.70 and sf - sr <= 0.10 + 1e-9 and not (p < 0.05 and better_f > better_r)
        table.append(f"| {agent} | {n} | {tf:.0f} | {tr:.0f} | {100 * (ratio - 1):+.0f} % | {sf:.2f} | {sr:.2f} "
                     f"| {p:.3f} | {mean(f_rows, 'latency_s'):.1f} / {mean(r_rows, 'latency_s'):.1f} "
                     f"| {'oui' if keep else 'non'} |")
    text = "\n".join(table) + "\n"
    (out / "resultats.md").write_text(text, encoding="utf-8")
    print(text)


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("--stub", action="store_true")
    r.add_argument("--force", action="store_true")
    s = sub.add_parser("score")
    s.add_argument("folder", type=Path)
    s.add_argument("--graded", type=Path)
    args = parser.parse_args()
    if args.command == "run":
        run(args.stub, args.force)
    else:
        score(args.folder, args.graded or args.folder / "notation_aveugle.csv")


if __name__ == "__main__":
    main()
