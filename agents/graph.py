"""Graphe LangGraph pour l'orchestration des agents.

Le graphe s'adapte à la tâche demandée :
- task="analyze" : exécute seulement l'agent d'analyse (1 appel).
- task="generate_tests" : exécute l'analyse puis la génération de tests (2 appels).
- task="documentation" : exécute l'analyse puis la documentation (2 appels).
- task="review" : exécute l'analyse puis la revue (2 appels).
- task="full" : exécute tous les agents (4 appels, mode complet).
- task="devops" : graphe à part, avec un seul nœud (l'agent DevOps, 1 appel) ; un fichier DevOps n'est pas du Python,
  il ne passe donc pas par l'agent d'analyse.
"""
import json
from typing import TypedDict

from langgraph.graph import END, StateGraph

from .analysis import run_analysis
from .devops import run_devops
from .documentation import run_documentation
from .llm_protocol import LLMClient
from .review import run_review
from .schemas import AgentResponse
from .test_generation import run_test_generation


class GraphState(TypedDict):
    code: str
    task: str
    results: list[AgentResponse]
    prompt_code: str | None
    prompt_variant: str


def _format_analysis(results: list[AgentResponse]) -> str | None:
    """Transforme la sortie de l'agent d'analyse en texte pour l'agent suivant."""
    previous = next((r for r in results if r.agent == "code_analysis" and r.status == "ok"), None)
    if previous is None:
        return None
    data = json.loads(previous.result)
    issues = "\n".join(f"- ligne {i['line']} : {i['message']}" for i in data["issues"]) or "- aucun"
    return f"Résumé : {data['summary']}\nProblèmes détectés :\n{issues}"


def build_graph(client: LLMClient):
    workflow = StateGraph(GraphState)

    def node_analysis(state):
        res = run_analysis(state["code"], client, state.get("prompt_code"))
        return {"results": state.get("results", []) + [res]}

    def node_tests(state):
        res = run_test_generation(
            state["code"], client, _format_analysis(state.get("results", [])), state.get("prompt_code"),
            state.get("prompt_variant", "standard"),
        )
        return {"results": state.get("results", []) + [res]}

    def node_documentation(state):
        res = run_documentation(state["code"], client, state.get("prompt_code"))
        return {"results": state.get("results", []) + [res]}

    def node_review(state):
        res = run_review(state["code"], client, state.get("prompt_code"))
        return {"results": state.get("results", []) + [res]}

    # Ajout des nœuds
    workflow.add_node("analysis", node_analysis)
    workflow.add_node("tests", node_tests)
    workflow.add_node("documentation", node_documentation)
    workflow.add_node("review", node_review)

    # Point d'entrée
    workflow.set_entry_point("analysis")

    # Routage conditionnel : vers quel agent aller après l'analyse ?
    def route_after_analysis(state):
        task = state.get("task", "full")
        if state["results"][-1].status == "error":  # code invalide : inutile de continuer
            return END
        if task == "analyze":
            return END
        elif task == "generate_tests":
            return "tests"
        elif task == "documentation":
            return "documentation"
        elif task == "review":
            return "review"
        else:  # "full"
            return "tests"  # commence par les tests

    workflow.add_conditional_edges(
        "analysis",
        route_after_analysis,
        {
            END: END,
            "tests": "tests",
            "documentation": "documentation",
            "review": "review",
        },
    )

    # Pour le mode "full", on enchaîne après les tests
    def route_after_tests(state):
        if state.get("task") == "generate_tests":
            return END
        return "documentation"

    def route_after_documentation(state):
        if state.get("task") == "documentation":
            return END
        return "review"

    workflow.add_conditional_edges("tests", route_after_tests, {END: END, "documentation": "documentation"})
    workflow.add_conditional_edges("documentation", route_after_documentation, {END: END, "review": "review"})
    workflow.add_edge("review", END)

    return workflow.compile()


def build_devops_graph(client: LLMClient):
    """Graphe de l'agent DevOps : un nœud, un appel. Les contrôles sont déterministes (devops_checks.py)."""
    workflow = StateGraph(GraphState)

    def node_devops(state):
        res = run_devops(state["code"], client, state.get("prompt_code"))
        return {"results": state.get("results", []) + [res]}

    workflow.add_node("devops", node_devops)
    workflow.set_entry_point("devops")
    workflow.add_edge("devops", END)
    return workflow.compile()


def run_multi_agent(
    code: str, client: LLMClient, task: str = "full", prompt_code: str | None = None,
    prompt_variant: str = "standard",
) -> list[AgentResponse]:
    """Exécute le graphe multi-agent pour une tâche donnée."""
    app = build_devops_graph(client) if task == "devops" else build_graph(client)
    final_state = app.invoke(
        {"code": code, "task": task, "results": [], "prompt_code": prompt_code, "prompt_variant": prompt_variant})
    return final_state["results"]