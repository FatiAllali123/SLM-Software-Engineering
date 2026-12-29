"""POST /approvals/{request_id} : décision humaine sur un résultat mis en attente (réponse 202).

Règles de sécurité : les messages d'erreur sont fixes (ils ne répètent jamais l'identifiant reçu),
une validation ne reçoit qu'UNE décision, et rien ne s'exécute avant une approbation.
"""
import logging
import re
import time

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .. import approval_store
from ..audit import record
from ..config import get_settings
from ..errors import AppError
from ..request_id import HEADER, request_id_of
from ..sandbox import run_code
from ..schemas import Envelope, error_envelope, ok_envelope
from ..secret_filter import mask_json
from ..validation import validate_timeout

logger = logging.getLogger("backend.approvals")
router = APIRouter()
_ID = re.compile(r"^[0-9a-f]{12}$")


class ApprovalDecision(BaseModel):
    approved: bool


def _journal(request_id: str, action: str, decision: str, reason: str, start: float) -> None:
    try:
        record(request_id=request_id, action=action, input_hash=None, decision=decision,
               reason=reason, duration_ms=int((time.perf_counter() - start) * 1000))
    except Exception:
        logger.exception("Écriture dans le journal d'audit impossible")


def _reply(envelope: Envelope, http_status: int) -> JSONResponse:
    return JSONResponse(status_code=http_status, content=envelope.model_dump(mode="json"),
                        headers={HEADER: envelope.request_id})


@router.post("/approvals/{request_id}", response_model=Envelope, tags=["approvals"])
def decide_approval(request_id: str, body: ApprovalDecision, request: Request):
    start = time.perf_counter()
    settings = get_settings()
    this_call = request_id_of(request)

    entry = approval_store.get(request_id) if _ID.match(request_id) else None
    if entry is None:
        _journal(this_call, "approval", "blocked", "APPROVAL_NOT_FOUND", start)
        return _reply(error_envelope("execute", "APPROVAL_NOT_FOUND",
                                     "Aucune validation en attente pour cet identifiant.",
                                     request_id=this_call), 404)

    task = entry["task"]
    new_status = "approved" if body.approved else "rejected"
    ttl = settings.approval_ttl_minutes
    if not approval_store.decide(request_id, new_status, ttl_minutes=ttl):
        if approval_store.is_expired(entry, ttl):
            _journal(request_id, "approval", "blocked", "APPROVAL_EXPIRED", start)
            return _reply(error_envelope(task, "APPROVAL_EXPIRED",
                                         "Cette validation a expiré : relancez la demande.",
                                         request_id=request_id), 410)
        _journal(request_id, "approval", "blocked", "APPROVAL_ALREADY_DECIDED", start)
        return _reply(error_envelope(task, "APPROVAL_ALREADY_DECIDED",
                                     "Cette validation a déjà reçu une décision.",
                                     request_id=request_id), 409)

    if not body.approved:
        _journal(request_id, "approval", "blocked", "approval_rejected", start)
        result = {"decision": "rejected", "state": "rejected"}
        return _reply(ok_envelope(task, result, request_id=request_id), 200)

    _journal(request_id, "approval", "allowed", "approval_granted", start)
    payload = entry["payload"]
    if task != "generate_tests" or not payload:
        # Rien à exécuter (devops, analyze, review) : l'approbation acquitte l'avertissement.
        result = {"decision": "approved", "state": "approved"}
        return _reply(ok_envelope(task, result, request_id=request_id), 200)

    # Seule opération sensible : exécuter les tests générés, et seulement APRÈS l'approbation.
    try:
        executed = run_code(payload, validate_timeout(None, settings))
    except AppError as exc:
        _journal(request_id, "execute", "error", exc.code, start)
        raise
    approval_store.mark_executed(request_id)
    data, _ = mask_json(executed.model_dump(), settings)
    _journal(request_id, "execute", "allowed",
             f"after_approval;exit_code={data.get('exit_code')};timed_out={data.get('timed_out')}", start)
    result = {"decision": "approved", "state": "executed", "execution": data}
    return _reply(ok_envelope("execute", result, request_id=request_id), 200)