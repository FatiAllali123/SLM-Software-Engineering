from typing import Literal

from pydantic import BaseModel


class AgentResponse(BaseModel):
    agent: str
    status: Literal["ok", "error"] = "ok"
    result: str
    tokens_in: int = 0
    tokens_out: int = 0
    latency_s: float = 0.0
    needs_approval: bool = False
    error_message: str | None = None

class AgentRequest(BaseModel):
    code: str
    task_id: str