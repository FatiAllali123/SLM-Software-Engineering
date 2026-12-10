"""Compare B's integration CSV (column run1_response) with OUR Run 1 reference benchmark CSV."""
import re, sys
import pandas as pd

PROTOCOL_P = ["P1", "P2", "P7", "P9", "P10", "P13", "P14"]   # the P-prompts of the 10-prompt protocol

b = pd.read_csv(sys.argv[1])
ref = pd.read_csv(sys.argv[2]).set_index("id")
for c in ("id", "run1_response"):
    if c not in b.columns:
        sys.exit(f"Missing column {c}. Columns found: {list(b.columns)}")

norm = lambda s: re.sub(r"\s+", " ", str(s)).strip()
n = same = pn = psame = 0
for _, r in b.iterrows():
    pid = r["id"]
    if pid not in ref.index:
        continue
    ours, theirs = norm(ref.loc[pid, "response"]), norm(r["run1_response"])
    ok = ours == theirs
    n += 1; same += ok
    if pid in PROTOCOL_P:
        pn += 1; psame += ok
    flags = []
    if "reference_response" in b.columns and norm(r["reference_response"]) != ours:
        flags.append("her reference copy != our reference")
    if "run1_output_tokens" in b.columns and int(r["run1_output_tokens"]) != int(ref.loc[pid, "output_tokens"]):
        flags.append(f"tokens {int(r['run1_output_tokens'])} vs {int(ref.loc[pid, 'output_tokens'])}")
    line = f"{pid}: {'identical' if ok else 'DIFFERENT'}"
    if not ok:
        i = next((j for j, (x, y) in enumerate(zip(ours, theirs)) if x != y), min(len(ours), len(theirs)))
        line += f" at char {i}\n    ours:   ...{ours[max(0, i-40):i+40]}\n    theirs: ...{theirs[max(0, i-40):i+40]}"
    print(line + ("  [" + "; ".join(flags) + "]" if flags else ""))
print(f"\nAll 15 prompts: {same}/{n} identical")
print(f"Protocol P-prompts (7 of the 10): {psame}/{pn} identical")