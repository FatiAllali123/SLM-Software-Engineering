"""Point d'entrée des agents : run_pipeline(task, code, language, mode, llm)."""
import ast
import hashlib
import json
import logging
import re
import time
from typing import Any

from .analysis import run_analysis
from .debugging import run_debugging
from .devops import run_devops
from .documentation import run_documentation
from .exceptions import AgentInvalidInputError, ToolNotAllowedError
from .graph import run_multi_agent
from .hardening import guard_prompt_code
from .injection_filter import InjectionFilter
from .llm_protocol import LLMClient
from .logger import logger
from .prompts import PROMPT_VARIANTS, PROMPT_VERSION
from .review import run_review
from .schemas import AgentResponse
from .security import SecretFilter
from .test_generation import run_test_generation
from .test_runner import Runner

log = logging.getLogger("agents.pipeline")

# La liste blanche demandée par Fati
ALLOWED_TOOLS = {"analyze_code", "generate_tests", "review_code", "execute_code", "devops_check"}
TOOL_FOR_TASK = {
    "analyze": "analyze_code",
    "generate_tests": "generate_tests",
    "review": "review_code",
    "documentation": "review_code",
    "devops": "devops_check",
}
SUPPORTED_LANGUAGES = {"python", "py", "python3"}
SINGLE_AGENT = {
    "analyze": run_analysis,
    "generate_tests": run_test_generation,
    "documentation": run_documentation,
    "review": run_review,
    "devops": run_devops,
}
TARGET_AGENT = {
    "analyze": "code_analysis",
    "generate_tests": "test_generation",
    "documentation": "documentation",
    "review": "code_review",
    "devops": "devops",
}


def _json_dict(raw: str, key: str) -> dict | None:
    try:
        data = json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) and key in data else None


def format_result_for_backend(task: str, raw_result: str) -> dict[str, Any]:
    """Transforme le texte renvoyé par un agent en dictionnaire du contrat d'API."""
    if task == "analyze":
        data = _json_dict(raw_result, "issues")
        if data is not None:
            return {"issues": data["issues"], "summary": str(data.get("summary", ""))}
        return {
            "issues": [{"line": None, "severity": "low", "category": "quality", "message": raw_result}],
            "summary": "Analyse terminée (format non structuré).",
        }
    if task == "generate_tests":
        return {"tests": raw_result, "test_count": raw_result.count("def test_"), "summary": "Tests générés."}
    if task == "documentation":
        return {"documentation": raw_result, "summary": "Documentation générée."}
    if task == "review":
        data = _json_dict(raw_result, "findings")
        if data is not None:
            return {"findings": data["findings"], "verdict": data["verdict"],
                    "summary": str(data.get("summary", ""))}
        return {
            "findings": [{"line": None, "severity": "low", "message": raw_result}],
            "verdict": "approve_with_comments",
            "summary": "Revue terminée (format non structuré).",
        }
    if task == "devops":
        data = _json_dict(raw_result, "findings")
        if data is None:
            raise ValueError("Résultat DevOps illisible.")
        result = {"kind": data.get("kind", ""), "findings": data["findings"], "verdict": data["verdict"],
                  "deployment_readiness": data.get("deployment_readiness"), "summary": str(data.get("summary", ""))}
        if "stats" in data:
            result["stats"] = data["stats"]
        return result
    raise ValueError(f"Tâche inconnue : {task}")


def reduce_context(code: str) -> str:
    """Contexte réduit : seulement les signatures des fonctions (utilisé pour l'ablation)."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return code
    signatures = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = [a.arg for a in node.args.args if a.arg not in ("self", "cls")]
            signatures.append(f"def {node.name}({', '.join(args)}): ...")
    return "\n".join(signatures) if signatures else "# Aucune fonction trouvée"


def reduce_context_doc(code: str) -> str:
    """Contexte réduit avec docstrings : les signatures et la description du comportement, sans le corps."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return code
    blocks = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = [a.arg for a in node.args.args if a.arg not in ("self", "cls")]
            lines = [f"def {node.name}({', '.join(args)}):"]
            doc = ast.get_docstring(node)
            if doc:
                body = doc.replace('"""', "\'\'\'").replace("\n", "\n    ")
                lines.append(f'    """{body}"""')
            lines.append("    ...")
            blocks.append("\n".join(lines))
    return "\n".join(blocks) if blocks else "# Aucune fonction trouvée"


