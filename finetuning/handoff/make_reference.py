"""Build reference_run1.json from the Run 1 evaluation result files."""
import argparse, json, sys
import pandas as pd

BENCH_IDS = ["P1", "P2", "P7", "P9", "P10", "P13", "P14"]
HE_IDS = ["HumanEval/0", "HumanEval/6"]
SEC_IDS = ["V2"]

ap = argparse.ArgumentParser()
ap.add_argument("--bench", required=True, help="Run 1 CSV with the 15 prompts")
ap.add_argument("--humaneval", required=True, help="Run 1 HumanEval JSON")
ap.add_argument("--security", required=True, help="Run 1 CSV with V1-V9")
ap.add_argument("--filter-col", help="column that identifies the precision, e.g. variant")
ap.add_argument("--filter-val", help="value to keep, e.g. bf16")
ap.add_argument("--out", default="finetuning/handoff/reference_run1.json")
a = ap.parse_args()

def load_csv(path):
    df = pd.read_csv(path)
    if a.filter_col:
        if a.filter_col not in df.columns:
            sys.exit(f"{path}: no column {a.filter_col}. Columns: {list(df.columns)}")
        df = df[df[a.filter_col].astype(str) == a.filter_val]
    for c in ("id", "response"):
        if c not in df.columns:
            sys.exit(f"{path}: no column '{c}'. Columns: {list(df.columns)}")
    return df

def take(df, ids, path):
    out = {}
    for i in ids:
        rows = df[df["id"] == i]
        if len(rows) != 1:
            sys.exit(f"{path}: expected 1 row for {i}, found {len(rows)}. Use --filter-col/--filter-val.")
        out[i] = str(rows.iloc[0]["response"])
    return out

ref = {}
ref.update(take(load_csv(a.bench), BENCH_IDS, a.bench))
ref.update(take(load_csv(a.security), SEC_IDS, a.security))

he = json.load(open(a.humaneval, encoding="utf-8"))
details = he["details"] if isinstance(he, dict) and "details" in he else he
by_id = {d["task_id"]: d for d in details}
for t in HE_IDS:
    if t not in by_id or "response" not in by_id[t]:
        sys.exit(f"{a.humaneval}: missing {t} or its 'response' field")
    ref[t] = str(by_id[t]["response"])

json.dump(ref, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(f"-> {a.out}  ({len(ref)} answers)")