"""POST /devops : analyse d'un Dockerfile, d'un fichier CI ou d'un log."""
from fastapi import APIRouter, Request

from ..schemas import DevopsRequest, Envelope
from ._common import handle_task

router = APIRouter()


@router.post("/devops", response_model=Envelope, tags=["tasks"])
def devops(body: DevopsRequest, request: Request) -> Envelope:
    return handle_task("devops", body, request)