# Contexte montré au modèle. L'analyse statique voit toujours le code complet, quel que soit le mode.
CONTEXT_MODES = ("full", "reduced", "reduced_doc")


def _prompt_code_for(context_mode: str, code: str) -> str | None:
    if context_mode == "full":
        return None
    return reduce_context(code) if context_mode == "reduced" else reduce_context_doc(code)


def _syntax_error_result(task: str, message: str) -> str:
    """Pour /analyze et /review, un code invalide est un résultat (une anomalie), pas une panne."""
    found = re.search(r"ligne (\d+)", message)
    line = int(found.group(1)) if found else None
    if task == "review":
        payload = {"findings": [{"line": line, "severity": "high", "message": message}],
                   "verdict": "request_changes", "summary": "Erreur de syntaxe détectée."}
    else:
        payload = {"issues": [{"line": line, "severity": "high", "category": "bug", "message": message}],
                   "summary": "Erreur de syntaxe détectée."}
    return json.dumps(payload, ensure_ascii=False)


def _check_response(task: str, res: AgentResponse) -> AgentResponse:
    """Transforme une erreur d'agent en résultat (analyze, review) ou en AgentInvalidInputError."""
    if res.status != "error":
        return res
    message = res.error_message or "Entrée invalide."
    if "Erreur de syntaxe" in message and task in ("analyze", "review"):
        res.status = "ok"
        res.result = _syntax_error_result(task, message)
        return res
    raise AgentInvalidInputError(message)


def _log_trace(task: str, mode: str, code: str, trace: list[dict]) -> None:
    """Une ligne de journal par étape d'agent (jamais le code lui-même, seulement son empreinte)."""
    digest = hashlib.sha256(code.encode("utf-8")).hexdigest()[:12]
    try:
        for step in trace:
            logger.log_step(step["agent"], task, {
                "mode": mode, "prompt_version": PROMPT_VERSION, "code_sha256": digest,
                "input_tokens": step["input_tokens"], "output_tokens": step["output_tokens"],
                "latency_ms": step["latency_ms"],
            })
    except OSError:
        log.warning("Journal des agents indisponible", exc_info=True)


def _trace_entry(agent: str, task: str, res: AgentResponse) -> dict:
    return {"agent": agent, "step": task, "input_tokens": res.tokens_in, "output_tokens": res.tokens_out,
            "latency_ms": int(res.latency_s * 1000)}


