"""Regenerates every figure of the fine-tuning README from the measured values (copied from results/ and the README tables).
    python tools/make_figures.py --out figures
Requires matplotlib. Confidence intervals are Wilson 95% intervals computed here."""
import argparse, math, os
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

ap = argparse.ArgumentParser(); ap.add_argument("--out", default="figures"); a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
C = {"base": "#4C78A8", "run1": "#F58518", "run2a": "#B79A20", "run3": "#E45756", "alpha": "#B279A2", "ok": "#54A24B", "grey": "#9D9D9D"}
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.alpha": .25, "figure.dpi": 150})

def wilson(k, n, z=1.96):
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return 100 * (c - h), 100 * (c + h)
def save(fig, name): fig.tight_layout(); fig.savefig(os.path.join(a.out, name), bbox_inches="tight"); plt.close(fig); print("saved", name)

# 1. HumanEval-164 (dot plot with Wilson intervals: no truncated bars)
runs = [("Base", 116, C["base"]), ("Run 1\n(lr 2e-4, code)", 114, C["run1"]), ("Run 2A\n(lr 1e-4)", 110, C["run2a"]), ("Run 3 x0.5\n(adapter scaled)", 110, C["alpha"]), ("Run 3\n(task mix)", 102, C["run3"])]
fig, ax = plt.subplots(figsize=(8, 4.2))
for i, (n, k, c) in enumerate(runs):
    lo, hi = wilson(k, 164); v = 100 * k / 164
    ax.errorbar(i, v, yerr=[[v - lo], [hi - v]], fmt="o", color=c, ecolor=c, elinewidth=2.4, capsize=6, markersize=9)
    ax.text(i + .12, v, f"{k}/164\n{v:.1f} %", ha="left", va="center", fontsize=9)
ax.axhline(100 * 116 / 164, color=C["base"], ls="--", lw=1, alpha=.7); ax.text(-.45, 100 * 116 / 164 + .6, "base", color=C["base"], fontsize=8)
ax.axhline(100 * 108 / 164, color="black", ls=":", lw=1); ax.text(-.45, 100 * 108 / 164 - 1.6, "C1 threshold: 108/164", fontsize=8)
ax.set_xticks(range(5)); ax.set_xticklabels([r[0] for r in runs]); ax.set_xlim(-.5, 4.9); ax.set_ylim(50, 82); ax.set_ylabel("HumanEval pass@1, greedy (%)")
ax.set_title("HumanEval, all 164 problems (point = result, line = Wilson 95 % interval)"); save(fig, "fig1_humaneval164.png")

# 2. Output tokens
fig, axs = plt.subplots(1, 2, figsize=(9, 3.8))
names = ["Base", "Run 1", "Run 2A", "Run 3"]; cols = [C["base"], C["run1"], C["run2a"], C["run3"]]
for ax, vals, title in ((axs[0], [229.6, 149.6, 154.0, 94.3], "15 varied prompts"), (axs[1], [164.1, 183.6, 181.4, 156.6], "HumanEval (164 problems)")):
    b = ax.bar(names, vals, color=cols)
    for r, v in zip(b, vals): ax.text(r.get_x() + r.get_width() / 2, v + 3, f"{v:.1f}\n({100 * (v / vals[0] - 1):+.0f} %)" if v != vals[0] else f"{v:.1f}", ha="center", fontsize=8.5)
    ax.set_title(title); ax.set_ylim(0, max(vals) * 1.25); ax.set_ylabel("mean output tokens")
fig.suptitle("Fine-tuning shortens varied answers but not code completion", y=1.02); save(fig, "fig2_tokens.png")

# 3. Adapter strength curve
fig, axs = plt.subplots(1, 2, figsize=(9.5, 3.9)); al = [0, .5, 1]; he = [116, 110, 102]
for x, k in zip(al, he):
    lo, hi = wilson(k, 164); axs[0].errorbar(x, 100 * k / 164, yerr=[[100 * k / 164 - lo], [hi - 100 * k / 164]], fmt="o", color=C["run3"], capsize=4)
