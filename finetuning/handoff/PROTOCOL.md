# Handoff check: LLMClient + Run 1 adapter vs our evaluation

Question: does the backend produce the same answers as our evaluation notebook for the Run 1 adapter?

## Setup (must be identical on both sides)
- Base model: `Qwen/Qwen2.5-Coder-1.5B-Instruct`, bf16 (NOT the unsloth 4-bit copy used for training)
- Adapter: `finetuning/adapters/` loaded with `PeftModel.from_pretrained(base, adapter_path)`
- Prompt formatting: `tokenizer.apply_chat_template(messages, add_generation_prompt=True)`, with no system message of our own (`config.json` has no `qwen` entry in `no_think_models`)
- Greedy decoding (`do_sample=False`), `max_new_tokens=512`, batch size 1
- Hardware: Kaggle T4. Library versions recorded in the output file.

## Prompts (10)
P1, P2, P7, P9, P10, P13, P14, HumanEval/0, HumanEval/6, V2

## Reference answers
Taken from the Run 1 result files of our own evaluation (no new generation).

## Pass rule (written before running)
- PASS if at least 8 of 10 answers are identical after whitespace normalization AND every difference is explained.
- Otherwise FAIL: do not build on the adapter until the cause is found.

## Result
- Verdict: **PASS** (10/10 identical; the rule required at least 8/10 with every difference explained)
- Reference answers: Run 1 evaluation (Kaggle T4, 11 Nov 2026), `finetuning/handoff/reference_run1.json`
- Client answers: produced by B with `RealLLMClient` + `QwenRun1Backend` (branch `feature/llm-client`): P1, P2, P7, P9, P10, P13, P14 from her `run1_integration_comparison.csv`; HumanEval/0, HumanEval/6 and V2 from her `client_output.json`; merged in `client_output_full.json`
- Compared by A with `compare.py` (whitespace-normalized text)
- Configuration validated: bf16 base `Qwen/Qwen2.5-Coder-1.5B-Instruct`, Run 1 adapter merged with `merge_and_unload()`, base tokenizer, no system message, greedy decoding, 512 tokens, Kaggle T4
- Versions used by B: not provided
- Extra: all 15 benchmark prompts (P1–P15) identical to the reference with equal output token counts (`compare_integration_csv.py`: 15/15)
- Not covered: speed (B measured 20.76 vs 25.21 tokens/s and 7.18 vs 5.91 s mean latency, timed differently, so not comparable), full HumanEval, other precisions (fp16, nf4 are not validated), and prompts with a system message