def run_pipeline(
    task: str, code: str, language: str, mode: str, llm: LLMClient, context_mode: str = "full",
    repair_rounds: int = 0, runner: Runner | None = None, prompt_variant: str = "standard",
) -> dict[str, Any]:
    """`repair_rounds` > 0 (génération de tests seulement) : les tests générés sont lancés avec `runner`
    et corrigés par l'agent de débogage tant qu'ils échouent. L'exécuteur est fourni par l'appelant,
    le pipeline n'exécute jamais de code lui-même."""
    start_time = time.time()
    if repair_rounds and (task != "generate_tests" or runner is None):
        raise ValueError("repair_rounds demande task='generate_tests' et un runner.")
    if task not in TOOL_FOR_TASK:
        raise ValueError(f"Tâche inconnue : {task}")
    if mode not in ("single_agent", "multi_agent"):
        raise ValueError(f"Mode inconnu : {mode}")
    if prompt_variant not in PROMPT_VARIANTS:
        raise ValueError(f"Variante de prompt inconnue : {prompt_variant}")
    if context_mode not in CONTEXT_MODES:
        raise ValueError(f"Mode de contexte inconnu : {context_mode} (attendu : {', '.join(CONTEXT_MODES)})")
    if task != "devops" and language.lower() not in SUPPORTED_LANGUAGES:  # un fichier DevOps n'est pas du Python
        raise AgentInvalidInputError(f"Langage non pris en charge : {language}. Seul Python est géré.")

    # 0. Liste blanche d'outils
    if TOOL_FOR_TASK[task] not in ALLOWED_TOOLS:
        raise ToolNotAllowedError(TOOL_FOR_TASK[task])

    # 1. Filtre d'injection, 2. masquage des secrets
    signals = InjectionFilter.scan(code)  # refus ferme = exception ; simple citation = signal
    sanitized_code, has_secret = SecretFilter.sanitize(code)
    trace = []
    for rule in signals:
        trace.append({"agent": "security", "step": f"injection_signal:{rule}",
                      "input_tokens": 0, "output_tokens": 0, "latency_ms": 0})
    if has_secret:
        trace.append({"agent": "security", "step": "sanitize", "input_tokens": 0, "output_tokens": 0, "latency_ms": 0})

    # 3. Contexte : l'analyse statique voit toujours le code complet, le modèle voit le contexte choisi
    reduced = None if task == "devops" else _prompt_code_for(context_mode, sanitized_code)  # pas de contexte réduit
    prompt_code = guard_prompt_code(reduced, sanitized_code, bool(signals))

    # 4. Agents
    if mode == "single_agent":  # (l'agent DevOps n'a qu'un nœud : un seul appel aussi en multi_agent)
        extra = {"variant": prompt_variant} if task == "generate_tests" else {}
        final = _check_response(task, SINGLE_AGENT[task](sanitized_code, llm, prompt_code=prompt_code, **extra))
        responses = [final]
        trace.append(_trace_entry(task, task, final))
    else:
        responses = run_multi_agent(
            sanitized_code, llm, task=task, prompt_code=prompt_code, prompt_variant=prompt_variant)
        final = next((r for r in responses if r.agent == TARGET_AGENT[task]), responses[0])
        final = _check_response(task, final)
        trace += [_trace_entry(r.agent, task, r) for r in responses]

    for r in responses:  # sortie jugée suspecte par la garde de sortie : on garde une trace
        flagged = _json_dict(r.result, "guard")
        if flagged is not None:
            trace.append({"agent": "security", "step": "suspicious_output", "input_tokens": 0,
                          "output_tokens": 0, "latency_ms": 0})
    result = format_result_for_backend(task, final.result)
    if repair_rounds:
        debug = run_debugging(sanitized_code, result["tests"], llm, runner, repair_rounds)
        repaired = json.loads(debug.result)
        result = {**result, "tests": repaired["tests"], "test_count": repaired["tests"].count("def test_"),
                  "summary": f"Tests générés ; débogage : {repaired['status']} après {repaired['rounds']} correction(s)."}
        responses.append(debug)
        trace.append(_trace_entry("debugging", task, debug))

    # Validation humaine : le résultat est signalé quand il ne faut pas agir dessus sans qu'un humain l'ait relu.
    # Le pipeline n'exécute rien lui-même ; la décision et l'arrêt avant une action sont du ressort de l'appelant.
    approval_reasons = []
    if signals:
        approval_reasons.append("injection_signal")
    if any(step["step"] == "suspicious_output" for step in trace):
        approval_reasons.append("suspicious_output")
    if task == "devops" and result.get("verdict") == "blocking":
        approval_reasons.append("devops_blocking")
    if approval_reasons:
        trace.append({"agent": "security", "step": "needs_approval:" + ",".join(approval_reasons),
                      "input_tokens": 0, "output_tokens": 0, "latency_ms": 0})

    _log_trace(task, mode, code, trace)
    return {
        "result": result,
        "metrics": {
            "input_tokens": sum(r.tokens_in for r in responses),
            "output_tokens": sum(r.tokens_out for r in responses),
            "latency_ms": int((time.time() - start_time) * 1000),
            "llm_calls": sum(1 for r in responses if r.tokens_in > 0),
        },
        "trace": trace,
        "needs_approval": bool(approval_reasons),
        "approval_reasons": approval_reasons,
    }
