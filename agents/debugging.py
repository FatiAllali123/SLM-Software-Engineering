"""Agent de débogage : détecte les tests en échec et propose une correction des TESTS.

Boucle : lancer les tests sur le code → s'ils échouent, donner l'erreur au modèle → relancer.
Le code testé est la référence (il n'est jamais modifié). L'exécution passe par un `Runner`
fourni par l'appelant : l'agent ne lance jamais de code lui-même.
"""
import ast
import json

from .llm_protocol import LLMClient
from .prompts import DEBUG_PROMPT_TEMPLATE
from .schemas import AgentResponse
from .test_generation import extract_code
from .test_runner import Runner

OUTPUT_TAIL_CHARS = 1500


def _tail(text: str) -> str:
    return text[-OUTPUT_TAIL_CHARS:]


def _assert_count(tests: str) -> int:
    try:
        return sum(isinstance(node, ast.Assert) for node in ast.walk(ast.parse(tests)))
    except SyntaxError:
        return 0


def run_debugging(code: str, tests: str, client: LLMClient, runner: Runner, max_rounds: int = 2) -> AgentResponse:
    """Statut du résultat : already_passing, fixed, still_failing ou repair_unusable."""
    history, tokens_in, tokens_out, latency_s, calls = [], 0, 0, 0.0, 0
    current, status = tests, "still_failing"
    for round_no in range(max_rounds + 1):
        run = runner(current, code)
        history.append({"round": round_no, "passed": run.passed, "timed_out": run.timed_out,
                        "assertions": _assert_count(current), "output_tail": _tail(run.output)})
        if run.passed:
            status = "already_passing" if round_no == 0 else "fixed"
            break
        if round_no == max_rounds:
            break
        response = client.generate(DEBUG_PROMPT_TEMPLATE.format(code=code, tests=current, output=_tail(run.output)))
        calls += 1
        tokens_in += response.input_tokens
        tokens_out += response.output_tokens
        latency_s += response.latency_ms / 1000.0
        candidate = extract_code(response.text or "")
        try:
            ast.parse(candidate)
        except SyntaxError:
            status = "repair_unusable"
            break
        if not candidate.strip():
            status = "repair_unusable"
            break
        current = candidate

    result = {"status": status, "rounds": calls, "tests": current, "history": history}
    return AgentResponse(
        agent="debugging", result=json.dumps(result, ensure_ascii=False),
        tokens_in=tokens_in, tokens_out=tokens_out, latency_s=latency_s,
    )
