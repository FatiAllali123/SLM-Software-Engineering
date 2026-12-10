"""Qualité du code généré : modèle de base contre Run 1 (adaptateur fusionné).

Même méthode que benchmarking/notebooks/analyse_complementaire.ipynb (mêmes constantes), appliquée aux sorties de la
condition standard (S) de l'expérience E1 : 164 problèmes HumanEval + 15 prompts, décodage glouton, même session.

Lancer depuis la racine du dépôt :  python finetuning/tools/code_quality.py
Dépendances : pip install radon pylint pandas numpy
"""
import json, os, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import version

import numpy as np
import pandas as pd
from radon.complexity import cc_visit
from radon.metrics import mi_visit

sys.path.insert(0, "benchmarking")
from utils.extract import extract_code
from utils.safe_exec import run_tests

IN_DIR = "finetuning/results/token_opt"
OUT_DIR = "finetuning/results/code_quality"
MODELS = {"base": "base", "ft_bf16": "Run 1"}

HEADER = "from typing import *\nimport math\n\n"
EXEC_TASKS = {"generation_code", "completion_code", "refactoring"}
QUALITY_TASKS = {"generation_code", "completion_code", "refactoring", "humaneval"}
PYLINT_DISABLE = "C0114,C0115,C0116,E0602"


def check_compile(code):
    try:
        compile(code, "<generated>", "exec")
        return True
    except Exception:
        return False


def pylint_score(code):
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "snippet.py")
        with open(path, "w", encoding="utf-8") as f:
            f.write(code.rstrip() + "\n")
        try:
            out = subprocess.run([sys.executable, "-m", "pylint", path, f"--disable={PYLINT_DISABLE}",
                                  "--exit-zero", "--score=y"],
                                 capture_output=True, text=True, timeout=120).stdout
        except subprocess.TimeoutExpired:
            return np.nan
    m = re.search(r"rated at (-?[\d.]+)/10", out)
    return float(m.group(1)) if m else np.nan


def radon_metrics(code):
    try:
        blocks = cc_visit(code)
        cc = float(np.mean([b.complexity for b in blocks])) if blocks else np.nan
        return cc, float(mi_visit(code, multi=True))
    except Exception:
        return np.nan, np.nan


def collect():
    rows = []
    for variant, name in MODELS.items():
        prompts = pd.read_csv(f"{IN_DIR}/e1_prompts_{variant}_S.csv")
        for _, r in prompts.iterrows():
            resp = str(r["response"])
            if "```" not in resp:
                continue                       # pas de code dans la réponse
            c = extract_code(resp)
            ok = check_compile(c)
            ex = None
            if r["task"] in EXEC_TASKS:
                ex = bool(ok and run_tests(HEADER + c, "pass", timeout=5)[0] == "pass")
            rows.append({"modele": name, "source": "prompts", "id": r["id"], "task": r["task"],
                         "code": c, "compile_ok": ok, "exec_ok": ex})
        he = json.load(open(f"{IN_DIR}/e1_humaneval164_{variant}_S.json", encoding="utf-8"))
        for det in he["details"]:
            c = extract_code(det["response"])
            ok = check_compile(c)
            ex = bool(ok and run_tests(HEADER + c, "pass", timeout=5)[0] == "pass")
            rows.append({"modele": name, "source": "humaneval", "id": det["task_id"], "task": "humaneval",
                         "code": c, "compile_ok": ok, "exec_ok": ex})
    return pd.DataFrame(rows)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    df = collect()
    s1 = df.groupby("modele").agg(
        reponses_avec_code=("id", "count"),
        compile_pct=("compile_ok", lambda s: 100 * s.mean()),
        exec_pct=("exec_ok", lambda s: 100 * s.dropna().astype(bool).mean() if s.notna().any() else np.nan))
    q = df[df["compile_ok"] & df["task"].isin(QUALITY_TASKS)].copy()
    with ThreadPoolExecutor(max_workers=4) as pool:
        q["pylint"] = list(pool.map(pylint_score, q["code"]))
    q[["cc", "mi"]] = [radon_metrics(c) for c in q["code"]]
    s2 = q.groupby("modele").agg(reponses_evaluees=("id", "count"), cc_moyen=("cc", "mean"),
                                 mi_moyen=("mi", "mean"), pylint_moyen=("pylint", "mean"))
    summary = s1.join(s2).round(2)
    summary.to_csv(f"{OUT_DIR}/code_quality_summary.csv")
    q.drop(columns=["code"]).to_csv(f"{OUT_DIR}/code_quality_detail.csv", index=False)
    meta = {"radon": version("radon"), "pylint": version("pylint"), "pandas": version("pandas"),
            "python": sys.version.split()[0], "pylint_disable": PYLINT_DISABLE,
            "inputs": "condition standard (S) de l'expérience E1 : HumanEval 164 + 15 prompts"}
    json.dump(meta, open(f"{OUT_DIR}/code_quality_meta.json", "w"), indent=2)
    print(summary.T.to_string())
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":      # obligatoire sous Windows (multiprocessing utilisé par safe_exec)
    main()
