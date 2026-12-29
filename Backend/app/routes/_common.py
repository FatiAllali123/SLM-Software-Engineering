"""Logique commune aux portes /analyze, /generate-tests, /review et /devops."""
from fastapi import Request
from fastapi.responses import JSONResponse

from .. import approval_store
from ..adapters.llm import get_llm
from ..adapters.pipeline import run_task
from ..audit import add_secret_stats, set_input, set_needs_approval
from ..config import get_settings
from ..metrics_store import record_metrics
from ..output_scan import REASON as UNSAFE_CODE_REASON, has_unsafe_generated_code
from ..vuln_scan import REASON as VULN_CODE_REASON, has_vulnerable_generated_code
from ..request_id import HEADER, request_id_of
from ..schemas import Envelope, TaskRequest, ok_envelope
from ..secret_filter import mask_json, mask_secrets
from ..validation import validate_code


def _pending_response(task, code_for_agents, result, outcome, request) -> JSONResponse:
    """Réponse 202 : le résultat est montré, mais rien ne s'exécute avant la décision humaine."""
    rid = request_id_of(request)
    payload = None
    if task == "generate_tests" and isinstance(result.get("tests"), str):
        payload = approval_store.build_test_program(code_for_agents, result["tests"])
    approval_store.create_pending(rid, task, outcome.approval_reasons, payload)
    set_needs_approval(request, outcome.approval_reasons)

    envelope = Envelope(request_id=rid, status="needs_approval", task=task,
                        result=result, metrics=outcome.metrics, error=None)
    content = envelope.model_dump(mode="json")
    content["approval"] = {"state": "pending", "reasons": outcome.approval_reasons,
                           "decision_url": f"/approvals/{rid}"}
    return JSONResponse(status_code=202, content=content, headers={HEADER: rid})


def handle_task(task: str, body: TaskRequest, request: Request):
    settings = get_settings()

    # 1) Filtre d'ENTRÉE : le modèle et les agents ne voient jamais les secrets.
    #    (Un code déjà trop gros n'est pas filtré : il sera refusé juste après.)
    too_large = len(body.code) > settings.max_code_bytes
    masked = None if too_large else mask_secrets(body.code, settings)
    code_for_agents = body.code if masked is None else masked.text
    # L'empreinte du journal est calculée sur le texte filtré (on ne peut pas retrouver un secret à partir d'elle).
    set_input(request, code_for_agents)
    if masked is not None:
        add_secret_stats(request, masked_in=masked.count, suspects=masked.suspects)

    validate_code(body.code, body.language, settings)
    outcome = run_task(task, code_for_agents, body.language, body.mode, get_llm())
    m = outcome.metrics
    record_metrics(request_id=request_id_of(request), task=task, mode=body.mode, model=m.model, precision=m.precision,
                   input_tokens=m.input_tokens, output_tokens=m.output_tokens, latency_ms=m.latency_ms,
                   llm_calls=m.llm_calls, trace=outcome.trace)

    # 2) Filtre de SORTIE : rien de secret ne part vers le client.
    result, masked_out = mask_json(outcome.result, settings)
    add_secret_stats(request, masked_out=masked_out)

    # 2 bis) Le code écrit par le modèle est examiné AVANT d'être envoyé : s'il est dangereux,
    #        la réponse passe en validation humaine (jamais d'exécution avant la décision).
    if has_unsafe_generated_code(task, result) and UNSAFE_CODE_REASON not in outcome.approval_reasons:
        outcome.needs_approval = True
        outcome.approval_reasons = [*outcome.approval_reasons, UNSAFE_CODE_REASON][:5]
    # 2 ter) Failles de programmation (Bandit) : même règle, raison différente. Inutile si le code est déjà
    #        signalé dangereux (Bandit répéterait la même alerte : eval, subprocess...).
    elif has_vulnerable_generated_code(task, result) and VULN_CODE_REASON not in outcome.approval_reasons:
        outcome.needs_approval = True
        outcome.approval_reasons = [*outcome.approval_reasons, VULN_CODE_REASON][:5]

    # 3) Validation humaine demandée par le pipeline (ou par l'analyse ci-dessus) : réponse 202, rien n'est exécuté.
    if outcome.needs_approval:
        return _pending_response(task, code_for_agents, result, outcome, request)
    return ok_envelope(task, result, outcome.metrics, request_id=request_id_of(request))