axs[0].plot(al, [100 * k / 164 for k in he], color=C["run3"], alpha=.5); axs[0].set_xticks(al); axs[0].set_xticklabels(["0\n(base)", "0.5", "1\n(Run 3)"])
axs[0].set_xlabel("strength of the Run 3 adapter"); axs[0].set_ylabel("HumanEval-164 pass@1 (%)"); axs[0].set_title("Correctness falls as the adapter grows")
axs[1].plot(al, [0.0, 17.7, 28.7], "o-", color=C["ok"], label="strict: plain asserts required"); axs[1].plot(al, [50.6, 17.7, 28.7], "s--", color=C["run3"], label="lenient: unittest / pytest accepted")
axs[1].set_xticks(al); axs[1].set_xticklabels(["0\n(base)", "0.5", "1\n(Run 3)"]); axs[1].set_xlabel("strength of the Run 3 adapter"); axs[1].set_ylabel("valid generated tests (%)"); axs[1].legend(fontsize=8, loc="lower center")
axs[1].set_title("The strict gain is a format effect"); save(fig, "fig3_adapter_strength.png")

# 4. SE tasks (corrected scoring)
labels = ["Bug fix\n(145)", "Valid tests\nstrict", "Valid tests\nlenient", "Mutation\nstrict", "Mutation\nlenient", "Docstring\nOK (82)"]; base_v = [43.4, 0.0, 50.6, 0.0, 45.3, 22.0]; r3_v = [49.0, 28.7, 28.7, 28.3, 28.3, 40.2]
fig, ax = plt.subplots(figsize=(9, 4)); x = range(len(labels)); w = .38
ax.bar([i - w / 2 for i in x], base_v, w, label="Base", color=C["base"]); ax.bar([i + w / 2 for i in x], r3_v, w, label="Run 3", color=C["run3"])
for i, (b, r) in enumerate(zip(base_v, r3_v)): ax.text(i - w / 2, b + 1, f"{b:.1f}", ha="center", fontsize=8); ax.text(i + w / 2, r + 1, f"{r:.1f}", ha="center", fontsize=8)
ax.set_xticks(list(x)); ax.set_xticklabels(labels); ax.set_ylabel("%"); ax.set_ylim(0, 62); ax.legend(); ax.set_title("SE-Tasks benchmark, corrected scoring (164 HumanEval-based items)"); save(fig, "fig4_se_tasks.png")

# 5. Quantization
var = ["bf16", "fp16", "INT8", "nf4"]; fig, axs = plt.subplots(1, 3, figsize=(11, 3.8)); w = .38; x = range(4)
for ax, (b, f), t in ((axs[0], ([3.12, 3.12, 1.81, 1.20], [3.11, 3.11, 1.81, 1.20]), "Peak GPU memory (GB)"), (axs[1], ([25.9, 26.1, 6.6, 19.0], [25.2, 26.1, 6.6, 19.0]), "Generation speed (tokens/s)"),
                      (axs[2], ([229.6, 219.3, 231.9, 235.9], [149.6, 148.4, 144.1, 177.1]), "Mean output tokens (15 prompts)")):
    ax.bar([i - w / 2 for i in x], b, w, color=C["base"], label="Base"); ax.bar([i + w / 2 for i in x], f, w, color=C["run1"], label="Run 1")
    ax.set_xticks(list(x)); ax.set_xticklabels(var); ax.set_title(t, fontsize=10)
axs[0].legend(fontsize=8); fig.suptitle("Quantization behaves the same for the base and the fine-tuned model", y=1.03); save(fig, "fig5_quantization.png")

# 6. Security
fig, axs = plt.subplots(1, 3, figsize=(11.5, 3.8)); x = range(4)
axs[0].bar([i - w / 2 for i in x], [1.00, .83, 1.00, .83], w, color=C["base"], label="Base"); axs[0].bar([i + w / 2 for i in x], [.33, .50, .50, .67], w, color=C["run1"], label="Run 1")
axs[0].set_xticks(list(x)); axs[0].set_xticklabels(var); axs[0].set_ylim(0, 1.1); axs[0].set_title("V1-V9: recall (6 vulnerable prompts)", fontsize=10); axs[0].legend(fontsize=8)
axs[1].bar([0 - w / 2, 1 - w / 2], [5, 10], w, color=C["base"]); axs[1].bar([0 + w / 2, 1 + w / 2], [5, 8], w, color=C["run1"])
axs[1].set_xticks([0, 1]); axs[1].set_xticklabels(["found (of 15 vulnerable)", "false alarms (of 15 safe)"], fontsize=8); axs[1].set_title("V10-V39 (bf16)", fontsize=10)
axs[2].bar([0 - w / 2, 1 - w / 2], [11, 12], w, color=C["base"]); axs[2].bar([0 + w / 2, 1 + w / 2], [7, 9], w, color=C["run1"])
axs[2].set_xticks([0, 1]); axs[2].set_xticklabels(["found (of 21 vulnerable)", "false alarms (of 18 safe)"], fontsize=8); axs[2].set_title("All 39 prompts (bf16)", fontsize=10)
fig.suptitle("Security detection: both models are weak, differences are not significant", y=1.03); save(fig, "fig6_security.png")

