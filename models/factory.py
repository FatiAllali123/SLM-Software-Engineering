
# Création et sélection des backends LLM.

import os


def get_llm_client(backend_type=None, **backend_kwargs):
    """
    Crée le client LLM selon le backend choisi.

    backend_type :
        - stub
        - qwen_base
        - qwen_nf4
        - qwen_lora
        - auto

    Si backend_type n'est pas fourni, utilise LLM_BACKEND.
    Si LLM_BACKEND n'est pas définie, utilise stub.
    """

    # 1. Lire la variable d'environnement si aucun backend
    # n'est explicitement fourni.
    if backend_type is None:
        backend_type = os.getenv("LLM_BACKEND", "stub")

    backend_type = backend_type.strip().lower()

    # 2. Mode Stub : aucun modèle à charger.
    # Les imports sont effectués uniquement au moment nécessaire.
    if backend_type == "stub":
        from .llm_client import StubLLMClient

        if backend_kwargs:
            raise ValueError(
                "Le backend stub n'accepte pas de paramètres supplémentaires."
            )

        return StubLLMClient()

    # 3. Imports différés pour les vrais backends.
    if backend_type == "qwen_base":
        from llm.backends.qwen_base import QwenBaseBackend
        from .llm_client import RealLLMClient

        backend = QwenBaseBackend(**backend_kwargs)

    elif backend_type == "qwen_nf4":
        from llm.backends.qwen_nf4 import QwenNF4Backend
        from .llm_client import RealLLMClient

        backend = QwenNF4Backend(**backend_kwargs)

    elif backend_type == "qwen_lora":
        from llm.backends.qwen_lora import QwenLoRABackend
        from .llm_client import RealLLMClient

        backend = QwenLoRABackend(**backend_kwargs)


    elif backend_type == "qwen_run1":
        from llm.backends.qwen_run1 import QwenRun1Backend
        from .llm_client import RealLLMClient

        backend = QwenRun1Backend(**backend_kwargs)


    elif backend_type == "auto":
        raise NotImplementedError(
            "Le backend auto sera implémenté dans une prochaine étape."
        )

    else:
        raise ValueError(
            f"Backend inconnu : {backend_type}. "
            "Choix disponibles : stub, qwen_base, "
            "qwen_nf4, qwen_run1, qwen_lora, auto."
        )

    return RealLLMClient(backend)
