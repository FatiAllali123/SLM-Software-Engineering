"""Point d'entrée du serveur FastAPI.

Lancer : python -m uvicorn Backend.app.main:app --port 8000   (depuis la racine du dépôt)
Documentation automatique : http://localhost:8000/docs
"""
import logging
import os

from fastapi.middleware.cors import CORSMiddleware
from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .access import check_access
from .audit import audit_middleware, set_error
from .config import API_VERSION, get_settings
from .errors import AppError
from .request_id import HEADER, request_id_middleware, request_id_of
from .routes import analyze, approvals, devops, execute, generate_tests, health, monitoring, review
from .schemas import error_envelope
from .tasks import TASK_BY_PATH

logger = logging.getLogger("backend")

app = FastAPI(title="SLM Software Engineering - Backend", version=API_VERSION)
# Le dernier middleware ajouté est le plus extérieur : request_id tourne AVANT l'audit
app.middleware("http")(audit_middleware)
app.middleware("http")(request_id_middleware)
# Origines autorisées à appeler l'API depuis un navigateur (jamais "*").
_origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=_origins, allow_methods=["GET", "POST"],
                   allow_headers=["Content-Type", "X-API-Key"], expose_headers=[HEADER])
app.include_router(health.router)   # /health reste ouvert (test de santé de l'image Docker)
for _module in (analyze, generate_tests, review, execute, devops, approvals, monitoring):
    # Contrôle d'accès (limite de débit puis clé d'API) AVANT toute lecture ou traitement de la requête
    app.include_router(_module.router, dependencies=[Depends(check_access)])


def _task_for(request: Request) -> str:
    return TASK_BY_PATH.get(request.url.path, "analyze")


def _json(envelope, http_status: int) -> JSONResponse:
    return JSONResponse(
        status_code=http_status,
        content=envelope.model_dump(mode="json"),
        headers={HEADER: envelope.request_id},
    )


@app.exception_handler(AppError)
async def handle_app_error(request: Request, exc: AppError):
    set_error(request, exc.code)
    envelope = error_envelope(_task_for(request), exc.code, exc.message,
                              status=exc.status, request_id=request_id_of(request))
    response = _json(envelope, exc.http_status)
    if exc.code == "RATE_LIMITED":
        response.headers["Retry-After"] = "60"
    return response


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request: Request, exc: RequestValidationError):
    # Si le corps JSON est illisible, FastAPI échoue AVANT d'appeler le contrôle d'accès : on le fait ici,
    # pour qu'un client sans clé reçoive 401 (et soit compté par la limite de débit) plutôt que 400.
    if not getattr(request.state, "access_checked", False) and (request.url.path in TASK_BY_PATH
                                                                or request.url.path.startswith("/approvals/")):
        try:
            check_access(request)
        except AppError as refused:
            return await handle_app_error(request, refused)
    set_error(request, "INVALID_INPUT")
    # On liste seulement les NOMS des champs fautifs (jamais leur valeur : elle pourrait contenir un secret)
    fields = sorted({".".join(str(p) for p in err["loc"][1:]) or "body" for err in exc.errors()})
    message = "Requête invalide. Champs concernés : " + ", ".join(fields)
    envelope = error_envelope(_task_for(request), "INVALID_INPUT", message,
                              request_id=request_id_of(request))
    return _json(envelope, 400)


@app.exception_handler(Exception)
async def handle_unexpected_error(request: Request, exc: Exception):
    # Le détail technique va dans les logs du serveur, jamais chez l'utilisateur
    logger.exception("Erreur inattendue")
    envelope = error_envelope(_task_for(request), "INTERNAL_ERROR", "Erreur interne du serveur.",
                              request_id=request_id_of(request))
    return _json(envelope, 500)


if not get_settings().api_key:
    logger.warning("API_KEY non définie : aucune authentification (acceptable seulement en développement local).")
