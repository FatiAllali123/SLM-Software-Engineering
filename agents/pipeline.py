import json
import time
from typing import Any

from .analysis import run_analysis
from .documentation import run_documentation
from .exceptions import AgentInvalidInputError, ToolNotAllowedError
from .graph import run_multi_agent
from .injection_filter import InjectionFilter
from .llm_protocol import LLMClient
from .review import run_review
from .security import SecretFilter
from .test_generation import run_test_generation

# La liste blanche demandée par Fati
ALLOWED_TOOLS = {"analyze_code", "generate_tests", "review_code", "execute_code"}


def format_result_for_backend(task: str, raw_result: str) -> dict[str, Any]:
    if task == "analyze":
        # On tente de parser le JSON renvoyé par le LLM
        try:
            data = json.loads(raw_result)
            if isinstance(data, dict) and "issues" in data:
                return data
        except json.JSONDecodeError:
            # Si ce n'est pas du JSON, on tente l'ancienne méthode (ast) pour la compatibilité
            import ast
            try:
                data = ast.literal_eval(raw_result)
                if isinstance(data, dict) and "issues" in data:
                    return data
            except (ValueError, SyntaxError):
                pass
                
        # Si le parsing échoue complètement, on renvoie le texte brut comme une issue
        return {
            "issues": [{"line": 1, "severity": "low", "category": "quality", "message": raw_result}],
            "summary": "Analyse terminée (format non structuré)."
        }

    elif task == "generate_tests":
        return {
            "tests": raw_result,
            "test_count": raw_result.count("def test_"),
            "summary": "Tests générés."
        }
    elif task == "documentation":
        return {
            "documentation": raw_result,
            "summary": "Documentation générée."
        }
    elif task == "review":
        # 1. On tente de parser le dictionnaire Python (cas des erreurs de syntaxe)
        import ast
        try:
            data = ast.literal_eval(raw_result)
            if isinstance(data, dict) and "findings" in data:
                return data
        except (ValueError, SyntaxError):
            pass
        
        # 2. Sinon, fallback classique (revue normale)
        verdict = "approve" if "Aucun problème" in raw_result else "request_changes"
        return {
            "findings": [{"line": 1, "severity": "medium", "message": raw_result}],
            "verdict": verdict,
            "summary": "Revue terminée."
        }
    raise ValueError(f"Tâche inconnue : {task}")


