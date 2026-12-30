"""Contrôle d'accès : limite de débit puis clé d'API (moindre privilège, rang 4).

Appelé avant toute exécution de tâche, pour toutes les routes sauf /health (et aussi quand le corps JSON est
illisible : FastAPI lit le corps avant de lancer ce contrôle, main.py le rappelle alors lui-même).
- La limite de débit compte TOUTES les requêtes, même celles dont la clé est fausse
  (sinon on pourrait deviner la clé à grande vitesse).
- La clé est comparée en temps constant (hmac.compare_digest), n'est jamais journalisée
  ni répétée dans une réponse : les messages d'erreur sont fixes.
- Sans API_KEY dans l'environnement, il n'y a pas d'authentification (développement local) ;
  la limite de débit reste active.
Limites connues : compteurs en mémoire (réinitialisés au redémarrage, non partagés entre
plusieurs processus) ; derrière un proxy, tous les clients ont la même adresse.
"""
import hmac
import logging
import threading
import time
from collections import defaultdict, deque

from fastapi import Request

from .audit import record
from .config import get_settings
from .errors import AppError
from .request_id import request_id_of
from .tasks import TASK_BY_PATH

logger = logging.getLogger("backend.access")

WINDOW_SECONDS = 60.0
MAX_TRACKED_CLIENTS = 10_000

_lock = threading.Lock()
_hits = defaultdict(deque)     # client -> instants (monotonic) des requêtes de la dernière minute


def _now() -> float:
    return time.monotonic()


def reset_rate_limiter() -> None:
    """Remet les compteurs à zéro (utilisé par les tests)."""
    with _lock:
        _hits.clear()


def _client_id(request: Request) -> str:
    return request.client.host if request.client else "inconnu"


def _rate_limited(client: str, limit: int) -> bool:
    now = _now()
    with _lock:
        if len(_hits) > MAX_TRACKED_CLIENTS:      # évite une croissance sans fin de la mémoire
            for key in [k for k, q in _hits.items() if not q or now - q[-1] > WINDOW_SECONDS]:
                del _hits[key]
        queue = _hits[client]
        while queue and now - queue[0] > WINDOW_SECONDS:
            queue.popleft()
        if len(queue) >= limit:
            return True
        queue.append(now)
        return False


def _refuse(request: Request, code: str, message: str) -> None:
    # Les routes de tâche sont journalisées par le middleware d'audit ; les autres (/approvals) ici.
    if request.url.path not in TASK_BY_PATH:
        try:
            record(request_id=request_id_of(request), action="access", input_hash=None,
                   decision="blocked", reason=code, duration_ms=0)
        except Exception:
            logger.exception("Écriture dans le journal d'audit impossible")
    raise AppError(code, message)


def check_access(request: Request) -> None:
    request.state.access_checked = True     # voir main.handle_validation_error (corps JSON illisible)
    settings = get_settings()

    limit = settings.rate_limit_per_minute
    if limit and _rate_limited(_client_id(request), limit):
        _refuse(request, "RATE_LIMITED", "Trop de requêtes : réessayez dans une minute.")

    expected = settings.api_key
    if expected:
        sent = request.headers.get("x-api-key", "")
        if not hmac.compare_digest(sent.encode("utf-8"), expected.encode("utf-8")):
            _refuse(request, "UNAUTHORIZED", "Clé d'API manquante ou invalide.")
