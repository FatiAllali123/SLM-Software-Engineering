from agents.evaluate_context import evaluate, to_markdown, unknown_names
from agents.llm_protocol import LLMResponse


class FakeModel:
    def generate(self, prompt, max_new_tokens=512, temperature=0.0):
        return LLMResponse("La fonction `inventee` appelle `len`.", len(prompt.split()), 5, 1, "faux", "none")


def test_unknown_names_ignores_code_and_builtins():
    assert unknown_names("`add` utilise `len()` et `total`", "def add(a):\n    return len(a)") == ["total"]


def test_every_agent_runs_with_both_contexts():
    report = evaluate(FakeModel(), split="dev")
    assert {(s["task"], s["context"]) for s in report["summary"]} == {
        (t, c) for t in ("analyze", "review", "documentation") for c in ("full", "reduced")}
    assert all(s["with_unknown_names"] == s["n"] for s in report["summary"])
    assert "| analyze | reduced |" in to_markdown(report)
