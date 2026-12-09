"""Merge the 7 P-prompt answers (B's CSV) with the 3 extra answers (B's client_output.json)."""
import json, sys
import pandas as pd

P = ["P1", "P2", "P7", "P9", "P10", "P13", "P14"]
NEED = ["HumanEval/0", "HumanEval/6", "V2"]
csv_path, json_path, out_path = sys.argv[1:4]

b = pd.read_csv(csv_path).set_index("id")
res = {p: str(b.loc[p, "run1_response"]) for p in P}
extra = json.load(open(json_path, encoding="utf-8"))
missing = [k for k in NEED if k not in extra]
if missing:
    sys.exit(f"Missing {missing} in {json_path}. Keys found: {list(extra)}")
for k in NEED:
    res[k] = extra[k]
json.dump(res, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(f"-> {out_path} ({len(res)} answers)")