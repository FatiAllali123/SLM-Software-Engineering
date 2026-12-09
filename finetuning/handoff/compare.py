import json, re, sys

norm = lambda s: re.sub(r"\s+", " ", s).strip()
ref = json.load(open(sys.argv[1], encoding="utf-8"))
out = json.load(open(sys.argv[2], encoding="utf-8"))
same = 0
for k in ref:
    if k not in out:
        print(f"{k}: MISSING"); continue
    a, b = norm(ref[k]), norm(out[k])
    if a == b:
        same += 1; print(f"{k}: identical")
    else:
        i = next((j for j, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        print(f"{k}: DIFFERENT at char {i}\n   ref: ...{a[max(0,i-40):i+40]}\n   out: ...{b[max(0,i-40):i+40]}")
print(f"\n{same}/{len(ref)} identical")