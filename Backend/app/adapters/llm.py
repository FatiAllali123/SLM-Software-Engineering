"""Adaptateur vers le modèle de B (models/factory.py, fonction get_llm_client()).

- Fichier de B présent  -> on l'utilise, en lui transmettant le choix de LLM_BACKEND
  (stub, auto, qwen_base, qwen_nf4 ou qwen_lora : ce sont les noms de B).
- Fichier de B absent   -> faux modèle (StubLLM) si LLM_BACKEND=stub ; sinon on refuse
  (on ne fait pas semblant d'avoir un vrai modèle).
- Toute panne            -> AppError MODEL_ERROR (jamais de détail technique au client).

Un vrai modèle est chargé UNE SEULE FOIS puis gardé en mémoire (chargement : de quelques secondes
à environ une minute), et une seule génération tourne à la fois (le modèle est partagé).
Le faux modèle (stub) n'est ni mis en cache ni verrouillé : il ne coûte rien.
"""
import inspect
import logging
import threading
from dataclasses import dataclass

from ..config import get_settings
from ..errors import AppError
from .loader import load_optional

logger = logging.getLogger("backend.adapters.llm")

_CACHE: dict = {}                       # (fabrique, nom du backend) -> modèle déjà chargé
_CACHE_LOCK = threading.Lock()          # évite de charger deux fois le modèle si deux requêtes arrivent ensemble
_GENERATE_LOCK = threading.Lock()       # une seule génération à la fois


@dataclass
class LLMResponse:
    """Même forme que LLMResponse du contrat (section 9)."""
    text: str
    input_tokens: int
    output_tokens: int
    latency_ms: int
    model: str
    precision: str


class StubLLM:
    """Faux modèle de secours : réponse fixe et instantanée."""

    def generate(self, prompt: str, max_new_tokens: int = 512, temperature: float = 0.0) -> LLMResponse:
        text = "[réponse fictive du faux modèle]"
        return LLMResponse(
            text=text,
            input_tokens=len(prompt.split()),
            output_tokens=len(text.split()),
            latency_ms=0,
            model="stub",
            precision="none",
        )


class _SerializedLLM:
    """Partage un modèle déjà chargé entre les requêtes : une génération à la fois."""

    def __init__(self, client):
        self._client = client

    def generate(self, prompt: str, max_new_tokens: int = 512, temperature: float = 0.0):
        with _GENERATE_LOCK:
            return self._client.generate(prompt, max_new_tokens=max_new_tokens, temperature=temperature)

    def __getattr__(self, name):          # le reste (attributs du client de B) passe tel quel
        return getattr(self._client, name)


def _accepts_backend_type(factory) -> bool:
    """Vrai si get_llm_client accepte un paramètre backend_type (ou **kwargs), comme celle de B."""
    try:
        parameters = inspect.signature(factory).parameters.values()
    except (TypeError, ValueError):
        return False
    return any(
        p.name == "backend_type" or p.kind is inspect.Parameter.VAR_KEYWORD for p in parameters
    )


def _build(factory, backend: str):
    if _accepts_backend_type(factory):
        logger.info("Modèle demandé à la fabrique de B : %s", backend)
        return factory(backend_type=backend)
    return factory()


def get_llm():
    settings = get_settings()
    try:
        module = load_optional(settings.llm_module)
        if module is None:
            if settings.llm_backend != "stub":
                raise AppError("MODEL_ERROR", "Le modèle réel n'est pas disponible.")
            return StubLLM()
        factory = module.get_llm_client
        if settings.llm_backend == "stub":
            return _build(factory, "stub")
        key = (factory, settings.llm_backend)
        with _CACHE_LOCK:
            client = _CACHE.get(key)
            if client is None:
                client = _build(factory, settings.llm_backend)   # long : un vrai modèle se charge ici
                _CACHE[key] = client                              # une panne n'est jamais mise en cache
        return _SerializedLLM(client)
    except AppError:
        raise
    except Exception as exc:
        logger.exception("Impossible de charger le modèle")
        raise AppError("MODEL_ERROR", "Le modèle n'a pas pu être chargé.") from exc
