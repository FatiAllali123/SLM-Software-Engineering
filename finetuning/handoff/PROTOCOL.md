# Handoff check: LLMClient + Run 1 adapter vs our evaluation

Question: does the backend produce the same answers as our evaluation notebook for the Run 1 adapter?

## Setup (must be identical on both sides)
- Base model: `Qwen/Qwen2.5-Coder-1.5B-Instruct`, bf16 (NOT the unsloth 4-bit copy used for training)
- Adapter: `finetuning/adapters/` loaded with `PeftModel.from_pretrained(base, adapter_path)`
- Prompt formatting: `tokenizer.apply_chat_template(messages, add_generation_prompt=True)`, same system message as the evaluation (write it here: ___)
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
## Result
- Run by: B (integration, branch `feature/llm-client`); compared by A with `compare.py`
- Date: ___
- Configuration: as above (bf16 base, adapter merged, base tokenizer, no system message, greedy, 512 tokens, Kaggle T4)
- Versions used by B: ___
- Protocol prompts: ___/10 identical
- Extra: all 15 benchmark prompts (P1–P15) were identical to the reference, with equal output token counts
- Pass rule (at least 8/10 identical, every difference explained): ___
- Not covered: speed (B measured 20.76 vs 25.21 tokens/s and 7.18 vs 5.91 s mean latency, timed differently, so not comparable), full HumanEval, and other precisions (fp16, nf4 not validated)