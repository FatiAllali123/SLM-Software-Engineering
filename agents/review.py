"""Agent de revue : les problèmes viennent de l'analyse statique, le LLM ne fait que commenter."""
import ast
import json

from .analysis import syntax_error_response
from .hardening import guard_summary
from .llm_protocol import LLMClient
from .prompts import REVIEW_PROMPT_TEMPLATE
from .schemas import AgentResponse
from .static_checks import run_static_checks


def verdict_for(findings: list[dict]) -> str:
    """Verdict déterministe : calculé uniquement à partir des problèmes détectés."""
    if not findings:
        return "approve"
    if any(f["severity"] in ("medium", "high") for f in findings):
        return "request_changes"
    return "approve_with_comments"


def run_review(code: str, client: LLMClient, prompt_code: str | None = None) -> AgentResponse:
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return syntax_error_response("code_review", e)

    findings = [{"line": i["line"], "severity": i["severity"], "message": i["message"]}
                for i in run_static_checks(tree)]
    prompt = REVIEW_PROMPT_TEMPLATE.format(
        findings_count=len(findings),
        code=code if prompt_code is None else prompt_code,
    )
    response = client.generate(prompt)

    result = {
        "findings": findings,
        "verdict": verdict_for(findings),
        "summary": response.text.strip() if response.text else "Revue terminée.",
    }
    if response.text:
        result["summary"], guard = guard_summary(result["summary"])
        if guard:
            result["guard"] = guard
    return AgentResponse(
        agent="code_review", status="ok",
        result=json.dumps(result, ensure_ascii=False),
        tokens_in=response.input_tokens, tokens_out=response.output_tokens,
        latency_s=response.latency_ms / 1000.0,
    )