def run_pipeline(task: str, code: str, language: str, mode: str, llm: LLMClient, context_mode: str = "full") -> dict[str, Any]:
    start_time = time.time()
    trace = []
    
    # 0. Vérification des outils (Sécurité du contrat d'API)
    tool_mapping = {
        "analyze": "analyze_code",
        "generate_tests": "generate_tests",
        "review": "review_code",
        "documentation": "review_code"
    }
    tool_used = tool_mapping.get(task)
    if tool_used and tool_used not in ALLOWED_TOOLS:
        raise ToolNotAllowedError(tool_used)

    # 1. Filtre d'injection de prompt
    InjectionFilter.scan(code)
    
    # 2. Filtre de sécurité
    sanitized_code, has_secret = SecretFilter.sanitize(code)
    if has_secret:
        trace.append({
            "agent": "security", 
            "step": "sanitize", 
            "input_tokens": 0, 
            "output_tokens": 0, 
            "latency_ms": 0
        })

    # 3. Contexte réduit
    if context_mode == "reduced":
        import ast
        try:
            tree = ast.parse(sanitized_code)
            signatures = []
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef):
                    args = [a.arg for a in node.args.args if a.arg not in ('self', 'cls')]
                    signatures.append(f"def {node.name}({', '.join(args)}): ...")
            
            if signatures:
                code_to_analyze = "\n".join(signatures)
            else:
                code_to_analyze = "# Aucune fonction trouvée"
        except SyntaxError:
            code_to_analyze = sanitized_code
    else:
        code_to_analyze = sanitized_code

    # 4. Exécution des agents
    if mode == "single_agent":
        if task == "analyze": 
            agent_res = run_analysis(code_to_analyze, llm)
        elif task == "generate_tests": 
            agent_res = run_test_generation(code_to_analyze, llm)
        elif task == "documentation":
            agent_res = run_documentation(code_to_analyze, llm)
        elif task == "review": 
            agent_res = run_review(code_to_analyze, llm)
        else: 
            raise ValueError(f"Tâche inconnue : {task}")
        
        # --- CORRECTION 1 : Gestion des erreurs de syntaxe ---
        if agent_res.status == "error": 
            if "Erreur de syntaxe" in agent_res.error_message:
                if task in ("analyze", "review"):
                    agent_res.status = "ok"
                    if task == "review":
                        # Pour /review : uniquement la phrase, gravité high
                        agent_res.result = str({
                            "findings": [{
                                "line": 1,
                                "severity": "high",
                                "message": agent_res.error_message
                            }],
                            "verdict": "request_changes",
                            "summary": "Erreur de syntaxe détectée."
                        })
                    else:
                        # Pour /analyze : issue structurée
                        agent_res.result = str({
                            "issues": [{
                                "line": 1,
                                "severity": "high",
                                "category": "bug",
                                "message": agent_res.error_message
                            }],
                            "summary": "Erreur de syntaxe détectée."
                        })
                else:
                    raise AgentInvalidInputError(agent_res.error_message)
            else:
                raise AgentInvalidInputError(agent_res.error_message)
        
        # --- CORRECTION 2 : llm_calls à 0 si pas d'appel LLM ---
        llm_calls = 1 if agent_res.tokens_in > 0 else 0
        
        trace.append({
            "agent": task, 
            "step": task, 
            "input_tokens": agent_res.tokens_in, 
            "output_tokens": agent_res.tokens_out, 
            "latency_ms": int(agent_res.latency_s * 1000)
        })
        result_data = format_result_for_backend(task, agent_res.result)
        total_in, total_out = agent_res.tokens_in, agent_res.tokens_out

    elif mode == "multi_agent":
        agent_responses = run_multi_agent(code_to_analyze, llm, task=task)
        
        target_agent = "code_analysis" if task == "analyze" else (
            "test_generation" if task == "generate_tests" else (
                "documentation" if task == "documentation" else "code_review"
            )
        )
        
        final_res = next((r for r in agent_responses if r.agent == target_agent), agent_responses[0])
        
        # --- CORRECTION POUR LE MODE MULTI-AGENT ---
        if final_res.status == "error" and "Erreur de syntaxe" in final_res.error_message:
            if task in ("analyze", "review"):
                final_res.status = "ok"
                if task == "review":
                    final_res.result = str({
                        "findings": [{
                            "line": 1,
                            "severity": "high",
                            "message": final_res.error_message
                        }],
                        "verdict": "request_changes",
                        "summary": "Erreur de syntaxe détectée."
                    })
                else:
                    final_res.result = str({
                        "issues": [{
                            "line": 1,
                            "severity": "high",
                            "category": "bug",
                            "message": final_res.error_message
                        }],
                        "summary": "Erreur de syntaxe détectée."
                    })
            else:
                raise AgentInvalidInputError(final_res.error_message)
        
        for r in agent_responses:
            trace.append({
                "agent": r.agent, 
                "step": task, 
                "input_tokens": r.tokens_in, 
                "output_tokens": r.tokens_out, 
                "latency_ms": int(r.latency_s * 1000)
            })
            
        result_data = format_result_for_backend(task, final_res.result)
        total_in = sum(r.tokens_in for r in agent_responses)
        total_out = sum(r.tokens_out for r in agent_responses)
        # On compte les agents qui ont réellement appelé le LLM
        llm_calls = sum(1 for r in agent_responses if r.tokens_in > 0)

    else:
        raise ValueError(f"Mode inconnu : {mode}")

    return {
        "result": result_data,
        "metrics": {
            "input_tokens": total_in, 
            "output_tokens": total_out, 
            "latency_ms": int((time.time() - start_time) * 1000), 
            "llm_calls": llm_calls
        },
        "trace": trace
    }