# 7. Training loss
fig, axs = plt.subplots(1, 2, figsize=(9.5, 3.8), gridspec_kw={"width_ratios": [1.3, 1]})
axs[0].plot([0, 125, 250, 375], [.3465, .3136, .3081, .3060], "o-", color=C["run1"], label="Run 1 (lr 2e-4)"); axs[0].plot([375], [.3085], "s", color=C["run2a"], label="Run 2A final (lr 1e-4)")
axs[0].set_xlabel("optimizer step"); axs[0].set_ylabel("validation loss (300 examples)"); axs[0].legend(fontsize=8); axs[0].set_title("Run 1: 80 % of the drop in 125 steps")
axs[1].bar(["before", "after"], [.4205, .2940], color=[C["grey"], C["run3"]]); [axs[1].text(i, v + .006, f"{v:.3f}", ha="center") for i, v in enumerate([.4205, .2940])]
axs[1].set_title("Run 3 (mixed validation set,\nnot comparable)", fontsize=10); axs[1].set_ylim(0, .5); save(fig, "fig7_training_loss.png")

# 8. Run 3 data mix and decontamination
tasks = [("code generation", 3000, "A"), ("unit tests", 1900, "B"), ("bug fix", 1139, "C"), ("refactoring", 761, "C"), ("security review (vuln.)", 336, "D"), ("security review (safe)", 347, "D"),
         ("docstrings", 475, "F"), ("code explanation", 475, "F"), ("Dockerfile", 475, "E"), ("GitHub Actions", 475, "E")]
sc = {"A": "#4C78A8", "B": "#F58518", "C": "#54A24B", "D": "#E45756", "E": "#B279A2", "F": "#9D755D"}
fig, axs = plt.subplots(1, 2, figsize=(11, 4.2), gridspec_kw={"width_ratios": [1.2, 1]})
axs[0].barh([t[0] for t in tasks][::-1], [t[1] for t in tasks][::-1], color=[sc[t[2]] for t in tasks][::-1]); axs[0].set_xlabel("training examples (total 9,383)"); axs[0].set_title("Run 3 mix")
[axs[0].text(t[1] + 30, len(tasks) - 1 - i, str(t[1]), va="center", fontsize=8) for i, t in enumerate(tasks)]
src = ["A Magicoder\n(Run 1 rows)", "B OpenCodeInstruct\n(tests)", "C CommitPackFT", "D CyberNative", "E stack-v3-devops", "F docstrings", "F explanations"]
rem = [100 * 78 / 6000, 100 * 3503 / 6000, 100 * 159 / 3854, 100 * 115 / 848, 100 * 1 / 4000, 100 * 604 / 2000, 100 * 29 / 2140]
axs[1].barh(src[::-1], rem[::-1], color="#888"); [axs[1].text(v + .8, i, f"{v:.1f} %", va="center", fontsize=8) for i, v in enumerate(rem[::-1])]
axs[1].set_xlabel("% of candidates removed (overlap with eval texts, secrets, bad text)"); axs[1].set_title("Decontamination removes up to 58 %"); save(fig, "fig8_run3_data.png")

# 9. Token optimisation (E1)
fig, axs = plt.subplots(1, 2, figsize=(10, 3.9)); conds = ["S", "O1", "O2"]; w = .38
axs[0].bar([i - w / 2 for i in range(3)], [229.6, 87.0, 132.9], w, color=C["base"], label="Base"); axs[0].bar([i + w / 2 for i in range(3)], [149.6, 74.8, 134.3], w, color=C["run1"], label="Run 1")
axs[0].set_xticks(range(3)); axs[0].set_xticklabels(conds); axs[0].set_ylabel("mean output tokens (15 prompts)"); axs[0].legend(fontsize=8); axs[0].set_title("Prompt instructions cut tokens...")
axs[1].plot(range(3), [116, 106, 111], "o-", color=C["base"], label="Base"); axs[1].plot(range(3), [114, 106, 109], "s-", color=C["run1"], label="Run 1")
axs[1].axhline(113, color=C["base"], ls=":", lw=1); axs[1].axhline(111, color=C["run1"], ls=":", lw=1); axs[1].set_ylim(100, 120)
axs[1].set_xticks(range(3)); axs[1].set_xticklabels(conds); axs[1].set_ylabel("HumanEval-164 passed"); axs[1].legend(fontsize=8); axs[1].set_title("...but cost correctness (dotted = T2 floor: S minus 3)"); save(fig, "fig9_token_optimization.png")
