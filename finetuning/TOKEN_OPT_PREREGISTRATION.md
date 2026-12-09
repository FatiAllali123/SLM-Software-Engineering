# Token optimization experiments: design and pre-registration (DRAFT)

*Project: Efficient Small Language Models for Intelligent Software Engineering, Testing and DevOps · Owner: fine-tuning lead (A) · Status: **DRAFT, to be reviewed and committed BEFORE any run***

## 0. Rules for this document

- This file is committed to the repository before any experiment is run. The commit hash is the proof of the date.
- After that commit, nothing in sections 2 to 6 changes. A change is only allowed as a dated amendment in section 10, with the reason, and only if no result has been seen yet.
- Every condition below is reported, including the ones that do not meet the criteria. A negative result is a valid result.
- Every number in the report comes from a result file in the repository.

## 1. Questions

These correspond to the PDF's token-optimization step and its ablations: standard vs optimized prompting, full vs reduced context, measuring tokens, latency, memory and cost.

- **Q-T1 (prompt optimization):** how many output tokens can a short instruction save, and does correctness suffer?
- **Q-T2 (context reduction):** how many input tokens can a simple reduction of the code context save, and what does it cost in task success?

Both are asked for the **Run 1 model** (main) and for the **base model** (control).

## 2. Fixed setup (identical in every condition)

- Models: base = `Qwen/Qwen2.5-Coder-1.5B-Instruct` in bf16. Run 1 = the same base with the Run 1 adapter merged (`merge_and_unload()`), as validated by the handoff check.
- Decoding: greedy (`do_sample=False`), `max_new_tokens=512`, batch size 1, `CUDA_VISIBLE_DEVICES=0`, Kaggle Tesla T4.
- No system message of our own. The chat template and the base tokenizer are used as in the earlier evaluations.
- **All conditions of one model run in the same Kaggle session**, after one warm-up call, so that timings are comparable. Library versions are saved with the results.
- Same code extraction and test execution helpers (`utils/extract.py`, `utils/safe_exec.py`) as before.
- Data: HumanEval, all 164 problems, and the 15 custom prompts (P1 to P15). The standard condition is re-run in the same session, not copied from older results.

## 3. Experiment E1: prompt optimization

### Conditions (texts frozen now)

- **S (standard):** the existing prompts, unchanged.
- **O1 (code only):** the following sentence is appended to the user prompt for tasks whose answer is code (code generation, completion, refactoring, test generation, HumanEval): *Respond with only the code in a single Python code block. Do not add any explanation.* Other tasks stay unchanged in O1.
- **O2 (concise):** the following sentence is appended to the user prompt of all tasks: *Be concise: give the answer first, then use at most three sentences of explanation.*

No other variant will be tested. The wording is not changed after any result has been seen.

### Measurements

Per task and per condition: input tokens, output tokens, time to first token, latency, tokens per second, peak GPU memory, and estimated cost per task (same formula as the analysis notebook, with the same labelled assumptions). Correctness: HumanEval-164 pass count, and the automatic checks of P1 to P6.

The quality of P7 to P15 (bug detection, explanation, refactoring, test generation) is **not graded** in this experiment. Token savings on these tasks are reported without any quality claim.

### Criteria (a variant is accepted only if all three hold)

- **T1 (saving):** mean output tokens on the 15 prompts is at most **70 %** of condition S.
- **T2 (correctness):** HumanEval-164 passes are at least **(passes in S minus 3)**.
- **T3 (automatic checks):** P1 to P6 automatic passes are at least those of S.

The criteria are evaluated for Run 1. The base model gets the same criteria as a control. Latency differences below **5 %** are treated as noise and not interpreted.

### Expectations (not results)

I expect O1 to save the most tokens on code tasks. I do not know whether correctness will go up, stay level or go down. This is a hypothesis to test.

## 4. Experiment E2: context reduction

This experiment only makes sense on tasks with a long input. The 15 custom prompts are short (about 50 to 80 input tokens), so it uses the **bug-fixing tasks of the SE-Tasks benchmark** (`tools/se_bench.py`).

- **F (full):** the code context exactly as in the existing benchmark.
- **R1 (lossless-style):** comments, docstrings and blank lines removed from the code context.
- **R2 (targeted):** only the function(s) that the failing test calls, plus imports and signatures of the other functions. The rule must be coded and committed before the run.

Measurements: input tokens, time to first token, latency, peak GPU memory, and task success as scored by `se_bench.py`, with a confidence interval.

**Criteria (thresholds to be completed before the run, once the number of items is known):**

- **C1:** input tokens at most 70 % of F.
- **C2:** success rate lower than F by at most \_\_\_ points, judged with the confidence interval.
- **C3:** latency lower than F by more than the 5 % noise threshold.

E2 is run only if time allows after E1. If it is dropped, say so in the report.

## 5. Analysis plan

- Paired comparison on HumanEval-164 with McNemar's test, as in the earlier runs.
- Token savings reported as a mean with a bootstrap confidence interval over tasks.
- One results table with every condition and both models, including conditions that fail the criteria.
- The accepted variant, if any, is stated for Run 1. The base model results are reported as a control, not as a second decision.

## 6. Declared limitations

- Only two prompt variants, written once. No search for a better prompt.
- No quality grading of P7 to P15 in E1.
- Context reductions are simple heuristics.
- One GPU type, one library environment, 164 HumanEval problems. Small differences are not significant.
- Cost is an estimate (the Kaggle GPU is free) and energy is not measured here.

## 7. Compute plan

E1 needs six HumanEval-164 runs (two models times three conditions) plus the 15 prompts per condition. I estimate one to two hours of T4 time in total. This is an estimate, not a measurement.

## 8. Deliverables

A notebook for E1 (and E2 if run), result files under `finetuning/results/token_opt/`, a version file, and a short README section with the results table.

## 9. Sign-off

- Written by: \_\_\_\_\_\_\_\_  Reviewed by: \_\_\_\_\_\_\_\_
- Committed on: \_\_\_\_\_\_\_\_  Commit hash: \_\_\_\_\_\_\_\_

## 10. Amendments (dated, only before any result has been seen)

| Date | Change | Reason |
| --- | --- | --- |
|  |  |  |
