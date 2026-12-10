"""Agent de revue : détecte les mauvaises pratiques avec ast et demande un commentaire au LLM."""
import ast

from .llm_protocol import LLMClient
from .prompts import REVIEW_PROMPT_TEMPLATE
from .schemas import AgentResponse


def run_review(code: str, client: LLMClient) -> AgentResponse:
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return AgentResponse(
            agent="code_review", status="error", result="", 
            error_message=f"Erreur de syntaxe ligne {e.lineno} : {e.msg}"
        )

    # 1. Détection statique des problèmes
    issues = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            if not ast.get_docstring(node):
                issues.append(f"Fonction '{node.name}' sans docstring (ligne {node.lineno})")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'print':
            issues.append(f"Utilisation de 'print()' (ligne {node.lineno})")

    # 2. Déterminer le verdict en fonction des problèmes détectés par ast
    if issues:
        verdict = "request_changes"
        findings = [{"line": 1, "severity": "medium", "message": i} for i in issues]
    else:
        verdict = "approve"
        findings = []

    # 3. Demander au LLM un commentaire (optionnel, mais pas pour le verdict)
    prompt = REVIEW_PROMPT_TEMPLATE.format(code=code)
    response = client.generate(prompt)

    result_dict = {
        "findings": findings,
        "verdict": verdict,
        "summary": response.text if response.text else "Revue terminée."
    }

    return AgentResponse(
        agent="code_review", status="ok",
        result=str(result_dict),
        tokens_in=response.input_tokens, tokens_out=response.output_tokens,
        latency_s=response.latency_ms / 1000.0
    )