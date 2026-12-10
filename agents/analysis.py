"""Agent d'analyse : combine l'analyse statique (ast) et le résumé du LLM.

L'analyse statique (ast) reste la source de vérité pour les issues.
Le LLM ne sert qu'à produire un résumé sémantique.
"""
import ast

from .llm_protocol import LLMClient
from .prompts import ANALYSIS_PROMPT_TEMPLATE
from .schemas import AgentResponse


class AdvancedCodeVisitor(ast.NodeVisitor):
    """Un visiteur AST professionnel pour extraire des métriques de qualité."""
    def __init__(self):
        self.issues = []
        self.functions = []
        
    def visit_FunctionDef(self, node):
        args = [a.arg for a in node.args.args]
        self.functions.append({"name": node.name, "args": args, "lineno": node.lineno})
        
        if not ast.get_docstring(node):
            self.issues.append({
                "line": node.lineno,
                "severity": "low",
                "category": "quality",
                "message": f"La fonction '{node.name}' n'a pas de docstring."
            })
            
        if hasattr(node, 'end_lineno') and node.end_lineno:
            length = node.end_lineno - node.lineno
            if length > 30:
                self.issues.append({
                    "line": node.lineno,
                    "severity": "medium",
                    "category": "quality",
                    "message": f"La fonction '{node.name}' fait {length} lignes (trop longue)."
                })
        
        self.generic_visit(node)

    def visit_Call(self, node):
        if isinstance(node.func, ast.Name) and node.func.id == 'print':
            self.issues.append({
                "line": node.lineno,
                "severity": "low",
                "category": "style",
                "message": "Utilisation de 'print()' détectée. Préférez un module de logging."
            })
        self.generic_visit(node)


def run_analysis(code: str, client: LLMClient) -> AgentResponse:
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return AgentResponse(
            agent="code_analysis", status="error", result="", 
            error_message=f"Erreur de syntaxe ligne {e.lineno} : {e.msg}"
        )

    # 1. Analyse statique (source de vérité pour les issues)
    visitor = AdvancedCodeVisitor()
    visitor.visit(tree)
    
    # 2. On demande au LLM un résumé sémantique (pas de JSON)
    functions_summary = ", ".join([f"{f['name']}({', '.join(f['args'])})" for f in visitor.functions])
    prompt = ANALYSIS_PROMPT_TEMPLATE.format(
        functions_summary=functions_summary if functions_summary else 'Aucune',
        issues_count=len(visitor.issues),
        code=code
    )
    response = client.generate(prompt)
    
    # 3. On combine : issues d'ast + résumé du LLM
    summary = response.text.strip() if response.text else "Analyse terminée."
    result_dict = {
        "issues": visitor.issues,
        "summary": summary
    }

    return AgentResponse(
        agent="code_analysis", status="ok",
        result=str(result_dict),
        tokens_in=response.input_tokens, tokens_out=response.output_tokens,
        latency_s=response.latency_ms / 1000.0
    )