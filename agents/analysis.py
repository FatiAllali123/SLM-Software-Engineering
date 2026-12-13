"""Agent d'analyse : combine l'analyse statique (ast) et le résumé du LLM.

L'analyse statique reste la source de vérité pour les problèmes signalés.
Le LLM ne sert qu'à produire un résumé sémantique.
"""
import ast
import json

from .hardening import guard_summary
from .llm_protocol import LLMClient
from .prompts import ANALYSIS_PROMPT_TEMPLATE
from .schemas import AgentResponse
from .static_checks import function_metrics, run_static_checks


def syntax_error_response(agent: str, error: SyntaxError) -> AgentResponse:
    return AgentResponse(
        agent=agent, status="error", result="",
        error_message=f"Erreur de syntaxe ligne {error.lineno} : {error.msg}",
    )


def run_analysis(code: str, client: LLMClient, prompt_code: str | None = None) -> AgentResponse:
    """`code` est analysé statiquement ; `prompt_code` (par défaut `code`) est ce que voit le modèle."""
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return syntax_error_response("code_analysis", e)

    issues = run_static_checks(tree)
    functions = function_metrics(tree)
    functions_summary = ", ".join(f"{f['name']}({', '.join(f['args'])})" for f in functions)
    prompt = ANALYSIS_PROMPT_TEMPLATE.format(
        functions_summary=functions_summary or "Aucune",
        issues_count=len(issues),
        code=code if prompt_code is None else prompt_code,
    )
    response = client.generate(prompt)

    summary = response.text.strip() if response.text else "Analyse terminée."
    payload = {"issues": issues, "summary": summary}
    if response.text:
        payload["summary"], guard = guard_summary(summary)
        if guard:
            payload["guard"] = guard  # absent des sorties normales : le pipeline le transforme en entrée de trace
    return AgentResponse(
        agent="code_analysis", status="ok",
        result=json.dumps(payload, ensure_ascii=False),
        tokens_in=response.input_tokens, tokens_out=response.output_tokens,
        latency_s=response.latency_ms / 1000.0,
    )
